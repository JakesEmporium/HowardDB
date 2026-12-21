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

{#
  nfl_position_group(col): a position, as Sleeper or nflverse spells it, in nflverse's
  position groups: QB, RB, WR, TE, OL, DL, LB, DB, SPEC. Null for anything else.
#}
{% macro nfl_position_group(col) -%}
    case
        when {{ col }} in ('QB')                                then 'QB'
        when {{ col }} in ('RB', 'FB')                          then 'RB'
        when {{ col }} in ('WR')                                then 'WR'
        when {{ col }} in ('TE')                                then 'TE'
        when {{ col }} in ('K', 'P', 'LS')                      then 'SPEC'
        when {{ col }} in ('OL', 'OT', 'OG', 'G', 'T', 'C')     then 'OL'
        when {{ col }} in ('DL', 'DE', 'DT', 'NT')              then 'DL'
        when {{ col }} in ('LB', 'ILB', 'OLB', 'MLB')           then 'LB'
        when {{ col }} in ('DB', 'CB', 'S', 'SS', 'FS', 'SAF')  then 'DB'
    end
{%- endmacro %}
