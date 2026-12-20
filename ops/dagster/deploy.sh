#!/usr/bin/env sh
# Deploy the latest main to the server in one step: pull, then ops/dagster/install.sh
# (re-parse dbt, update Dagster's venv, restart Dagster). Run on the server, as root:
#
#     sudo sh /var/lib/PIPELINE_USER/howarddb/ops/dagster/deploy.sh
#
# Use this instead of a bare `git pull`. A pull alone leaves Dagster's dbt manifest
# behind the dbt project: the next dbt build then runs a model Dagster doesn't know and
# fails with KeyError: 'model.howarddb.<model>' (2026-12-20, issue #35).
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo sh $0" >&2
  exit 1
fi

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
user=$(stat -c %U "$repo")

sudo -u "$user" git -C "$repo" pull --ff-only
# exec: run the install.sh just pulled, not a copy read before the pull.
exec sh "$here/install.sh"
