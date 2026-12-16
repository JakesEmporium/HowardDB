# "What if I'd followed this advice?" backtest (planning, 2026-12-13)

**Status: planning.** Scope decided 2026-12-13: **lineups only (start/sit) first**, with waivers and full-season simulation as possible later extensions.

## The question

For each past week in each league: if I had set my lineup by strategy X instead of
how he actually set it, how many points and wins would he have gained? This measures
**decision quality**, the metric that matters, not projection accuracy.

## What it needs

| Need | Source | Status |
|---|---|---|
| Actual starters and bench each week | Sleeper `/league/<id>/matchups/<week>` (`starters`, `players`, `points`) | Available; earlier seasons via `previous_league_id` |
| Opponents' actual scores | Same endpoint, grouped by `matchup_id` | Available |
| Scoring and lineup slots | `/league/<id>` | Available per season |
| Roster changes | `/league/<id>/transactions/<week>` | Available |
| Sleeper projections as of before lock | Undocumented projections endpoint | Backfill likely gives the final pre-game number, timing unconfirmed; snapshot from now on |
| Expert rankings as of the time | No free historical source found | Capture going forward if wanted |
| My own models | Walk-forward predictions (planning doc, Stage 5) | Later |

## Strategies

Each strategy picks the best legal lineup from my **actual roster that week**, under
that league's slots and scoring:

1. My real lineup: the baseline everything is measured against
2. Sleeper projections
3. Trailing 4-week average
4. My own models, as they are built
5. Hindsight-perfect lineup: the ceiling, never a strategy

**As-of rule for this backtest:** only information available before each player's lock
counts, because it grades decisions made before kickoff (`known-as-of.md`).
`ff_opportunity` expected points are computed after the game, so they can't be a
strategy. A Thursday player has to be decided with Thursday's information.

## Scoring the comparison

- **Points over the actual lineup**, per week, compared in pairs (same week, same
  roster), with bootstrap confidence intervals.
- **Wins flipped:** re-score each matchup against the opponent's actual score. This is
  what I care about most, and it's the noisiest: about 14 regular-season weeks a
  season, so a few flips either way are mostly luck.
- **Lineup efficiency:** points as a share of the hindsight-perfect lineup.

## Where it fits

The Sleeper-vs-me comparison can run as soon as league history and the projections
backfill are ingested, well before any model exists. It's a good first analytics product
("how much did I leave on the bench?"). My own models join later, and from then on
this is the scoreboard for every model.

## Designed to extend

Lineups-only comes first, but the pieces are shaped so waivers and a full season can be
added later without a rewrite:

- **Strategy = a function, not a table of results.** Each strategy takes
  `(league, week, roster, available_players, info_as_of)` and returns a decision. For
  lineups, `available_players` is just the roster. Adding waivers widens it to roster plus
  free agents, so the strategy code doesn't change shape.
- **The roster is an input, not an assumption.** Lineups-only reads the actual roster
  each week from `fct_lineup`. A later full simulation carries a *simulated* roster from
  week to week instead, using the same interface.
- **Results go to one table,** `fct_backtest_decision` (league × week × strategy ×
  `run_id`), holding the chosen lineup, points, the opponent's points and win/loss, so
  adding a strategy or a scope is a new `run_id`, not a new table.
- **Free-agent pool by week** is the data waivers will need: rebuild it from
  `fct_transaction` plus rosters. Ingest transactions now, even though lineups-only
  doesn't use them.
- Lineup-only results stay the trusted baseline, because every strategy there faces the
  identical roster. The more simulated a scope is, the more it depends on assumptions
  about other managers, so later scopes should report against it, not replace it.

## Open

- League IDs.
