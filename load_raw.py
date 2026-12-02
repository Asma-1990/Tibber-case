from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import inspect, text

FILES = ["meter_readings", "spot_prices", "homes", "subscriptions"]


# Here the ingest date is part of the file name: meter_readings_2026-11-01.csv
# In reality it is the folder in the S3 bucket: s3://<bucket>/meter_readings/ingest_date=2026-11-01/
def read_file(data_path, name, ingest_date):
    path = Path(data_path) / f"{name}_{ingest_date}.csv"
    df = pd.read_csv(path, dtype=str)
    df["ingest_date"] = ingest_date
    df["_file_name"] = path.name
    df["_loaded_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return df


# Delete that day's rows, then insert them again: a rerun of the same day does not create duplicates,
# and the other days stay in the table.
def load_day(engine, data_path, schema, ingest_date):
    counts = {}
    for name in FILES:
        df = read_file(data_path, name, ingest_date)
        table = f"raw_{name}"
        full_name = f"{schema}.{table}" if schema else table
        with engine.begin() as conn:
            if inspect(conn).has_table(table, schema=schema):
                conn.execute(text(f"delete from {full_name} where ingest_date = :d"), {"d": ingest_date})
            df.to_sql(table, conn, schema=schema, if_exists="append",
                      index=False, chunksize=10000, method="multi")
        counts[name] = len(df)
        print(f"loaded {len(df)} rows into {full_name} for ingest_date {ingest_date}")
    return counts
