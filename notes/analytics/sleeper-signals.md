# Sleeper signals — first pass

Status: **thinking, not decided.** Captured 2026-09-09 so it isn't lost. Open questions
are marked and are mine to settle.

## The framing

A sleeper isn't a player who scores well — it's a player who scores well *relative to
what everyone expected*. So the target variable is probably not fantasy points but
**points over market expectation**: over the platform projection, over ADP, over the
implied team total.

Consequence for the build: market expectation has to be a first-class table in the
warehouse and a **feature**, not just a benchmark used for scoring at the end. The plan
currently has it downstream in phase 08. It likely needs to move upstream into phase 06.

## 1. Opportunity displacement

Strongest of the three, because volume is far more predictable than efficiency. Targets,
carries, snap share and route participation are role-driven and stable. Yards per carry
is close to noise.

Mechanic: build a **team-week volume budget** (teams run a fairly stable play count, so
targets and carries are a share problem). Compute each player's share. When someone is
ruled out, ask who absorbs it.

Pro-rata redistribution is wrong. The real question is conditional: what was this
player's target share *in games where the man ahead of him was inactive*?

**Open — shrinkage.** "Games where the WR1 was out" is often n=2. Raw conditional shares
will be wild. Needs regularization toward the unconditional share, weighted by evidence.
Empirical Bayes is the obvious candidate. Specify this properly rather than hand-waving it.

**Leading indicator worth building for:** practice participation. nflverse carries the
Wed/Thu/Fri reports, and a Wednesday DNP is predictive of Sunday inactive. Most casual
players react to the inactive list ~90 min before kickoff — this is three days earlier.
Requires *capturing the reports as they change*, which is the SCD work in phase 05.

## 2. Matchup

"Points allowed to position" is the standard metric and it's broken three ways:

- **Schedule contamination** — a defense that faced three elite QBs looks terrible.
- **Game-script contamination** — volume allowed and efficiency allowed get conflated.
- **Small samples** — six to ten games by mid-season.

Better: per-play efficiency allowed, opponent-adjusted. nflfastR already computes EPA per
play, so EPA per dropback allowed and success rate allowed come nearly free once the
play-by-play is loaded.

**Open — does this beat Vegas?** The betting line has already priced the matchup. A
hand-built metric only earns its place if it adds something beyond the implied team
total. Make this an explicit experiment (fit with and without, held-out seasons), not an
assumption. Prior: adds a little at position level (defenses specifically weak against
TEs), close to nothing at team level.

## 3. Momentum

Mostly mean reversion misread — but there's a real thing inside it, and it's a mixture of
two components that point in opposite directions:

- **Role trend — real.** Snap share, route participation, target share climbing over
  three weeks. Players earning playing time tend to keep it. Genuine breakout indicator.
- **Efficiency trend — mostly noise, likely anti-predictive.** Yards per target, and TD
  rate above all. Three TDs in two weeks is a regression flag; that player is probably
  *overpriced* next week.

So: don't build a single momentum score. Decompose trailing-window trend into volume and
efficiency components and expect opposite signs.

**Testable now, no Pi required.** Split trailing 3-week trend into volume and efficiency
components, regress next week's points on both, check whether efficiency trend comes back
negative. Self-contained, runs against 25 seasons of nflverse history on a laptop, and
the answer is interesting either way.

## Open questions carried over from the evaluation discussion

- Accuracy vs decision quality — which is the top-line metric?
- Loss function, and whether error gets weighted by whether the player was startable
- Weekly points are zero-inflated with a long right tail; Gaussian is wrong. Hurdle
  model, Tweedie, or pure quantile regression?
- Player outcomes are correlated (QB/WR1). Independent sampling in the simulator will
  understate lineup variance and bias win probabilities. **Gap in the current plan.**
- Sample size: ~170 real lineup decisions per season. Be humble about claimed edges, and
  hold out a season touched exactly once.
