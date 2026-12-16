{#
  Schema = <layer>_<domain>, taken from the model's folder (decided 2026-12-14):
    models/bronze/nfl/x.sql      -> bronze_nfl
    models/silver/weather/y.sql  -> silver_weather
    models/gold/z.sql            -> gold   (no domain folder)
  A model can still set +schema / config(schema=...) to override.
  dbt's default would instead build everything into main or main_<custom>.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is not none -%}
        {{ custom_schema_name | trim }}
    {%- elif node.resource_type in ['model', 'seed', 'snapshot'] and node.fqn | length >= 3 -%}
        {%- set parts = node.fqn[1:-1] -%}
        {{ parts[:2] | join('_') }}
    {%- else -%}
        {{ target.schema }}
    {%- endif -%}
{%- endmacro %}
