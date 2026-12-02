-- price area and subscription are picked for the date of each reading.
-- valid_to and ended_at are the first day that is NOT included.
-- hours with no subscription keep their kWh but get no cost.
with joined as (
    select
        r.home_id,
        r.hour_utc,
        r.measured_at_local,
        date_trunc('month', r.measured_at_local)::date as month,
        r.kwh,
        h.country,
        h.price_area,
        s.subscription_id,
        s.tariff_type,
        p.price_per_kwh as spot_price_per_kwh,
        case when s.tariff_type = 'fixed' then s.fixed_price_per_kwh else p.price_per_kwh end as price_per_kwh
    from {{ ref('int_meter_readings_clean') }} r
    left join {{ ref('stg_homes') }} h
        on h.home_id = r.home_id
        and r.measured_at_local::date >= h.valid_from
        and r.measured_at_local::date < h.valid_to
    left join {{ ref('stg_spot_prices') }} p
        on p.price_area = h.price_area
        and p.hour_utc = r.hour_utc
    left join {{ ref('stg_subscriptions') }} s
        on s.home_id = r.home_id
        and r.measured_at_local::date >= s.started_at
        and r.measured_at_local::date < s.ended_at
)

select
    *,
    case when subscription_id is not null then kwh * price_per_kwh end as energy_cost
from joined

-- AT SCALE (1M homes): same size as int_meter_readings_clean. Change the config to:
--   config(materialized='incremental', incremental_strategy='merge',
--             unique_key=['home_id', 'hour_utc'], cluster_by=['month'])
--   Each run reads only the hours int_meter_readings_clean changed in this run.
--   If a home or subscription changes back in time (e.g. a price area move),
--   rebuild once: dbt build --select int_hourly_cost+ --full-refresh
