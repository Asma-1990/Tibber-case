-- hanport_v2 sends Wh, every other source sends kWh
select
    home_id,
    to_timestamp_ntz(measured_at_local) as measured_at_local,
    case when source = 'hanport_v2' then kwh::float / 1000 else kwh::float end as kwh,
    source,
    convert_timezone('UTC', to_timestamp_tz(ingested_at_utc))::timestamp_ntz as ingested_at_utc,
    ingest_date  -- day of the file; the cluster key of the raw table
from {{ source('raw', 'raw_meter_readings') }}

-- AT SCALE (1M homes): about 24M new readings per day.
--   Keep this as a view (no data stored twice).
--   In Snowflake, set the raw table's cluster key, so filters on ingest_date skip old data:
--     alter table raw_meter_readings cluster by (ingest_date);
--   ingest_date is passed through unchanged (no cast), so a filter on it can use the cluster key.
--   The incremental model after this view reads only new files:
--     where ingest_date >= (select max(ingest_date) from this_table)
