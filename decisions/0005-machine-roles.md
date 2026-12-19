# 0005. Machine roles: Pi collects, desktop analyses, laptop visualizes

Date: 2026-12-12
Status: Accepted

## Context

Three machines are available: the Raspberry Pi 4 (`PI_HOST`, 4GB RAM, always on), the Linux
desktop (CachyOS, x86_64), and a Windows 11 laptop. Power BI Desktop is the preferred
visualization tool because it is the tool used at work, but it runs only on Windows, and
the VM on the desktop has too little allocated to run it.

DuckDB allows one writer at a time, and network file systems break its locking, so no
machine should open the Pi's live DuckDB file over the network.

## Decision

| Machine | Job | Reads |
|---|---|---|
| Pi `PI_HOST` | Collect and transform: fetchers, DuckDB, dbt, scheduling, alerts | The internet |
| Linux desktop | Analyse and model: notebooks, training, backtests, OpenMetadata | On-demand copy of `/srv/data`, pulled by hand |
| Windows laptop | Visualize: Power BI Desktop (leading option, not final) | Gold parquet exports from the Pi |

The Pi is the only machine that writes pipeline data. The others read copies or exports.

Amended 2026-12-19: the server is now the MINISFORUM UM790 Pro, not the Pi. The Pi's row
moved to it unchanged (`notes/pi-setup.md`, "The UM790"). Read "Pi" below as "the server".

## Consequences

- ~~The nightly backup to the desktop doubles as the analysis copy.~~ Amended 2026-12-13:
  the desktop isn't on every night, so it **pulls a copy of `/srv/data` on demand**
  (rsync over SSH as `ADMIN_USER`, reading through the `PIPELINE_USER` group). The Pi keeps
  collecting on its own schedule. Off-Pi backup is no longer implied by this and needs its
  own answer (see `notes/bronze-inventory.md`).
- The Pi needs a gold-layer parquet export step after each run, written atomically
  (temp name, then rename), and a read-only share (Samba) the laptop can reach.
- Models trained on the desktop are saved as files and copied to the Pi for weekly
  scoring.
- If the visualization tool changes, only the laptop's row changes; the Pi still exports
  gold parquet.
