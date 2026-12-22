"""Does NBA.com's stats site answer this server? A one-off test before any NBA.com
fetcher is written (decision 0014, wave 2). Saves nothing and writes no log rows.

NBA.com's stats endpoints (the ones the nba_api package wraps) often refuse cloud
servers; a home connection usually gets through when requests are slow. This sends three
requests, five seconds apart, with HowardDB's own User-Agent and the Referer and Origin
the site expects, and prints what came back:

    advanced    leaguedashplayerstats, MeasureType=Advanced (pace, usage, ratings)
    hustle      leaguehustlestatsplayer (deflections, screen assists, box outs)
    tracking    leaguedashptstats, SpeedDistance (speed and distance)

Run on the server, from the repo folder:
    python3 tools/nba_stats_probe.py              # the current season
    python3 tools/nba_stats_probe.py 2025-26      # another season

Standard library only. If every request is refused or times out, NBA.com doesn't let
this server in, and the fallback in decision 0014 applies. Paste the output to Claude.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingest import common  # noqa: E402

STATS = "https://stats.nba.com/stats"
HEADERS = {
    "User-Agent": common.USER_AGENT,
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
}
PAUSE = 5
TIMEOUT = 30

# The parameters NBA.com insists on, even when empty (it answers 400 without them).
DASH = {
    "LastNGames": "0", "MeasureType": "Base", "Month": "0", "OpponentTeamID": "0",
    "PaceAdjust": "N", "PerMode": "PerGame", "Period": "0", "PlusMinus": "N", "Rank": "N",
    "SeasonType": "Regular Season", "LeagueID": "00", "College": "", "Conference": "",
    "Country": "", "DateFrom": "", "DateTo": "", "Division": "", "DraftPick": "",
    "DraftYear": "", "GameScope": "", "GameSegment": "", "Height": "", "Location": "",
    "Outcome": "", "PORound": "", "PlayerExperience": "", "PlayerPosition": "",
    "SeasonSegment": "", "ShotClockRange": "", "StarterBench": "", "TeamID": "0",
    "TwoWay": "", "VsConference": "", "VsDivision": "", "Weight": "",
}


def current_season(today: date | None = None) -> str:
    """NBA.com's season label: 2026-27 from October 2026 on."""
    today = today or date.today()
    start = today.year if today.month >= 8 else today.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def requests(season: str) -> list[tuple[str, str]]:
    def url(endpoint: str, params: dict) -> str:
        return f"{STATS}/{endpoint}?{urllib.parse.urlencode(params)}"
    return [
        ("advanced", url("leaguedashplayerstats", {**DASH, "MeasureType": "Advanced", "Season": season})),
        ("hustle", url("leaguehustlestatsplayer", {"PerMode": "PerGame", "Season": season,
                                                    "SeasonType": "Regular Season", "LeagueID": "00"})),
        ("tracking", url("leaguedashptstats", {"PerMode": "PerGame", "Season": season,
                                               "SeasonType": "Regular Season", "LeagueID": "00",
                                               "PlayerOrTeam": "Player", "PtMeasureType": "SpeedDistance",
                                               "LastNGames": "0", "Month": "0", "OpponentTeamID": "0",
                                               "TeamID": "0"})),
    ]


def summarise(body: bytes) -> str:
    """Row and column counts of NBA.com's resultSets reply, or what went wrong."""
    try:
        data = json.loads(body)
    except ValueError:
        return f"not JSON ({body[:80]!r})"
    sets = data.get("resultSets") or data.get("resultSet") or []
    if isinstance(sets, dict):
        sets = [sets]
    parts = []
    for rs in sets[:2]:
        headers = rs.get("headers") or []
        parts.append(f"{rs.get('name')}: {len(rs.get('rowSet') or [])} rows, {len(headers)} columns "
                     f"({', '.join(str(h) for h in headers[:8])}...)")
    return "; ".join(parts) or "no resultSets"


def main(argv: list[str]) -> int:
    season = argv[0] if argv else current_season()
    print(f"season {season}, {PAUSE} s between requests, {TIMEOUT} s timeout")
    ok = 0
    for i, (name, url) in enumerate(requests(season)):
        if i:
            time.sleep(PAUSE)
        started = time.monotonic()
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                body = response.read()
            took = time.monotonic() - started
            print(f"{name:<9} HTTP {response.status} in {took:.1f} s, {len(body):,} bytes: {summarise(body)}")
            ok += 1
        except urllib.error.HTTPError as exc:
            print(f"{name:<9} HTTP {exc.code} {exc.reason}")
        except Exception as exc:
            print(f"{name:<9} failed after {time.monotonic() - started:.1f} s: {exc!r}")
    print(f"{ok} of 3 answered")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
