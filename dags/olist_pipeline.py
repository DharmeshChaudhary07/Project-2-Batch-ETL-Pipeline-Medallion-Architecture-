from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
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

    load_bronze >> load_silver >> load_gold