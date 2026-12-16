-- One lookup table for "what does this column mean", across nflverse and Sleeper.
-- One row per dataset and field, latest definition only. The first silver model: it
-- merges columns that bronze keeps apart (Field/field_name/status, data_type/Type...).
--
-- nflverse: the newest saved copy of each dictionary, spread to every dataset it covers
-- (one NGS dictionary describes ngs_passing, ngs_receiving and ngs_rushing).
-- Sleeper: the hand-written seed. Fields inside JSON use a dotted path (stats.pts_ppr).
-- A dataset with no dictionary has no rows: notes/inbox.md lists those gaps.
--
-- Look a field up:  select * from silver_nfl.slv_nfl__field_dictionary where field ilike '%epa%'

with nflverse_latest as (
    select *
    from {{ ref('brz_nflverse__dictionaries') }}
    qualify fetched_at = max(fetched_at) over (partition by dictionary)
),

-- Which of our datasets each nflverse dictionary describes. Mirrors covers= in
-- ingest/nflverse_dictionaries.py; tests/test_dbt_sources.py checks they agree.
covers as (
    select * from (values
        ('pbp', 'pbp'),
        ('player_stats', 'player_stats'),
        ('team_stats', 'team_stats'),
        ('ff_playerids', 'ff_playerids'),
        ('ff_rankings', 'ff_rankings'),
        ('ff_opportunity', 'ff_opportunity'),
        ('rosters', 'rosters_weekly'),
        ('schedules', 'schedules'),
        ('nextgen_stats', 'ngs_passing'),
        ('nextgen_stats', 'ngs_receiving'),
        ('nextgen_stats', 'ngs_rushing'),
        ('pfr_passing', 'pfr_advstats_pass'),
        ('draft_picks', 'draft_picks'),
        ('snap_counts', 'snap_counts'),
        ('espn_qbr', 'qbr_weekly'),
        ('espn_qbr', 'qbr_season'),
        ('combine', 'combine'),
        ('injuries', 'injuries'),
        ('depth_charts', 'depth_charts'),
        ('trades', 'trades'),
        ('officials', 'officials'),
        ('contracts', 'contracts'),
        ('participation', 'participation'),
        ('roster_status', 'rosters_weekly'),
        ('players', 'players'),
        ('ftn_charting', 'ftn_charting')
    ) as t(dictionary, dataset)
),

nflverse as (
    select
        'nflverse'                                as source,
        c.dataset,
        -- roster_status lists codes, not columns: shown as status = ACT and so on.
        coalesce(n.field, n.field_name, 'status = ' || n.status) as field,
        n.description,
        coalesce(n.data_type, n.type, n.field_type) as data_type,
        'nflverse'                                as described_by,
        n.dictionary                              as source_dictionary,
        n.data_frame                              as note,
        n.fetched_at                              as as_of
    from nflverse_latest as n
    join covers as c using (dictionary)
    -- We fetch only ffopportunity's weekly files; its play-level fields would mislead.
    where n.dictionary <> 'ff_opportunity' or n.data_frame ilike '%weekly%'
),

sleeper as (
    select
        'sleeper'                                 as source,
        dataset,
        field,
        description,
        data_type,
        described_by,
        dataset                                   as source_dictionary,
        cast(null as varchar)                     as note,
        cast(null as timestamptz)                 as as_of
    from {{ ref('dictionary_sleeper') }}
)

select * from nflverse
union all
select * from sleeper
