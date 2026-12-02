select *
from {{ ref('int_hourly_cost') }}
where subscription_id is not null
  and abs(energy_cost - kwh * price_per_kwh) > 0.000001
