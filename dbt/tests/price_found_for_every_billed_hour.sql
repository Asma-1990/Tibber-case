select *
from {{ ref('int_hourly_cost') }}
where subscription_id is not null
  and price_per_kwh is null
