-- one row per home and local calendar month. This is what the API serves.
with monthly as (
    select
        home_id,
        month,
        any_value(country) as country,
        sum(kwh) as kwh,
        sum(case when subscription_id is not null then kwh end) as billed_kwh,
        sum(energy_cost) as energy_cost,
        count(*) as hours_with_data,
        count_if(subscription_id is null) as hours_without_subscription
    from {{ ref('int_hourly_cost') }}
    group by home_id, month
),

-- the monthly fee is split by the number of days the subscription was active in the month
fees as (
    select
        m.home_id,
        m.month,
        sum(
            s.monthly_fee
            * datediff(day, greatest(s.started_at, m.month), least(s.ended_at, dateadd(month, 1, m.month)))
            / datediff(day, m.month, dateadd(month, 1, m.month))
        ) as monthly_fee
    from monthly m
    join {{ ref('stg_subscriptions') }} s
        on s.home_id = m.home_id
        and s.started_at < dateadd(month, 1, m.month)
        and s.ended_at > m.month
    group by m.home_id, m.month
),

home_timezone as (
    select distinct home_id, timezone from {{ ref('stg_homes') }}
),

summary as (
    select
        m.home_id,
        m.month,
        case m.country when 'SE' then 'SEK' when 'NO' then 'NOK' end as currency,
        m.kwh,
        m.energy_cost,
        coalesce(f.monthly_fee, 0) as monthly_fee,
        m.energy_cost + coalesce(f.monthly_fee, 0) as total_cost,
        m.energy_cost / nullif(m.billed_kwh, 0) as avg_price_per_kwh,
        m.kwh / m.hours_with_data * 24 as avg_kwh_per_day,
        m.hours_with_data,
        datediff(
            hour,
            convert_timezone(t.timezone, 'UTC', m.month::timestamp_ntz),
            convert_timezone(t.timezone, 'UTC', dateadd(month, 1, m.month)::timestamp_ntz)
        ) as expected_hours,
        m.hours_without_subscription
    from monthly m
    left join fees f on f.home_id = m.home_id and f.month = m.month
    join home_timezone t on t.home_id = m.home_id
),

with_previous as (
    select
        *,
        hours_with_data / expected_hours as data_completeness,
        lag(avg_kwh_per_day) over (partition by home_id order by month) as prev_avg_kwh_per_day
    from summary
)

-- good/bad month: daily consumption compared with last month (not cost, prices are outside the customer's control)
select
    home_id,
    month,
    currency,
    -- column names match the API fields, so no renaming in the API or in DynamoDB
    round(kwh, 3) as consumption_kwh,
    round(energy_cost, 2) as energy_cost,
    round(monthly_fee, 2) as monthly_fee,
    round(total_cost, 2) as total_cost,
    round(avg_price_per_kwh, 4) as avg_price_per_kwh,
    round(avg_kwh_per_day, 2) as avg_kwh_per_day,
    round(prev_avg_kwh_per_day, 2) as prev_avg_kwh_per_day,
    case
        when prev_avg_kwh_per_day is null then null
        when avg_kwh_per_day < prev_avg_kwh_per_day * 0.95 then 'lower'
        when avg_kwh_per_day > prev_avg_kwh_per_day * 1.05 then 'higher'
        else 'similar'
    end as consumption_vs_last_month,
    hours_with_data,
    expected_hours,
    round(data_completeness, 4) as data_completeness,
    hours_without_subscription,
    current_timestamp() as computed_at
from with_previous

-- AT SCALE (1M homes): about 1M rows per month, so the table itself stays small. Change the config to:
--   config(materialized='incremental', incremental_strategy='merge',
--             unique_key=['home_id', 'month'], cluster_by=['month'])
--   Recalculate only the home-months touched by changed hours, plus the next month
--   (it uses the previous month in prev_avg_kwh_per_day), not the whole history every night.
