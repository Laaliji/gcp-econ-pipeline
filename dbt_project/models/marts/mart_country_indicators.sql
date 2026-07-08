-- Table analytique : un pays/une année par ligne, un indicateur par colonne.
-- Prête à être branchée directement sur un dashboard Looker Studio.

with staging as (

    select * from {{ ref('stg_world_bank_indicators') }}

)

select
    country_code,
    country_name,
    year,
    max(case when indicator_code = 'NY.GDP.MKTP.CD'    then value end) as gdp_current_usd,
    max(case when indicator_code = 'NY.GDP.MKTP.KD.ZG' then value end) as gdp_growth_pct,
    max(case when indicator_code = 'FP.CPI.TOTL.ZG'    then value end) as inflation_pct,
    max(case when indicator_code = 'SL.UEM.TOTL.ZS'    then value end) as unemployment_pct,
    max(case when indicator_code = 'SP.POP.TOTL'       then value end) as population_total,
    max(case when indicator_code = 'SP.POP.GROW'       then value end) as population_growth_pct,
    max(case when indicator_code = 'NE.TRD.GNFS.ZS'    then value end) as trade_pct_gdp,
    max(case when indicator_code = 'SE.ADT.LITR.ZS'    then value end) as literacy_rate_pct

from staging
group by country_code, country_name, year