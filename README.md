# Monthly home energy summary (Tibber Data Engineer case)

Daily CSV files → Snowflake raw tables → dbt models → one row per home per month → a small API for the app.

```
data/*.csv ──load_raw.py──▶ raw_* ──dbt──▶ stg_* ──▶ int_* ──▶ monthly_home_summary ──▶ api/app.py
             (Airflow DAG: tibber_energy_summary_dag.py runs load_raw >> dbt_build every night)
```

## Where to start reading

1. `data_flow.html`: one-page picture of the whole flow (open it in a browser).
2. `tibber_energy_summary_dag.py`: the nightly job (load_raw, then dbt build).
3. `load_raw.py`: loads one day of files into the raw tables (all text, every version kept).
4. `dbt/models/`, in this order:
   - `staging/`: types and units (Wh → kWh, öre and NOK/MWh → price per kWh)
   - `intermediate/int_meter_readings_clean.sql`: local time → UTC (the repeated hour when clocks go back), one row per home and hour
   - `intermediate/int_hourly_cost.sql`: price area, tariff and price for each hour
   - `marts/monthly_home_summary.sql`: one row per home and month; this is what the API serves
5. `api/app.py`: `GET /v1/homes/{home_id}/monthly-summaries/{month}`.
6. `dbt_flow.html`, `api_flow.html`, `architecture.html`: the data problems found and where each one is fixed, plus the API contract.

Comments that start with `PRODUCTION:` or `AT SCALE` describe what changes in production
(DynamoDB for the API, 1M homes, incremental models). That part is described only, not built.

## Layout

| Path | What it is |
|---|---|
| `data/` | the case input files, as received (one ingest day: 2026-11-01) |
| `load_raw.py` | loads one ingest day into `raw_*` tables; a rerun of the same day replaces that day |
| `snowflake_conn.py` | Snowflake connection from environment variables |
| `tibber_energy_summary_dag.py` | Airflow DAG |
| `dbt/` | dbt project: models, `schema.yml` tests and SQL tests in `dbt/tests/` |
| `api/` | FastAPI service that reads `monthly_home_summary` |
| `tests/` | Python unit tests (no Snowflake needed; they use SQLite) |

## Run it

Needs Python 3.11+ and a Snowflake account.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # fill in your Snowflake login
set -a; source .env; set +a
```

Load the files, build the models and run the dbt tests:

```bash
python -c "from load_raw import load_day; from snowflake_conn import snowflake_engine; load_day(snowflake_engine(), 'data', None, '2026-11-01')"
dbt build --project-dir dbt --profiles-dir dbt
```

Start the API and ask for one month:

```bash
uvicorn api.app:app --reload
curl http://127.0.0.1:8000/v1/homes/home_002/monthly-summaries/2026-09
```

Unit tests (no Snowflake needed):

```bash
pytest tests
```

In Airflow, put this folder in the DAGs folder as `tibber_case/`, set the same `SNOWFLAKE_*`
variables in the Airflow environment, and set `DBT_BIN` if `dbt` is not on the PATH.
