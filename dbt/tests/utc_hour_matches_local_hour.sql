select r.*
from {{ ref('int_meter_readings_clean') }} r
join (select distinct home_id, timezone from {{ ref('stg_homes') }}) h
    on h.home_id = r.home_id
where convert_timezone('UTC', h.timezone, r.hour_utc) != r.measured_at_local
