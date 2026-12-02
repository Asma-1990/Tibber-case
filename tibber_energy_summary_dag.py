import os
import subprocess
from datetime import datetime
from pathlib import Path

from airflow.models import DAG
from airflow.sdk import task

from tibber_case.load_raw import load_day
from tibber_case.snowflake_conn import snowflake_engine

# Snowflake login comes from SNOWFLAKE_* environment variables (see README.md).
HERE = Path(__file__).resolve().parent
DATA_PATH = os.environ.get("TIBBER_DATA_PATH", str(HERE / "data"))  # stands in for s3://<raw-bucket>/tibber/
DBT_BIN = os.environ.get("DBT_BIN", "dbt")
DBT_DIR = str(HERE / "dbt")


@task
def load_raw(ds=None):
    # schema None = the schema of the connection (SNOWFLAKE_SCHEMA)
    load_day(snowflake_engine(), DATA_PATH, schema=None, ingest_date=ds)


@task
def dbt_build():
    # dbt reads the same SNOWFLAKE_* variables (dbt/profiles.yml)
    subprocess.run(
        [DBT_BIN, "build", "--project-dir", DBT_DIR, "--profiles-dir", DBT_DIR],
        env=os.environ,
        check=True,
    )


# PRODUCTION: one more task after dbt_build copies the table to DynamoDB, where the API reads it.
# Not built in this case; only described here.
#
# @task
# def publish_to_dynamodb():
#     1. Runs only if dbt_build succeeded (all dbt tests passed).
#        If a test fails, nothing is published and the app keeps last night's numbers.
#     2. Snowflake writes the rows that changed since the last publish to S3 as Parquet:
#          COPY INTO @serving_stage/monthly_home_summary/{{ ds }}/
#          FROM (select * from monthly_home_summary where <row changed>)
#          FILE_FORMAT = (TYPE = PARQUET)
#        "Changed" = the current month (it grows every day) + old months that got a correction.
#     3. A loader job (e.g. AWS Lambda) reads the Parquet files and writes them to DynamoDB.
#        Key: home_id + month. A row with the same key is replaced, so a rerun is safe
#        and a correction overwrites the old numbers.
#        Airflow only starts the job and waits; the data does not pass through Airflow.
#     4. Check that rows written = rows exported; alert if not.


with DAG(
    dag_id="tibber_energy_summary",
    schedule="0 3 * * *",
    start_date=datetime(2026, 11, 1),
    catchup=False,
    tags=["tibber"],
) as dag:
    load_raw() >> dbt_build()  # PRODUCTION: load_raw() >> dbt_build() >> publish_to_dynamodb()
