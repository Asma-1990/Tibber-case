-- SE publishes ore/kWh, NO publishes NOK/MWh. Some rows have no unit, so we use the market's normal unit.
with prices as (
    select
        price_area,
        convert_timezone('UTC', to_timestamp_tz(hour_utc))::timestamp_ntz as hour_utc,
        price::float as price,
        currency,
        coalesce(unit, case currency when 'SEK' then 'ore/kWh' when 'NOK' then 'NOK/MWh' end) as unit,
        unit is null as is_unit_missing
    from {{ source('raw', 'raw_spot_prices') }}
    qualify row_number() over (partition by price_area, hour_utc order by ingest_date desc) = 1
)

select
    *,
    case unit
        when 'ore/kWh' then price / 100
        when 'NOK/MWh' then price / 1000
    end as price_per_kwh
from prices

-- AT SCALE (1M homes): no change. Prices are per area and hour, not per home,
--   so this table stays small (a few areas x 24 hours per day).
