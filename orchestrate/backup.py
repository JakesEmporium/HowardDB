"""Nightly copy of raw/ and the local config files to the USB drive (decision 0012).

Plain Python, no Dagster import; orchestrate/definitions.py schedules it. By hand, on the
server, from the repo, as the pipeline user: python3 -m orchestrate.backup

Copies, never deletes: a file deleted from raw/ by mistake stays in the backup. The
database isn't copied, because `dbt build` remakes it from raw/, except for the key
registries (decision 0013): they write db/registry_*.parquet after each build, and those
files are copied too, so a rebuilt database gets the same keys back. How to restore is
in notes/pi-setup.md, "Backup".
"""

import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DRIVE = Path("/srv/bulk")
BACKUP = DRIVE / "howarddb-backup"
LOG = "_fetch_log.jsonl"
CONFIGS = ("leagues.yml", "alerts.yml")
REGISTRIES = "registry_*.parquet"


def check(raw: Path, backup: Path, drive: Path) -> None:
    # Unplugged, the drive's folder is an empty one on the main disk: a "backup" there
    # would sit on the same disk as the data.
    if not os.path.ismount(drive):
        raise RuntimeError(f"{drive} isn't mounted: is the USB drive plugged in?")
    if not backup.is_dir():
        raise RuntimeError(f"{backup} is missing: see notes/pi-setup.md, 'Backup'.")
    if not (raw / LOG).exists():
        raise RuntimeError(f"{raw / LOG} is missing, so raw/ doesn't look right: not copying.")
    # The log only ever grows. Smaller than its copy means it was damaged: keep the copy.
    saved = backup / "raw" / LOG
    if saved.exists() and (raw / LOG).stat().st_size < saved.stat().st_size:
        raise RuntimeError(f"{raw / LOG} is smaller than its backup: not copying over it.")


def run(raw: Path | None = None, backup: Path = BACKUP, drive: Path = DRIVE,
        config: Path = REPO / "config") -> str:
    """Returns rsync's summary. Raises if anything couldn't be copied."""
    raw = raw or Path(os.environ.get("PIPELINE_DATA_ROOT", "/srv/data")) / "raw"
    check(raw, backup, drive)
    # .*.tmp: files a fetcher is still writing (ingest/common.py).
    summary = _rsync("--stats", "--exclude=.*.tmp", f"{raw}/", f"{backup / 'raw'}/")
    files = [str(config / name) for name in CONFIGS if (config / name).exists()]
    if files:
        _rsync(*files, f"{backup / 'config'}/")
    registries = sorted(str(p) for p in (raw.parent / "db").glob(REGISTRIES))
    if registries:
        _rsync(*registries, f"{backup / 'registry'}/")
    return summary


def _rsync(*args: str) -> str:
    result = subprocess.run(["rsync", "-a", *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"rsync exited {result.returncode}: {result.stderr.strip()[-2000:]}")
    return result.stdout.strip()


if __name__ == "__main__":
    os.umask(0o027)
    print(run())
