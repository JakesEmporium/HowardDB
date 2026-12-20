"""Send an alert to your phone through ntfy (issue #27).

Plain Python, no Dagster import; orchestrate/health.py decides when to call it.

Messages pass through ntfy's public server, so they say only which job failed and at which
step: never error text, which could hold league IDs or server paths. Read the details in
the Dagster UI.

The address is in config/alerts.yml on the server (git ignores it): anyone who knows the
topic name can read the alerts. config/alerts.example.yml shows the format. To test it,
on the server, from the repo, as the pipeline user:

    /var/lib/PIPELINE_USER/dagster-venv/bin/python -m orchestrate.alerts
"""

import time
import urllib.request
from collections.abc import Iterable
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "alerts.yml"
TRIES = 3
PAUSE = 5  # seconds between tries


def load_url(path: Path = CONFIG) -> str:
    import yaml
    if not path.exists():
        raise RuntimeError(f"{path} is missing, so no alert can be sent: copy "
                           "config/alerts.example.yml to it and fill in your ntfy topic.")
    url = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("ntfy_url")
    if not isinstance(url, str) or not url.startswith("https://") or "REPLACE" in url:
        raise RuntimeError(f"ntfy_url in {path} must be your own https:// topic address.")
    return url


def failure_message(job: str, steps: Iterable[str]) -> str:
    steps = sorted(set(steps))
    return f"{job} failed" + (f" at: {', '.join(steps)}" if steps else "") + ". Details in the Dagster UI."


def send(message: str, title: str = "HowardDB") -> None:
    """Raises if ntfy can't be reached after a few tries, so the failure shows in Dagster."""
    request = urllib.request.Request(
        load_url(), data=message.encode("utf-8"),
        headers={"Title": title, "Priority": "high", "User-Agent": "howarddb"},
    )
    for attempt in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=15):
                return
        except OSError as exc:  # URLError, HTTPError and timeouts
            if attempt == TRIES:
                # Not the URL: it holds the private topic name. Nor the cause, same reason.
                raise RuntimeError(f"ntfy alert not sent: {type(exc).__name__}") from None
            time.sleep(PAUSE)


if __name__ == "__main__":
    send("Test alert: if you can read this, alerts work.")
    print("sent: check your phone")
