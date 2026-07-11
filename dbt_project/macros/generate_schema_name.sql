{#
  Override du comportement dbt par défaut.
  Sans ce macro, dbt concatène : {target.dataset}_{custom_schema} 
  ce qui donne "analytics_econ_staging", "analytics_econ_analytics_econ", etc.
  Avec ce macro, le custom_schema est utilisé tel quel.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.dataset }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
