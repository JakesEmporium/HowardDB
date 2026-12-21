{#
  Persisted registries (decision 0013). A registry hands out keys once and never again,
  so unlike every other model it can't be remade from raw/. Each run it rewrites itself
  from its own previous rows, and after each build it saves a copy beside the database
  that the nightly backup picks up (orchestrate/backup.py).

  A registry model is:
      {{ config(materialized='incremental', incremental_strategy='delete+insert',
                unique_key='_rewrite', full_refresh=false,
                post_hook="{{ save_registry('person') }}") }}
  and selects every row it should hold, old and new, with `1 as _rewrite`. Every row
  shares that key, so dbt's delete+insert swaps the whole table for the new rows.
  full_refresh=false: `dbt build --full-refresh` leaves it alone.

  previous_registry(name, empty_select): the rows as they stood before this run.
    - the table itself, normally;
    - the saved file, if the table is missing (a new or rebuilt database);
    - empty_select (no rows, typed columns) if neither exists: the very first build.
  registry_file(name):  <data root>/db/registry_<name>.parquet
  save_registry(name):  post-hook writing that file.
#}

{% macro registry_file(name) -%}
{{ env_var('PIPELINE_DATA_ROOT', '/srv/data') }}/db/registry_{{ name }}.parquet
{%- endmacro %}

{% macro registry_file_exists(name) -%}
    {%- if not execute -%}{{ return(false) }}{%- endif -%}
    {%- set result = run_query("select count(*) from glob('" ~ registry_file(name) ~ "')") -%}
    {{ return(result.columns[0].values()[0] > 0) }}
{%- endmacro %}

{% macro previous_registry(name, empty_select) -%}
    {%- if is_incremental() -%}
        select * exclude (_rewrite) from {{ this }}
    {%- elif registry_file_exists(name) -%}
        select * exclude (_rewrite) from read_parquet('{{ registry_file(name) }}')
    {%- else -%}
        {{ empty_select }}
    {%- endif -%}
{%- endmacro %}

{% macro save_registry(name) -%}
    copy (select * from {{ this }}) to '{{ registry_file(name) }}' (format parquet)
{%- endmacro %}
