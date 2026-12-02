-- subscriptions arrive as a full copy every day, so only the latest day is used
-- fixed_price uses the same unit as the spot price of that market
select
    subscription_id,
    home_id,
    to_date(started_at) as started_at,
    coalesce(to_date(ended_at), '9999-12-31'::date) as ended_at,
    tariff_type,
    monthly_fee::float as monthly_fee,
    currency,
    case currency
        when 'SEK' then fixed_price::float / 100
        when 'NOK' then fixed_price::float / 1000
    end as fixed_price_per_kwh
from {{ source('raw', 'raw_subscriptions') }}
where ingest_date = (select max(ingest_date) from {{ source('raw', 'raw_subscriptions') }})

-- AT SCALE (1M homes): each daily full copy adds 1M+ rows.
--   In Snowflake, set ingest_date as the cluster key, so max(ingest_date) reads only the last day:
--     alter table raw_subscriptions cluster by (ingest_date);
--   Keep only the last 7 days of copies (run after each load):
--     delete from raw_subscriptions where ingest_date < dateadd(day, -7, current_date);
--   No snapshot needed: every copy already has started_at / ended_at for each subscription.
