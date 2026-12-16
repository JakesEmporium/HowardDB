"""Print a one-screen overview of bronze: what's on disk and what the fetch log says.

Run on the server as ADMIN_USER (reading only; ADMIN_USER is in the PIPELINE_USER group):
    /var/lib/PIPELINE_USER/venv/bin/python tools/bronze_overview.py
Point PIPELINE_DATA_ROOT at a copy to run it on the desktop.
"""

import os
import sys

import duckdb

root = os.environ.get("PIPELINE_DATA_ROOT", "/srv/data")
raw = f"{root}/raw"
con = duckdb.connect()  # in memory: reads files, writes nothing

print(f"Bronze under {raw}\n\nFiles on disk, by source and dataset")
con.sql(f"""
    select regexp_extract(filename, 'domain=([^/]+)', 1)  as domain,
           regexp_extract(filename, 'source=([^/]+)', 1)  as source,
           regexp_extract(filename, 'dataset=([^/]+)', 1) as dataset,
           count(*)                                        as files,
           round(sum(size) / 1e6, 1)                       as mb
    from read_blob('{raw}/domain=*/**/*.*')
    group by all
    order by domain, source, dataset
""").show(max_rows=200)

if os.path.exists(f"{raw}/_fetch_log.jsonl"):
    print("Fetch log: last attempt and outcome counts per dataset")
    con.sql(f"""
        select source, dataset,
               max(fetched_at)                                   as last_attempt,
               max(fetched_at) filter (status = 'saved')         as last_saved,
               count(*) filter (status = 'saved')                as saved,
               count(*) filter (status = 'skipped_unchanged')    as unchanged,
               count(*) filter (status = 'failed')               as failed
        from read_json('{raw}/_fetch_log.jsonl')
        group by all
        order by source, dataset
    """).show(max_rows=200)
else:
    print("No fetch log yet.", file=sys.stderr)
