#!/usr/bin/env sh
# Install (or update) HowardDB's systemd services and timers. Run on the server, as root:
#
#     sudo sh ops/systemd/install.sh
#
# The unit files in this folder hold placeholders, never real names (CLAUDE.md). This fills
# them in from the server itself:
#   @REPO@           this repo's folder
#   @PIPELINE_USER@  the owner of that folder (the pipeline user)
#   @VENV@           VENV, default /var/lib/<pipeline user>/venv
#   @DATA_ROOT@      PIPELINE_DATA_ROOT, default /srv/data
# then copies them to /etc/systemd/system and enables every timer. Safe to rerun.
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo sh $0" >&2
  exit 1
fi

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
user=$(stat -c %U "$repo")
venv=${VENV:-/var/lib/$user/venv}
data=${PIPELINE_DATA_ROOT:-/srv/data}

[ -x "$venv/bin/python" ] || { echo "no python at $venv/bin/python (set VENV=...)" >&2; exit 1; }
[ -d "$data/raw" ] || { echo "no $data/raw (set PIPELINE_DATA_ROOT=...)" >&2; exit 1; }

for unit in "$here"/*.service "$here"/*.timer; do
  name=$(basename "$unit")
  sed -e "s|@REPO@|$repo|g" -e "s|@PIPELINE_USER@|$user|g" \
      -e "s|@VENV@|$venv|g" -e "s|@DATA_ROOT@|$data|g" "$unit" > "/etc/systemd/system/$name"
  chmod 644 "/etc/systemd/system/$name"
  echo "installed $name"
done

systemctl daemon-reload
for timer in "$here"/*.timer; do
  systemctl enable --now "$(basename "$timer")"
done
systemctl list-timers 'howarddb-*' --all
