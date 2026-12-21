{#
  person_name_key(col): a person's name boiled down for a strict name match (decision 0013,
  match step 5): lower case, accents dropped, the suffixes Jr, Sr, II, III, IV and V
  dropped, then everything but letters. "D'Angelo Ponds Jr." -> dangeloponds.
#}
{% macro person_name_key(col) -%}
    regexp_replace(
        regexp_replace(lower(strip_accents(coalesce({{ col }}, ''))), '\b(jr|sr|ii|iii|iv|v)\b\.?', '', 'g'),
        '[^a-z]', '', 'g'
    )
{%- endmacro %}
