#!/usr/bin/env sh
# Install (or update) the public website's build on the server: its venv and its nightly
# timer (decision 0011). Run on the server, as root, from the repo:
#
#     sudo sh ops/site/install.sh
#
# Rerun it after a `git pull` that changes requirements-site.txt or ops/site/. A change to
# the pages in site/ needs no install: the next build picks it up. Safe to rerun.
#
# The unit files hold placeholders, never real names (CLAUDE.md), filled in from the server:
#   @REPO@          this repo's folder
#   @PIPELINE_USER@ the owner of that folder (the pipeline user)
#   @SITE_VENV@     the site's venv: SITE_VENV, default /var/lib/<pipeline user>/site-venv
#   @DATA_ROOT@     PIPELINE_DATA_ROOT, default /srv/data
#
# This does not make the site public. That is one Tailscale command, run once by hand
# (notes/pi-setup.md, "Public website"), so nothing goes on the internet by accident.
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo sh $0" >&2
  exit 1
fi

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
user=$(stat -c %U "$repo")
home=$(getent passwd "$user" | cut -d: -f6)
svenv=${SITE_VENV:-/var/lib/$user/site-venv}
data=${PIPELINE_DATA_ROOT:-/srv/data}

[ -f "$data/db/howarddb.duckdb" ] || { echo "no $data/db/howarddb.duckdb (set PIPELINE_DATA_ROOT=...)" >&2; exit 1; }

# Everything that makes files runs as the pipeline user, umask 027 (notes/pi-setup.md, step 3).
as_pu() { sudo -u "$user" sh -c "cd $home && umask 027 && $1"; }

echo "== site venv $svenv"
[ -x "$svenv/bin/python" ] || as_pu "python3 -m venv $svenv"
as_pu "$svenv/bin/pip install -q --upgrade pip && $svenv/bin/pip install -q -r $repo/requirements-site.txt"
as_pu "$svenv/bin/pip check"
"$svenv/bin/quarto" --version

echo "== site folder $data/site"
as_pu "mkdir -p $data/site"

echo "== service and timer"
for unit in "$here"/*.service "$here"/*.timer; do
  name=$(basename "$unit")
  sed -e "s|@REPO@|$repo|g" -e "s|@PIPELINE_USER@|$user|g" \
      -e "s|@SITE_VENV@|$svenv|g" -e "s|@DATA_ROOT@|$data|g" \
      "$unit" > "/etc/systemd/system/$name"
  chmod 644 "/etc/systemd/system/$name"
  echo "installed $name"
done
systemctl daemon-reload
systemctl enable --now howarddb-site.timer
systemctl list-timers howarddb-site.timer --all

echo
echo "First build now: sudo systemctl start howarddb-site && journalctl -u howarddb-site -n 30"
echo "Then, once, to publish: see notes/pi-setup.md, 'Public website'."
