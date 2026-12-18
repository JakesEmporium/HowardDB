{#
  wd_date(time_text)  A Wikidata time value ("+1973-08-17T00:00:00Z") as a date. Wikidata
                      writes an unknown month or day as 00 (year-only precision:
                      "+2026-00-00T..."), which becomes 01, so check the precision column
                      before reading a day. Null for anything else (BCE, malformed).
#}
{% macro wd_date(time_text) -%}
    try_cast(replace(substr({{ time_text }}, 2, 10), '-00', '-01') as date)
{%- endmacro %}
