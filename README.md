# Olist Batch ETL Pipeline (Medallion Architecture)

This is my second data engineering project. I built a batch ETL pipeline that loads the Brazilian E-Commerce dataset by Olist into PostgreSQL using the **medallion architecture** (bronze → silver → gold). I used **Apache Airflow** to run it on a schedule and **Docker** to package it, and I added data quality checks and failure alerts.

## Problem statement

The Olist data comes as 9 raw CSV files where every column is text and some values are messy. I wanted to clean it and turn it into a **star schema** that is easy to query for analysis. I also wanted the whole thing to run automatically, in the right order, and tell me when something breaks, instead of running scripts by hand.

## Architecture

```mermaid
flowchart LR
    CSV[Olist CSV files] --> B[(Bronze<br/>raw text)]
    B --> S[(Silver<br/>cleaned and typed)]
    S --> G[(Gold<br/>star schema)]
    G --> DQ{Data quality checks}
    DQ -- fail --> LOG[(etl_error_log)]

    subgraph Airflow DAG: olist_medallion_pipeline
        direction LR
        T1[load_bronze] --> T2[load_silver] --> T3[load_gold] --> T4[run_dq_checks]
    end

    subgraph Docker Compose
        PG[(PostgreSQL 16)]
        AF[Airflow 2.10]
    end
```

| Layer | Schema | What happens |
|---|---|---|
| Bronze | `bronze` | CSVs loaded as-is, every column as text |
| Silver | `silver` | Trimmed, typed (INT / NUMERIC / TIMESTAMP), empty strings to NULL, duplicates and invalid rows removed, English product categories added |
| Gold | `gold` | Star schema with surrogate keys, ready for analytics |

## Gold data model

**Fact tables**
- `gold_fact_sales`: one row per order line item (`order_id`, `order_item_id`), with price, freight, total item value, delivery days and delivery delay
- `gold_fact_payments`: one row per payment (`order_id`, `payment_sequential`), with type, installments and value

**Dimensions**
- `gold_dim_customers`, `gold_dim_sellers`, `gold_dim_products`: surrogate key (`*_key`) plus the business key from the source
- `gold_dim_date`: one row per day (2016 to 2030), used twice by the sales fact (order date and delivered date)

Payments are a separate fact table because an order can have several items and several payments. Joining them in one table would double-count money.

## Pipeline details

The Airflow DAG `olist_medallion_pipeline` runs daily with four tasks in sequence:

```
load_bronze >> load_silver >> load_gold >> run_dq_checks
```

- **Retries:** every task has `retries=2` with a 2 minute delay.
- **Transactions:** each load runs inside a transaction, so a failed load does not leave half-written tables.
- **Data quality checks** (`run_dq_checks`):
  - gold row counts match their silver sources
  - no NULL keys in the fact tables
  - referential integrity: every fact key exists in its dimension
  - failures are written to `gold.etl_error_log` and fail the task
- **Alerting:** an `on_failure_callback` writes a clear `ALERT:` line (task, DAG, run id, attempt, log link) once a task has used all its retries.

## Failure scenarios tested

| Scenario | What I did | Result |
|---|---|---|
| Data quality failure | Deleted 5 rows from `gold_fact_payments`, then ran the checks | Row count check failed, a row was written to `etl_error_log`, the task failed |
| Malformed CSV (valid shape) | Added a junk row with 5 fields to the customers CSV | Bronze loaded it without any error. Bronze stores raw text, so it accepts anything that parses as CSV. Bad values should be caught in silver / DQ checks |
| Malformed CSV (too few fields) | Added a row with only 2 of 5 fields to the customers CSV | `COPY` failed with `missing data for column "customer_zip_code_prefix"` and showed the exact line. The load rolled back and the pipeline stopped before silver and gold |
| Database down mid-run | Stopped the Postgres container while the DAG was running | The Airflow UI showed "Internal Server Error", the graph was empty and a "scheduler does not appear to be running" warning came up. After starting Postgres again the DAG resumed on its own, but it was slow to catch up |

### What I learned from the failure tests

- Bronze is raw on purpose, so it only fails on broken file structure, not on bad values.
- A broken CSV stops the whole pipeline, and the later tasks do not run (`upstream_failed`).
- Airflow keeps its own metadata in the same Postgres container as the warehouse. When I stopped Postgres, the Airflow UI and scheduler stopped working too. In a real setup I would run the Airflow metadata database separately from the data warehouse.

## Project structure

```
Project_1/
├── docker-compose.yml
├── main.py                 # CLI entry point
├── dags/
│   └── olist_pipeline.py   # Airflow DAG
├── sql/
│   ├── bronze/
│   ├── silver/
│   └── gold/
├── src/olist_etl/
│   ├── config.py           # all settings, read from environment
│   ├── db.py               # connection and SQL file helpers
│   ├── bronze.py
│   ├── silver.py
│   ├── gold.py
│   ├── data_quality_checks.py
│   ├── decorators.py       # logging and retry helpers
│   └── logger.py
└── Brazilian_olist_dataset/   # CSVs (not committed, download from Kaggle)
```

## Setup

**Requirements:** Docker Desktop, Python 3.10+.

1. **Clone the repo**
   ```bash
   git clone <your-repo-url>
   cd <repo-folder>
   ```

2. **Download the dataset** from Kaggle ("Brazilian E-Commerce Public Dataset by Olist") and put the CSV files in `Brazilian_olist_dataset/`.

3. **Create a `.env` file** in the project root (used when you run `main.py` from your own terminal):
   ```
   DB_HOST=localhost
   DB_PORT=5433
   DB_NAME=olist_dw
   DB_USER=olist
   DB_PASSWORD=olist
   ```

4. **Start the stack**
   ```bash
   docker compose up -d
   ```
   Postgres is available on `localhost:5433`, Airflow on `http://localhost:8080`.

5. **Create the schemas and tables (first time only).** This drops and recreates the silver tables, so do not run it again unless the table structure changes.
   ```bash
   pip install -e .
   python main.py init
   ```

6. **Log in to Airflow** at `http://localhost:8080` with user `admin`. The generated password is in:
   ```bash
   docker compose exec airflow cat /opt/airflow/standalone_admin_password.txt
   ```

7. **Run the pipeline:** switch on `olist_medallion_pipeline` and trigger it (play button), or run the steps by hand:
   ```bash
   python main.py all      # bronze, silver, gold, data quality checks
   ```

### CLI commands

| Command | What it does |
|---|---|
| `python main.py init` | Create schemas and tables (drops silver tables) |
| `python main.py bronze` | CSV → bronze |
| `python main.py silver` | bronze → silver |
| `python main.py gold` | silver → gold |
| `python main.py dq` | Run data quality checks |
| `python main.py all` | bronze → silver → gold → data quality checks |

## Airflow DAG

![Airflow DAG graph view](/Users/dharmeshchaudhary/Material/Data_Engineering/Project_1/docs/airflow_UI.png)

## Tech stack

PostgreSQL 16 · Apache Airflow 2.10 · Docker Compose · Python (psycopg2) · SQL

## Dataset

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (Kaggle).
