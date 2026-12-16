# Known-as-of: an analysis consideration, not a platform rule

Added 2026-12-16. Earlier plans stated "never use a fact you couldn't have known yet"
as a principle for the whole platform (the old build phase 5, and in passing in
decisions 0002 and 0004). That is now a question to weigh per analysis, not a rule.

## The question to ask

What is this analysis for?

- **Grading or backtesting a pre-game call** (a projection, a start/sit, a lineup):
  use only what existed before kickoff or lock. A projection isn't useful once the game
  has started, and post-kickoff information makes a past projection look better than it
  was. Examples: the last pre-game injury report, not the final one; the forecast at
  decision time, not the weather that happened.
- **Learning from what happened:** hindsight is fine and often better. To learn how a
  player performs in rain, look at the games where it actually rained, not the ones where
  rain was forecast.
- **Descriptive and fan analytics** (records, history, "how did X go"): use the final
  values freely.

## Where the two meet

A pattern learned from actuals can still feed a pre-game projection, but at prediction
time its input is the forecast. For example, "this player loses 15% in heavy rain"
comes from actual weather; the projection then applies it to the chance of heavy rain in
the forecast. When backtesting that projection, fit the pattern on earlier seasons only,
so the backtest doesn't learn from the games it is grading.

## What the platform does instead

- Keep the timing data so either view is possible: fetch times on every bronze file,
  issue times on forecasts, report times on injuries, history with valid-from and
  valid-to in silver.
- Keep forecast and observed weather in separate tables, so an analysis picks on purpose.
- Each feature table says which view it takes (as-of a decision time, or hindsight).
  Pre-game tables get a test that every input predates the decision time.
