# Pi server setup, as run by hand (source for `setup.sh`)

Everything that makes a box the pipeline server, in order, with the gotchas hit along the
way. `setup.sh` (repo root, 2026-12-19) runs steps 1–6, 9 and 10, plus UTC and key-only SSH; this file
explains them. Moving servers: see "Moving to a new server" at the end.

Run as `ADMIN_USER` (a sudo user) over SSH. Paths assume Debian 13. `PI_HOST`, `PI_IP`,
`ADMIN_USER` and `PIPELINE_USER` are placeholders: see the README's "Placeholders" table.

## Before this (2026-12-12, details in `notes/inbox.md`)

- OS: Raspberry Pi OS Lite 64-bit (Debian 13 trixie), hostname `PI_HOST`, user `ADMIN_USER`.
- SSH: public-key only, password login off.
- Timezone UTC, NTP synced.
- `/srv/data` created (decision 0003).

## 1. Pipeline user (2026-12-13)

```
sudo adduser --system --group --home /var/lib/PIPELINE_USER --shell /usr/sbin/nologin PIPELINE_USER
sudo chmod 750 /var/lib/PIPELINE_USER
```

- System user: low UID, no password, no login shell. Programs run as it; nobody logs in.
- `adduser` creates the home as 755 (world-readable). Tighten to 750: the deploy key and
  `.env` live there.

## 2. Data folder

```
sudo chown PIPELINE_USER:PIPELINE_USER /srv/data
sudo chmod 2750 /srv/data
sudo usermod -aG PIPELINE_USER ADMIN_USER
```

- `2750`: owner full, group read + enter, others nothing; leading `2` = setgid, so every
  new file and folder inherits the `PIPELINE_USER` group, all the way down.
- `-aG`, never `-G` alone: without `-a` it replaces ADMIN_USER's groups and drops `sudo`.
- Group membership applies at next login: reconnect SSH.
- After the handover `ADMIN_USER` can't delete files in `/srv/data` (deleting needs write on the
  directory). Expected; use `sudo` if needed.

## 3. umask (the gotcha)

The Pi's default umask is `0002`, and `sudo -u` carries the caller's umask over, so files
come out group-writable. Every command that creates files as `PIPELINE_USER` runs as:

```
sudo -u PIPELINE_USER sh -c 'cd /var/lib/PIPELINE_USER && umask 027 && <command>'
```

- `sh -c`: `cd` and `umask` only last for the shell they run in.
- `cd` first: sudo keeps ADMIN_USER's working directory, which PIPELINE_USER can't read.
- systemd units set `UMask=0027`; fetchers call `os.umask(0o027)` (see
  `notes/bronze-inventory.md`).

## 4. Deploy key

```
sudo -u PIPELINE_USER mkdir -m 700 /var/lib/PIPELINE_USER/.ssh
sudo -u PIPELINE_USER ssh-keygen -t ed25519 -f /var/lib/PIPELINE_USER/.ssh/github_deploy -N "" -C "PI_HOST PIPELINE_USER deploy"
printf 'Host github.com\n    IdentityFile ~/.ssh/github_deploy\n    IdentitiesOnly yes\n' | sudo -u PIPELINE_USER tee /var/lib/PIPELINE_USER/.ssh/config
sudo -u PIPELINE_USER chmod 600 /var/lib/PIPELINE_USER/.ssh/config
sudo cat /var/lib/PIPELINE_USER/.ssh/github_deploy.pub
```

- No passphrase: timers pull unattended. Acceptable because the key is read-only, one repo.
- `| sudo -u … tee file`, not `> file`: a `>` redirect runs as ADMIN_USER, who can't write there.
- `chmod 600` on `config`: SSH rejects a config others could edit ("Bad owner or
  permissions"). It came out 664 because of the umask in step 3.
- Register the `.pub` line in the **repo's** Settings → Deploy keys (not account SSH keys),
  **write access unchecked**. Code only flows desktop → GitHub → Pi. If the Pi ever needs
  to push, use a second, separate key.
- Test: `sudo -u PIPELINE_USER ssh -T git@github.com` greets `JakesEmporium/HowardDB`
  (the repo, not the user). On first connect, check GitHub's ED25519 fingerprint before
  `yes`: `SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU`.

## 5. Clone

```
sudo -u PIPELINE_USER sh -c 'cd /var/lib/PIPELINE_USER && umask 027 && git clone git@github.com:JakesEmporium/HowardDB.git howarddb'
```

- Over SSH, not HTTPS: the deploy key only works over SSH.
- Run git as the owner: `sudo -u PIPELINE_USER git -C /var/lib/PIPELINE_USER/howarddb …`.
  As `ADMIN_USER`, git refuses ("dubious ownership"). **Do not add a `safe.directory`
  exception:** repo config can define commands git runs as whoever calls it, so trusting
  PIPELINE_USER's repo would let a compromised pipeline user run code as `ADMIN_USER` (who has sudo).

## 6. Venv

```
sudo -u PIPELINE_USER sh -c 'cd /var/lib/PIPELINE_USER && umask 027 && python3 -m venv venv && venv/bin/pip install -r howarddb/requirements.txt'
```

- Separate from `ADMIN_USER`'s `~/venvs/pipeline` (now a personal scratch venv), so nothing ADMIN_USER
  installs runs as the pipeline.
- No activation: call `venv/bin/python`, `venv/bin/dbt` directly, as timers will.
- Check: `venv/bin/dbt --version`, `venv/bin/pip check`. About 516 MB.
- Symlinks in the venv show `rwxrwxrwx`; Linux ignores symlink permissions, so that's fine.

## 7. Repo renamed to howarddb (2026-12-15, one time on the existing Pi)

The GitHub repo was renamed `fantasy-pipeline` → `howarddb` (decision 0006). Steps 4–6
above now show the new name. On a Pi cloned before the rename, run once:

```
sudo -u PIPELINE_USER mv /var/lib/PIPELINE_USER/fantasy-pipeline /var/lib/PIPELINE_USER/howarddb
sudo -u PIPELINE_USER git -C /var/lib/PIPELINE_USER/howarddb remote set-url origin git@github.com:JakesEmporium/HowardDB.git
sudo -u PIPELINE_USER git -C /var/lib/PIPELINE_USER/howarddb pull
```

- The deploy key belongs to the repo, not its name, so it keeps working.
- The venv sits beside the checkout (`/var/lib/PIPELINE_USER/venv`), not inside it, so the
  move doesn't touch it.
- Dagster's services hold the checkout's path: after a move, rerun
  `sudo sh ops/dagster/install.sh` from the new checkout and it fills in the new paths.

## 8. Windows laptop access (2026-12-14)

The laptop has its own key (`C:\Users\<you>\.ssh\id_ed25519`), added to `ADMIN_USER`'s
`~/.ssh/authorized_keys` **from the desktop**: password login is off, so only a machine
already let in can add another key. Laptop setup:

- `C:\Users\<you>\.ssh\config` with a `Host pi` entry (HostName `PI_HOST.local`, User
  `ADMIN_USER`), so `ssh pi` works. Fallback if `.local` fails: the Pi's IP, `PI_IP`
  on 2026-12-14 (a router reservation keeps it fixed).
- Windows' built-in `ssh-agent` service set to start automatically, plus `ssh-add` once,
  so the passphrase is typed once rather than on every connect.
- Tailscale (set up 2026-12-18) now reaches the Pi from anywhere: `ssh pi` points at the
  Pi's tailnet name instead of `PI_HOST.local`. SSH keys are still required; Tailscale
  only decides which devices can reach the Pi. Explained in `guides/ssh-setup.html`.

## 9. Automatic security updates (in `setup.sh` 2026-12-19)

`unattended-upgrades`, with Debian's defaults: security updates only, daily, no automatic
reboot. Kernel updates wait for a manual reboot (`/run/reboot-required` exists when one is
due). Turned on by hand on the Pi on 2026-12-12 (`notes/inbox.md`).

## 10. Sudo rule (decided 2026-12-19, in `setup.sh`)

```
ADMIN_USER ALL=(PIPELINE_USER) NOPASSWD: ALL      # /etc/sudoers.d/howarddb, mode 440
```

- `ADMIN_USER` can run anything **as `PIPELINE_USER`** without a password, so `git pull`,
  `dbt` and test runs work over SSH non-interactively (including from Claude). Anything as
  root still asks for the password.
- Trade-off accepted: whoever is in `ADMIN_USER`'s session can change the pipeline's code
  and data without a password. They can't get root from it: `PIPELINE_USER` has no sudo.
- `setup.sh` checks the file with `visudo -c` before installing it: a broken sudoers file
  can lock out sudo entirely.
- Not on the Pi.

## 11. Dagster (2026-12-19, decision 0010)

Runs every fetcher on its schedule. From the checkout, as `ADMIN_USER`:

```
sudo sh /var/lib/PIPELINE_USER/howarddb/ops/dagster/deploy.sh   # pull, then install.sh
sudo tailscale serve --bg --https=8443 3000   # once: the UI on the tailnet (8443: see step 12)
```

- **Deploying a change: always `deploy.sh`, never a bare `git pull`.** A pull alone leaves
  Dagster's dbt manifest behind the dbt project, and the next dbt build fails on any new
  model with `KeyError: 'model.howarddb.<model>'` (happened 2026-12-20).

- `install.sh` makes Dagster's own venv (`/var/lib/PIPELINE_USER/dagster-venv`), puts
  `dagster.yaml` in `/srv/data/dagster`, runs `dbt parse` into `dbt/target/dagster/`, checks
  the code loads, then installs and restarts `howarddb-dagster-webserver` and
  `howarddb-dagster-daemon`. Rerun it after every pull that changes `dbt/`, `orchestrate/`
  or `requirements-dagster.txt`.
- The UI listens on `127.0.0.1:3000` only. `tailscale serve --bg --https=8443 3000` publishes
  it to the tailnet as `https://PI_HOST.<tailnet>.ts.net:8443` and stays on across reboots
  (it was on port 443 until step 12 gave 443 to the public website); the
  first time, it may print a link to turn on HTTPS certificates for the tailnet. Undo
  with `sudo tailscale serve reset`. Without it: `ssh -L 3000:localhost:3000 PI_HOST`,
  then http://localhost:3000, or let VS Code Remote-SSH forward port 3000.
- Logs: `journalctl -u howarddb-dagster-webserver -u howarddb-dagster-daemon -f`.
- The full `dbt build` runs daily at 10:30 UTC (`dbt_nightly`, in `orchestrate/definitions.py`),
  before the website build at 11:00. A failed dbt test fails the run. Don't leave a program
  holding the DuckDB file open overnight: the build can't write while it is locked.
- Fresh data on demand: in the UI, Jobs > `update_now_nfl` > launch. It fetches Sleeper, nflverse
  and the forecast, then runs the full `dbt build`, about 2 minutes. If a fetch fails, the
  build is skipped: launch `dbt_nightly_job` to rebuild from what did arrive. Each
  topic or dashboard gets its own `update_now_<topic>`: a line in `UPDATE_NOW`, in
  `orchestrate/definitions.py`.
- The fetchers moved from systemd timers to Dagster one source at a time (issue #35).
  `orchestrate/fetch_jobs.py` lists them, each with its schedule (on by default)
  and the timer it replaced. The last timer was removed on 2026-12-20.

### Alerts (2026-12-20, issue #27)

A failed run, or data older than its schedule allows, sends a push notification through
[ntfy](https://ntfy.sh) (`orchestrate/health.py`). To set it up:

1. Make a topic name: `openssl rand -hex 16`. Anyone who knows it can read the alerts, so it
   never goes in git.
2. In the ntfy app on your phone, subscribe to that topic.
3. On the server, put `https://ntfy.sh/<topic>` in `config/alerts.yml`:

   ```
   cd /var/lib/PIPELINE_USER/howarddb
   sudo -u PIPELINE_USER cp config/alerts.example.yml config/alerts.yml
   sudo -u PIPELINE_USER nano config/alerts.yml
   ```
4. Send a test: `sudo -u PIPELINE_USER /var/lib/PIPELINE_USER/dagster-venv/bin/python -m orchestrate.alerts`

Alerts say which job and step failed; the Dagster UI has the rest. They can't report that
the Dagster daemon or the server is down.

### Backup (2026-12-20, decision 0012)

Dagster copies `raw/`, the local config files and the key registry files
(`db/registry_*.parquet`, decision 0013) to `/srv/bulk/howarddb-backup` nightly at
03:00 UTC (`orchestrate/backup.py`). It never deletes from the backup. Once per server, as
`ADMIN_USER` (who owns `/srv/bulk`), make the folder:

```
mkdir /srv/bulk/howarddb-backup
chgrp PIPELINE_USER /srv/bulk/howarddb-backup
chmod 2770 /srv/bulk/howarddb-backup
```

To restore everything, stop `howarddb-dagster-daemon`, then as `PIPELINE_USER`:

```
rsync -a /srv/bulk/howarddb-backup/raw/ /srv/data/raw/
cp /srv/bulk/howarddb-backup/config/*.yml /var/lib/PIPELINE_USER/howarddb/config/
cp /srv/bulk/howarddb-backup/registry/*.parquet /srv/data/db/
```

Restore the registry files before the first `dbt build`: a registry with no table reloads
from its file, so everyone keeps their `person_key`. Without them, keys start over.

Start the daemon again and launch `dbt_nightly_job`, which remakes the database. For one
file, copy just that path. A restore brings back any files deleted from `raw/` on purpose.

## 12. Public website (2026-12-19, decision 0011)

The site is plain files built each night from `site/` and served to the internet by
Tailscale Funnel. Only `/srv/data/site/www` is public; Dagster, SSH and the database stay
on the tailnet. From the checkout, as `ADMIN_USER`:

```
sudo sh /var/lib/PIPELINE_USER/howarddb/ops/dagster/deploy.sh   # pull + Dagster (step 11)
sudo sh /var/lib/PIPELINE_USER/howarddb/ops/site/install.sh
sudo systemctl start howarddb-site          # first build, about a minute
journalctl -u howarddb-site -n 30           # ends with "published N pages"
```

Then once, to move Dagster off port 443 and publish the site there:

```
sudo tailscale serve --https=443 off               # Dagster's old address
sudo tailscale serve --bg --https=8443 3000        # Dagster again, tailnet only
sudo tailscale funnel --bg /srv/data/site/www      # the site, public, on 443
sudo tailscale funnel status                       # 443 "(Funnel on)", 8443 "(tailnet only)"
```

- The first `tailscale funnel` may print a link to turn Funnel on for the tailnet (an
  admin-console setting that lets this machine use it). Open it, approve, rerun the command.
- The public address is `https://PI_HOST.<tailnet>.ts.net`. Check it from a phone with
  Wi-Fi and Tailscale off: that is what a visitor sees. Dagster is now
  `https://PI_HOST.<tailnet>.ts.net:8443`, on the tailnet only.
- Take the site offline: `sudo tailscale funnel --https=443 off`. The nightly build keeps
  running harmlessly.
- A change to a page in `site/` needs only a pull: the next build picks it up (or
  `sudo systemctl start howarddb-site` to see it now). Rerun `install.sh` after a pull
  that changes `requirements-site.txt` or `ops/site/`.
- Builds land in `/srv/data/site/www` (files 640, owned by `PIPELINE_USER`); tailscaled
  runs as root, so it can read them.

## Result (2026-12-13)

| Path | Owner | Mode |
|---|---|---|
| `/srv/data` | PIPELINE_USER:PIPELINE_USER | 2750 |
| `/var/lib/PIPELINE_USER` | PIPELINE_USER:PIPELINE_USER | 750 |
| `/var/lib/PIPELINE_USER/.ssh` | PIPELINE_USER | 700 (key, config 600) |
| `/var/lib/PIPELINE_USER/howarddb` | PIPELINE_USER | files 640, dirs 750 |
| `/var/lib/PIPELINE_USER/venv` | PIPELINE_USER | dbt-core 1.12.8, dbt-duckdb 1.11.1, duckdb 2.0.1 |

## Still to add when they exist

- `.env` (600) for secrets
- systemd units and timers (`UMask=0027`): done 2026-12-17; replaced by Dagster (step 11)
- Samba read-only share for gold exports (0005)

## The UM790 (2026-12-19)

The UM790 Pro replaced the Pi on 2026-12-19 (cutover below). Installed first:

- Debian 13 amd64 netinst from a USB stick (a 5 TB USB hard drive was too slow to boot the
  installer). Root password left blank, so root is locked and `ADMIN_USER` has sudo.
- Guided partitioning, whole NVMe, LVM, one partition: LVM lets a second NVMe join later or
  become its own volume for `/srv/data`.
- Software: SSH server and standard system utilities only (headless).
- BIOS: power on after AC loss, so a power cut doesn't leave it off.
- Tailscale, with key expiry off for this machine.
- The 5 TB USB drive: ext4, label `bulk`, mounted at `/srv/bulk`. In `/etc/fstab` by label,
  never `/dev/sdX` (USB names change between boots), with `nofail` so a missing drive
  doesn't stop boot:

  ```
  LABEL=bulk /srv/bulk ext4 defaults,nofail 0 2
  ```

`setup.sh` run on it (later the same day): key-only SSH, UTC, steps 1-6 with its own deploy
key (not the Pi's). It got dbt-duckdb 1.12.0 (the Pi has 1.11.1; it isn't pinned). Still to
do there: updates and the sudo rule (both added to `setup.sh` afterwards, steps 9 and 10). Then the move (issue #12), by the steps in "Moving to a new server" below:

- First copy: 1.8 GB, 1,569 files, relayed through the desktop, checksums identical;
  `config/leagues.yml` copied (no `.env` existed).
- Cutover, 21:25-21:30 UTC: the Pi's 3 timers disabled; final pass had nothing new; limits
  raised (PR #34); `dbt build` 187/187; `install.sh` installed all 8 timers (the Sleeper and
  nflverse ones were never on the Pi, #16); `howarddb-sleeper` smoke test: 56 saved,
  21 unchanged, 0 failed.
- Pi cleanup, 2026-12-19 (brought forward from about 2026-12-26 by Jake, #12): the HowardDB
  timer units, `/srv/data/raw` and `/srv/data/db`, the clone, the venv and the deploy key
  files removed from the Pi; the Pi's deploy key deleted on GitHub. Left on the Pi: an empty
  `/srv/data`, `PIPELINE_USER` and its sudo rule, and the nba-live-feeds Bluesky feed
  (`nba-feed-listener`, `nba-feed-server`), whose data moves when HowardDB ingests it
  (decision 0009). The desktop reaches the Pi by an alias named for the feed, not `pi`; the
  laptop's `pi` alias, if any, still points at the Pi.

## When moving to the mini PC: raise the Pi limits (decided 2026-12-14, raised 2026-12-19)

Limits set for the Pi's 4 GB, raised for the UM790 Pro (32 GB, about 25 usable; 16 cores):

| Setting | Where | Pi value | UM790 value | Why the Pi's was low |
|---|---|---|---|---|
| DuckDB `memory_limit` | `dbt/profiles.yml` | `1500MB` | `12GB` | Leaves room for the OS and fetchers on 4 GB |
| dbt / DuckDB `threads` | `dbt/profiles.yml` | `2` | `8` | Fewer parallel queries, less memory at once |

Add a row here whenever another Pi-sized limit goes in.

## Moving to a new server (written 2026-12-19, for the Pi → UM790 move)

1. **New box, any time** (nothing changes on the old one). Copy `setup.sh` over and run it
   as `ADMIN_USER`: `scp setup.sh NEW_HOST:` then on the new box
   `sudo sh setup.sh PIPELINE_USER` (the same pipeline user name as the old server). It stops
   once to have you register the new deploy key (repo Settings → Deploy keys, read-only);
   rerun it after. Then log out and back in.
2. **First copy, any time:** rsync `/srv/data` from the old server to the new one, keeping
   modes, owner = pipeline user. The new box can't log into the old one, so relay through
   the desktop (done 2026-12-19 for the UM790: 1.8 GB, about 3 minutes each way):

   ```
   rsync -a --delete OLD_HOST:/srv/data/ RELAY/data/
   rsync -rlt --chmod=D2750,F640 --rsync-path="sudo -n -u PIPELINE_USER rsync" \
     RELAY/data/ NEW_HOST:/srv/data/
   ```

   The second command writes as the pipeline user through the sudo rule (step 10), so the
   files get the right owner without root. Check with the same second command plus `-cn
   --itemize-changes`: no output means identical. Also copy the gitignored `config/leagues.yml` (and any
   `.env`) into the new checkout (`640`, owned by the pipeline user). They aren't in git, so
   `setup.sh` can't bring them.
3. **Cutover** (one sitting, so only one server fetches at a time):
   - Old server: `sudo systemctl disable --now howarddb-dagster-daemon howarddb-dagster-webserver`
     (the daemon starts every fetch), and the same for any `howarddb-*.timer` still listed by
     `systemctl list-timers`.
   - A second rsync pass, which only copies what changed since the first.
   - Merge the PR raising the Pi limits (table below), `git pull` on the new box.
   - New box: `sudo sh /var/lib/PIPELINE_USER/howarddb/ops/dagster/install.sh` (step 11), then
     Materialize `raw_sleeper` in the UI as a smoke test, and a `dbt build`. Dagster's run
     history came over with `/srv/data/dagster`.
   - Repoint `ssh pi` (desktop, laptop) and the desktop's `/srv/data` pull at the new host.
4. **Keep the old server untouched for a week**, then delete its HowardDB copy and remove
   its deploy key.
