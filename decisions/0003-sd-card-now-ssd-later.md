# 0003. Storage: SD card now, SSD later, all data under /srv/data

Date: 2026-12-12
Status: Accepted

Decided in the planning doc "Fantasy pipeline: end-to-end process map and decisions"
(Stage 8, Decision A), https://claude.ai/artifact/7mgdCLDFTQ1P66zATqvgRw. That doc
referred to it as 0002 before it was committed; 0002 was already taken by the
metadata decision, so it's 0003 here.

## Context

The Pi boots from a **64GB** microSD card. It reports 59.5G, and about 55GB is usable
after the OS. (This replaces the 128GB card in the earlier notes.)

DuckDB's speed depends on how fast it can read the disk. The Pi's SD interface manages
roughly 40 MB/s; an SSD over USB 3 manages roughly 300 MB/s. SD cards also report nothing
about their own health and can die without warning after a power cut mid-write.

Options considered:

| Option | For | Against |
|---|---|---|
| SD card only | Nothing to buy, one device | ~40 MB/s limits every query; dies silently |
| Boot from SD, data on a USB 3 SSD | Fast warehouse | Two devices; SSD must mount by UUID in fstab |
| Boot everything from the SSD | Fastest, one device, card freed | EEPROM update first; some SSDs need a powered hub |

## Decision

SD card only for now, SSD later.

- All pipeline data lives under **`/srv/data`**, and code reads that path from config,
  never hardcoded.
- Adding the SSD later is: rsync the folder, mount the SSD at `/srv/data` by UUID,
  restart. No code changes.
- Run `rpi-eeprom-update` early, so booting from the SSD stays an option.

## Consequences

- Planned data is about 20GB, mostly play-by-play: a few GB as parquet, and about the
  same again in DuckDB. That fits on the card.
- Keep at least 20% of the card free, load recent seasons of play-by-play first, and
  **alert at 80% full**. Hitting that alert is the trigger to buy the SSD.
- Queries stay slow (~40 MB/s) until then. That's fine for development.
- Shut down cleanly (or add a small UPS), because power cuts mid-write are what kill
  SD cards.
