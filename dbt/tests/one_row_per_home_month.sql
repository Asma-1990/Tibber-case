select home_id, month, count(*) as n
from {{ ref('monthly_home_summary') }}
group by home_id, month
having count(*) > 1
