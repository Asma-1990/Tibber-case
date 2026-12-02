import sys
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from load_raw import load_day, read_file


def write_csvs(folder, ingest_date, kwh="0.751"):
    (folder / f"meter_readings_{ingest_date}.csv").write_text(
        "home_id,measured_at_local,kwh,source,ingested_at_utc\n"
        f"home_001,2026-08-01 00:00:00,{kwh},pulse,2026-08-01T04:00:00Z\n"
        "home_017,2026-09-20 00:00:00,1116,hanport_v2,2026-09-20T04:00:00Z\n")
    (folder / f"spot_prices_{ingest_date}.csv").write_text(
        "price_area,hour_utc,price,currency,unit\n"
        "NO5,2026-07-31T22:00:00Z,206.61,NOK,\n")
    (folder / f"homes_{ingest_date}.csv").write_text(
        "home_id,country,price_area,valid_from,valid_to\n"
        "home_001,SE,SE3,2022-01-27,\n")
    (folder / f"subscriptions_{ingest_date}.csv").write_text(
        "subscription_id,home_id,started_at,ended_at,tariff_type,monthly_fee,fixed_price,currency\n"
        "sub_0005,home_004,2023-03-18,,fixed,59,74.50,SEK\n")


def count_by_day(engine, table):
    df = pd.read_sql(f"select ingest_date, count(*) as n from {table} group by ingest_date", engine)
    return dict(zip(df.ingest_date, df.n))


def test_read_file_keeps_values_as_text_and_adds_columns(tmp_path):
    write_csvs(tmp_path, "2026-11-01")
    df = read_file(tmp_path, "subscriptions", "2026-11-01")
    assert df.loc[0, "fixed_price"] == "74.50"
    assert df.loc[0, "ingest_date"] == "2026-11-01"
    assert df.loc[0, "_file_name"] == "subscriptions_2026-11-01.csv"
    assert pd.isna(read_file(tmp_path, "spot_prices", "2026-11-01").loc[0, "unit"])


def test_two_days_are_both_kept(tmp_path):
    write_csvs(tmp_path, "2026-11-01")
    write_csvs(tmp_path, "2026-11-02")
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    load_day(engine, tmp_path, None, "2026-11-01")
    load_day(engine, tmp_path, None, "2026-11-02")
    assert count_by_day(engine, "raw_meter_readings") == {"2026-11-01": 2, "2026-11-02": 2}


def test_rerun_same_day_replaces_only_that_day(tmp_path):
    write_csvs(tmp_path, "2026-11-01")
    write_csvs(tmp_path, "2026-11-02")
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    load_day(engine, tmp_path, None, "2026-11-01")
    load_day(engine, tmp_path, None, "2026-11-02")
    write_csvs(tmp_path, "2026-11-02", kwh="9.999")
    load_day(engine, tmp_path, None, "2026-11-02")
    assert count_by_day(engine, "raw_meter_readings") == {"2026-11-01": 2, "2026-11-02": 2}
    kwh = pd.read_sql("select ingest_date, kwh from raw_meter_readings where home_id = 'home_001'", engine)
    assert dict(zip(kwh.ingest_date, kwh.kwh)) == {"2026-11-01": "0.751", "2026-11-02": "9.999"}


def test_missing_file_fails(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    with pytest.raises(FileNotFoundError):
        load_day(engine, tmp_path, None, "2026-11-03")
