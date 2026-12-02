from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator
import logging

def notify_failure(context):
    ti = context["task_instance"]
    logging.getLogger("airflow.task").error(
        "ALERT: task '%s' in DAG '%s' failed (run %s, attempt %s). Logs: %s",
        ti.task_id, ti.dag_id, context["run_id"], ti.try_number, ti.log_url,
    )

default_args = {
    "retries": 2,
    "retry_delay": timedelta(seconds=20),
    "on_failure_callback": notify_failure,
}

with DAG(
    dag_id="olist_medallion_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    default_args=default_args,
) as dag:

    load_bronze = BashOperator(
        task_id="load_bronze",
        bash_command="cd /opt/airflow/project && python main.py bronze",
    )
    load_silver = BashOperator(
        task_id="load_silver",
        bash_command="cd /opt/airflow/project && python main.py silver",
    )
    load_gold = BashOperator(
        task_id="load_gold",
        bash_command="cd /opt/airflow/project && python main.py gold",
    )
    
    run_dq_checks = BashOperator(
        task_id="run_dq_checks",
        bash_command="cd /opt/airflow/project && python main.py dq",
    )

    load_bronze >> load_silver >> load_gold >> run_dq_checks

