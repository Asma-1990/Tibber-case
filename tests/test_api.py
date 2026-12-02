import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.app import SummaryStore, app, get_store

SUMMARY_COLUMNS = """home_id text, month text, currency text, consumption_kwh real, energy_cost real, monthly_fee real,
    total_cost real, avg_price_per_kwh real, avg_kwh_per_day real, consumption_vs_last_month text,
    data_completeness real, hours_without_subscription integer, computed_at text"""


def summary_row(home_id, month, completeness=1.0, vs_last_month="higher"):
    return {
        "home_id": home_id, "month": month, "currency": "SEK", "consumption_kwh": 916.91, "energy_cost": 178.10,
        "monthly_fee": 17.70, "total_cost": 195.80, "avg_price_per_kwh": 0.6464, "avg_kwh_per_day": 30.56,
        "consumption_vs_last_month": vs_last_month, "data_completeness": completeness,
        "hours_without_subscription": 504, "computed_at": "2026-11-27T10:46:00Z",
    }


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as conn:
        conn.execute(text("create table stg_homes (home_id text)"))
        conn.execute(text(f"create table monthly_home_summary ({SUMMARY_COLUMNS})"))
        for home_id in ["home_001", "home_002", "home_003"]:
            conn.execute(text("insert into stg_homes values (:h)"), {"h": home_id})
        rows = [
            summary_row("home_002", "2026-09-01"),
            summary_row("home_003", "2026-08-01", completeness=0.9516, vs_last_month=None),
            summary_row("home_003", "2026-11-01", completeness=0.40),
            {**summary_row("home_003", "2026-09-01"), "computed_at": "2026-11-27T02:46:00-08:00"},
        ]
        insert = ", ".join(f":{c}" for c in rows[0])
        conn.execute(text(f"insert into monthly_home_summary values ({insert})"), rows)

    app.dependency_overrides[get_store] = lambda: SummaryStore(engine)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_available_month_returns_the_row(client):
    response = client.get("/v1/homes/home_002/monthly-summaries/2026-09")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "available"
    assert body["schema_version"] == "1.0"
    assert body["month"] == "2026-09"
    assert body["total_cost"] == 195.80
    assert body["hours_without_subscription"] == 504
    assert body["computed_at"] == "2026-11-27T10:46:00Z"


def test_first_month_has_no_comparison(client):
    body = client.get("/v1/homes/home_003/monthly-summaries/2026-08").json()
    assert body["status"] == "available"
    assert body["consumption_vs_last_month"] is None


def test_month_under_95_percent_is_partial(client):
    body = client.get("/v1/homes/home_003/monthly-summaries/2026-11").json()
    assert body["status"] == "partial"
    assert body["consumption_kwh"] == 916.91


def test_computed_at_is_returned_in_utc(client):
    body = client.get("/v1/homes/home_003/monthly-summaries/2026-09").json()
    assert body["computed_at"] == "2026-11-27T10:46:00Z"


def test_known_home_without_summary_is_not_available(client):
    response = client.get("/v1/homes/home_001/monthly-summaries/2026-09")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "not_available"
    assert body["consumption_kwh"] is None
    assert body["total_cost"] is None


def test_unknown_home_is_404(client):
    assert client.get("/v1/homes/home_999/monthly-summaries/2026-09").status_code == 404


@pytest.mark.parametrize("month", ["2026-13", "sept", "2026-9", "2026-09-01"])
def test_bad_month_is_400(client, month):
    assert client.get(f"/v1/homes/home_002/monthly-summaries/{month}").status_code == 400
