-- 1. local time -> UTC. When clocks go back, the same local hour happens twice.
--    Snowflake converts that hour to the first one; the second reading that arrived is one hour later.
-- 2. one row per home and UTC hour: the latest ingested row wins (re-sends and corrections).
with readings as (
    select r.*, h.timezone
    from {{ ref('stg_meter_readings') }} r
    join (select distinct home_id, timezone from {{ ref('stg_homes') }}) h
        on h.home_id = r.home_id
),

with_flags as (
    select
        *,
        datediff(
            hour,
            convert_timezone(timezone, 'UTC', measured_at_local),
            convert_timezone(timezone, 'UTC', dateadd(hour, 1, measured_at_local))
        ) = 2 as is_repeated_local_hour,
        row_number() over (partition by home_id, measured_at_local order by ingested_at_utc) as arrival_order
    from readings
),

with_utc as (
    select
        home_id,
        measured_at_local,
        case
            when is_repeated_local_hour
                then dateadd(hour, arrival_order - 1, convert_timezone(timezone, 'UTC', measured_at_local))
            else convert_timezone(timezone, 'UTC', measured_at_local)
        end as hour_utc,
        kwh,
        source,
        ingested_at_utc,
        ingest_date
    from with_flags
)

select *
from with_utc
qualify row_number() over (partition by home_id, hour_utc order by ingested_at_utc desc) = 1 -- remove duplicates rows

-- AT SCALE (1M homes): the biggest table (about 8.8B rows per year). Change the config to:
--   config(materialized='incremental', incremental_strategy='merge',
--             unique_key=['home_id', 'hour_utc'], cluster_by=['to_date(hour_utc)'])
--   Each run reads only the home + local hours that got new files since the last run
--   (filter on ingest_date, the raw cluster key; >= so a rerun of the last day is safe):
--     (only on incremental runs) where (home_id, measured_at_local) in (
--         select home_id, measured_at_local from stg_meter_readings
--         where ingest_date >= (select max(ingest_date) from this_table))
--   It reads all versions of those hours, so arrival_order and "latest ingested wins" stay correct.
