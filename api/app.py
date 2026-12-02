import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import create_engine, text

SCHEMA_VERSION = "1.0"
# Assumption: a month with less than 95% of its hours is "partial".
# This also covers the current month, which is not finished yet.
PARTIAL_LIMIT = 0.95
MONTH_FORMAT = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class MonthlySummary(BaseModel):
    schema_version: str
    home_id: str
    month: str
    status: Literal["available", "partial", "not_available"]
    currency: Optional[str] = None
    consumption_kwh: Optional[float] = None
    energy_cost: Optional[float] = None
    monthly_fee: Optional[float] = None
    total_cost: Optional[float] = None
    avg_price_per_kwh: Optional[float] = None
    avg_kwh_per_day: Optional[float] = None
    consumption_vs_last_month: Optional[Literal["lower", "similar", "higher"]] = None
    data_completeness: Optional[float] = None
    hours_without_subscription: Optional[int] = None
    computed_at: Optional[datetime] = None

    # Snowflake returns the session time zone; the contract says UTC.
    @field_validator("computed_at")
    @classmethod
    def to_utc(cls, value):
        return value.astimezone(timezone.utc) if value and value.tzinfo else value


# PRODUCTION: here the API reads Snowflake directly, to keep the case simple.
# In production it reads DynamoDB instead: Snowflake is too slow and costly for
# one-row lookups from 1M homes. The DAG copies the table to DynamoDB every night
# (see publish_to_dynamodb in tibber_energy_summary_dag.py).
#   DynamoDB key: partition key home_id + sort key month ("2026-09").
#   home_exists() and get_summary() become one DynamoDB GetItem each.
#   The endpoint and the response stay the same.
class SummaryStore:
    def __init__(self, engine):
        self.engine = engine

    def home_exists(self, home_id):
        with self.engine.connect() as conn:
            row = conn.execute(
                text("select 1 from stg_homes where home_id = :home_id limit 1"),
                {"home_id": home_id},
            ).first()
        return row is not None

    def get_summary(self, home_id, month_start):
        with self.engine.connect() as conn:
            return conn.execute(
                text("select * from monthly_home_summary where home_id = :home_id and month = :month"),
                {"home_id": home_id, "month": month_start},
            ).mappings().first()


# Default: the Snowflake connection from the SNOWFLAKE_* environment variables (see README.md).
# Or set SUMMARY_DB_URL to any SQLAlchemy URL.
@lru_cache
def get_store():
    url = os.environ.get("SUMMARY_DB_URL")
    if url:
        return SummaryStore(create_engine(url))
    from snowflake_conn import snowflake_engine  # run from the project root

    return SummaryStore(snowflake_engine())


app = FastAPI(title="Monthly home summary API", version=SCHEMA_VERSION)


# Only the gateway calls this. Service-to-service auth (mTLS or IAM role) is handled
# by the infrastructure in front of the API, not in this code.
@app.get("/v1/homes/{home_id}/monthly-summaries/{month}", response_model=MonthlySummary)
def monthly_summary(home_id: str, month: str, store: SummaryStore = Depends(get_store)):
    if not MONTH_FORMAT.match(month):
        raise HTTPException(status_code=400, detail="month must be YYYY-MM, for example 2026-09")
    if not store.home_exists(home_id):
        raise HTTPException(status_code=404, detail=f"unknown home_id: {home_id}")

    row = store.get_summary(home_id, f"{month}-01")
    if row is None:
        return MonthlySummary(schema_version=SCHEMA_VERSION, home_id=home_id, month=month, status="not_available")

    completeness = float(row["data_completeness"])
    return MonthlySummary(
        schema_version=SCHEMA_VERSION,
        home_id=home_id,
        month=month,
        status="partial" if completeness < PARTIAL_LIMIT else "available",
        currency=row["currency"],
        consumption_kwh=row["consumption_kwh"],
        energy_cost=row["energy_cost"],
        monthly_fee=row["monthly_fee"],
        total_cost=row["total_cost"],
        avg_price_per_kwh=row["avg_price_per_kwh"],
        avg_kwh_per_day=row["avg_kwh_per_day"],
        consumption_vs_last_month=row["consumption_vs_last_month"],
        data_completeness=completeness,
        hours_without_subscription=row["hours_without_subscription"],
        computed_at=row["computed_at"],
    )
