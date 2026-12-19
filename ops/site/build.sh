#!/usr/bin/env sh
# Build the public website (decision 0011). Run by howarddb-site.service each night, as the
# pipeline user; by hand: sudo systemctl start howarddb-site
#
#   1. site/export.py writes the public extracts (read-only on the database)
#   2. quarto renders site/ into plain HTML files
#   3. the new files replace <data root>/site/www, which Tailscale Funnel serves
#
# If step 1 or 2 fails, the old site stays up and the service shows as failed.
set -eu

repo=${HOWARDDB_REPO:?}
venv=${SITE_VENV:?}
data=${PIPELINE_DATA_ROOT:-/srv/data}
site=$data/site
work=$site/build

rm -rf "$work"
mkdir -p "$work"

echo "== export"
"$venv/bin/python" "$repo/site/export.py" "$work/data"

echo "== render"
HOWARDDB_SITE_DATA="$work/data" QUARTO_PYTHON="$venv/bin/python" PATH="$venv/bin:$PATH" \
  "$venv/bin/quarto" render "$repo/site" --output-dir "$work/www" --no-cache

echo "== publish"
# Two renames: a reader sees the old site or the new one, never half of each.
[ -d "$site/www" ] && mv "$site/www" "$site/www.old"
mv "$work/www" "$site/www"
rm -rf "$site/www.old" "$work"
echo "published $(find "$site/www" -name '*.html' | wc -l) pages to $site/www"
