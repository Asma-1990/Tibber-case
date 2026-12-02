-- a home using more than 50 kWh in one hour means a unit problem (e.g. Wh sent as kWh)
select *
from {{ ref('int_meter_readings_clean') }}
where kwh <= 0 or kwh > 50
