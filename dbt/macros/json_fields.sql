{#
  Helpers for bronze models over JSON read with maximum_depth = 1, where every field
  arrives as raw JSON (see dbt/models/bronze/nfl/_sources_sleeper.yml).

  jtext(col)         JSON string or number -> text, unquoted. JSON null -> null.
  jcast(col, type)   the same, then cast:  jcast('points', 'double')
  fetched_at_ts()    the compact fetched_at= folder key (20261215T030307Z, UTC) as a
                     timestamptz. The format is the one ingest/common.py writes.
#}

{% macro jtext(col) -%}
    ({{ col }} ->> '$')
{%- endmacro %}

{% macro jcast(col, type) -%}
    cast({{ col }} ->> '$' as {{ type }})
{%- endmacro %}

{% macro fetched_at_ts(col='fetched_at') -%}
    timezone('UTC', strptime({{ col }}, '%Y%m%dT%H%M%SZ'))
{%- endmacro %}
