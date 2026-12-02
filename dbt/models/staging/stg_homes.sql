-- homes arrive as a full copy every day, so only the latest day is used
select
    home_id,
    country,
    price_area,
    to_date(valid_from) as valid_from,
    coalesce(to_date(valid_to), '9999-12-31'::date) as valid_to,
    case country when 'SE' then 'Europe/Stockholm' when 'NO' then 'Europe/Oslo' end as timezone
from {{ source('raw', 'raw_homes') }}
where ingest_date = (select max(ingest_date) from {{ source('raw', 'raw_homes') }})

-- AT SCALE (1M homes): each daily full copy adds 1M rows (365M rows per year).
--   In Snowflake, set ingest_date as the cluster key, so max(ingest_date) reads only the last day:
--     alter table raw_homes cluster by (ingest_date);
--   Keep only the last 7 days of copies (run after each load):
--     delete from raw_homes where ingest_date < dateadd(day, -7, current_date);
--   No snapshot needed: every copy already has the full history in valid_from / valid_to.
