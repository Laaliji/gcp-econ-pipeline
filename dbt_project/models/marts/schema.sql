version: 2

models:
  - name: mart_country_indicators
    description: "Indicateurs socio-économiques par pays et par année."
    columns:
      - name: country_code
        tests:
          - not_null
          - accepted_values:
              values: ['MAR', 'DZA', 'TUN', 'EGY']
      - name: year
        tests:
          - not_null
      - name: gdp_current_usd
        tests:
          - not_null
    tests:
      - dbt_utils.unique_combination_of_columns:
          combination_of_columns:
            - country_code
            - year