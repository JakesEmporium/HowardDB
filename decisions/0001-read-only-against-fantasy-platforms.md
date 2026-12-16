# 0001. Read-only against fantasy platforms

Date: 2026-09-09
Status: Accepted

## Context

Sleeper's public API is read-only by design — no auth, no write endpoints. Their app
talks to an undocumented GraphQL endpoint that does support writes, and it can be reached
by extracting an auth token from the app. Automated access is the kind of thing platform
terms typically prohibit, and the thing at risk is the account itself.

Yahoo is the one major platform with an official, documented write API (OAuth, supports
setting lineups). ESPN has an unofficial one reachable with session cookies.

## Decision

Read-only. No automated lineup changes on any platform. The engine recommends; a human
executes in the app.

## Consequences

- No account risk, and no dependency on an undocumented endpoint that can break silently.
- Delivery is a phone notification with the *diff* against the current lineup
  ("Start X over Y, +2.4 pts, 61% → 66% win probability"), not a silent write.
- Keeps a human in the loop on the weeks the model recommends something questionable —
  which are the most informative weeks for improving it.
- Produces a natural audit trail of overrides: when the recommendation was rejected, and
  whether that was right.
- Matches how most production ML systems handle consequential decisions, so the
  architecture is the honest one rather than a compromise.
- Rules out a fully autonomous agent. Accepted deliberately; lineup lock is unforgiving
  and a stale injury feed starting a ruled-out player is unrecoverable at 12:59pm Sunday.
