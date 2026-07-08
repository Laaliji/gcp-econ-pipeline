with source as (

    select * from {{ source('raw_econ', 'world_bank_indicators') }}

),

cleaned as (

    select
        country_code,
        country_name,
        indicator_code,
        indicator_name,
        cast(year as int64)        as year,
        cast(value as float64)     as value,
        cast(extracted_at as timestamp) as extracted_at

    from source
    where value is not null
      and year between 2000 and 2024

)

select * from cleaned