"""Data quality checks, run after the gold load."""
from .db import get_connection
from .decorators import log_step
from .logger import get_logger

log = get_logger(__name__)

CREATE_LOG = """
create table if not exists gold.etl_error_log (
  log_id     int generated always as identity primary key,
  logged_at  timestamp default now(),
  check_name text,
  details    text
)
"""

# Each query returns ONE number: how many problems it found. 0 = pass.
CHECKS = {
    "sales_rowcount_vs_silver": """
        select abs((select count(*) from silver.order_items)
                 - (select count(*) from gold.gold_fact_sales))""",
    "payments_rowcount_vs_silver": """
        select abs((select count(*) from silver.order_payments)
                 - (select count(*) from gold.gold_fact_payments))""",
    "sales_null_keys": """
        select count(*) from gold.gold_fact_sales
        where customer_key is null or product_key is null
           or seller_key is null or order_date_key is null""",
    "payments_null_keys": """
        select count(*) from gold.gold_fact_payments
        where customer_key is null or order_date_key is null""",
    "sales_orphan_customers": """
        select count(*) from gold.gold_fact_sales f
        left join gold.gold_dim_customers d on f.customer_key = d.customer_key
        where d.customer_key is null""",
    "sales_orphan_products": """
        select count(*) from gold.gold_fact_sales f
        left join gold.gold_dim_products d on f.product_key = d.product_key
        where d.product_key is null""",
}


@log_step
def run_dq_checks():
    failures = []
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE_LOG)
            for name, sql in CHECKS.items():
                cur.execute(sql)
                bad = cur.fetchone()[0]
                if bad:
                    msg = f"{bad} problem rows"
                    failures.append(f"{name}: {msg}")
                    log.error("DQ FAILED %s - %s", name, msg)
                    cur.execute(
                        "insert into gold.etl_error_log (check_name, details) "
                        "values (%s, %s)", (name, msg))
                else:
                    log.info("DQ passed: %s", name)
    # raise AFTER the with-block, so the log rows are committed first
    if failures:
        raise RuntimeError("Data quality checks failed: " + "; ".join(failures))