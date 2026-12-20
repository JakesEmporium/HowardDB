#!/usr/bin/env sh
# Install (or update) Dagster on the server: its venv, its instance folder, the dbt
# manifest it reads, and its two services. Run on the server, as root, from the repo:
#
#     sudo sh ops/dagster/install.sh
#
# Rerun it after every `git pull` that changes dbt/, orchestrate/ or requirements-dagster.txt:
# it re-parses dbt and restarts Dagster so the UI shows the new code. Safe to rerun.
# ops/dagster/deploy.sh does the pull and then this, so the two can't drift apart.
#
# The unit files hold placeholders, never real names (CLAUDE.md), filled in from the server:
#   @REPO@          this repo's folder
#   @PIPELINE_USER@ the owner of that folder (the pipeline user)
#   @VENV@          the pipeline venv (has dbt): VENV, default /var/lib/<pipeline user>/venv
#   @DAGSTER_VENV@  Dagster's own venv: DAGSTER_VENV, default /var/lib/<pipeline user>/dagster-venv
#   @DATA_ROOT@     PIPELINE_DATA_ROOT, default /srv/data
#   @DAGSTER_HOME@  <data root>/dagster: run history and logs
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo sh $0" >&2
  exit 1
fi

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
user=$(stat -c %U "$repo")
home=$(getent passwd "$user" | cut -d: -f6)
venv=${VENV:-/var/lib/$user/venv}
dvenv=${DAGSTER_VENV:-/var/lib/$user/dagster-venv}
data=${PIPELINE_DATA_ROOT:-/srv/data}
dhome=$data/dagster

[ -x "$venv/bin/dbt" ] || { echo "no dbt at $venv/bin/dbt (set VENV=...)" >&2; exit 1; }
[ -d "$data/raw" ] || { echo "no $data/raw (set PIPELINE_DATA_ROOT=...)" >&2; exit 1; }

# Everything below that makes files runs as the pipeline user, with umask 027
# (notes/pi-setup.md, step 3).
as_pu() { sudo -u "$user" sh -c "cd $home && umask 027 && $1"; }

echo "== Dagster venv $dvenv"
[ -x "$dvenv/bin/python" ] || as_pu "python3 -m venv $dvenv"
as_pu "$dvenv/bin/pip install -q --upgrade pip && $dvenv/bin/pip install -q -r $repo/requirements-dagster.txt"
as_pu "$dvenv/bin/pip check"
"$dvenv/bin/dagster" --version

echo "== instance folder $dhome"
as_pu "mkdir -p $dhome && cp $here/dagster.yaml $dhome/dagster.yaml"

echo "== dbt manifest for Dagster"
as_pu "cd $repo/dbt && PIPELINE_DATA_ROOT=$data $venv/bin/dbt parse --quiet --target-path target/dagster"

echo "== check the code loads"
as_pu "cd $repo && DAGSTER_HOME=$dhome PIPELINE_DATA_ROOT=$data HOWARDDB_VENV=$venv $dvenv/bin/dagster definitions validate -m orchestrate.definitions"

echo "== services"
for unit in "$here"/*.service; do
  name=$(basename "$unit")
  sed -e "s|@REPO@|$repo|g" -e "s|@PIPELINE_USER@|$user|g" -e "s|@VENV@|$venv|g" \
      -e "s|@DAGSTER_VENV@|$dvenv|g" -e "s|@DATA_ROOT@|$data|g" -e "s|@DAGSTER_HOME@|$dhome|g" \
      "$unit" > "/etc/systemd/system/$name"
  chmod 644 "/etc/systemd/system/$name"
  echo "installed $name"
done
systemctl daemon-reload
for unit in "$here"/*.service; do
  name=$(basename "$unit")
  systemctl enable -q "$name"
  systemctl restart "$name"
done
sleep 5
systemctl --no-pager --lines=0 status howarddb-dagster-webserver.service howarddb-dagster-daemon.service
echo
echo "UI on this machine: http://127.0.0.1:3000. For the tailnet, once: sudo tailscale serve --bg --https=8443 3000"
echo "(port 8443: 443 is the public website, decision 0011)"
