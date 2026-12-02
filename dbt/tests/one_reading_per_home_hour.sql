select home_id, hour_utc, count(*) as n
from {{ ref('int_meter_readings_clean') }}
group by home_id, hour_utc
having count(*) > 1
