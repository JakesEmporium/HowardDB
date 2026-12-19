#!/usr/bin/env sh
# Turn a fresh Debian 13 box into the HowardDB server. Written from notes/pi-setup.md,
# which explains each step and its gotchas. Run as the admin user (a sudo user), over SSH:
#
#     sudo sh setup.sh PIPELINE_USER
#
# PIPELINE_USER is the system user the pipeline runs as (README, "Placeholders"). Use the
# same name on every server, so rsync'd files keep their owner.
#
# Safe to rerun: each step checks what's already done. It stops once, after making the
# deploy key, until that key is registered on GitHub; rerun it after.
#
# Also: automatic security updates, and a sudo rule so the admin user can act as the
# pipeline user without a password (root still needs it).
#
# It does NOT copy /srv/data or install the timers. Those happen at cutover, so two servers
# never fetch at once (notes/pi-setup.md, "Moving to a new server").
set -eu

REPO_URL=git@github.com:JakesEmporium/HowardDB.git
# GitHub's published ED25519 host key fingerprint
GITHUB_FP=SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU

[ "$(id -u)" -eq 0 ] || { echo "run as root: sudo sh $0 PIPELINE_USER" >&2; exit 1; }
[ $# -eq 1 ] || { echo "usage: sudo sh $0 PIPELINE_USER" >&2; exit 1; }
pu=$1
admin=${SUDO_USER:?run through sudo from the admin user, not as root directly}
home=/var/lib/$pu
data=/srv/data
umask 027

step() { printf '\n== %s\n' "$*"; }
as_pu() { sudo -u "$pu" sh -c "cd $home && umask 027 && $1"; }

step "packages"
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -y -q git rsync python3-venv unattended-upgrades

step "automatic security updates"
# Debian's own defaults: security updates only, no automatic reboot.
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
  > /etc/apt/apt.conf.d/20auto-upgrades
systemctl enable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null
apt-config dump APT::Periodic::Unattended-Upgrade

step "timezone UTC"
timedatectl set-timezone UTC
timedatectl show -p Timezone -p NTPSynchronized

step "SSH: keys only"
ak=$(getent passwd "$admin" | cut -d: -f6)/.ssh/authorized_keys
if [ -s "$ak" ]; then
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' \
    > /etc/ssh/sshd_config.d/10-howarddb.conf
  chmod 644 /etc/ssh/sshd_config.d/10-howarddb.conf
  sshd -t
  systemctl reload ssh
  sshd -T | grep -E '^(passwordauthentication|permitrootlogin) '
else
  echo "skipped: $ak is empty, so turning passwords off would lock $admin out" >&2
fi

step "1. pipeline user $pu"
id "$pu" >/dev/null 2>&1 ||
  adduser --system --group --home "$home" --shell /usr/sbin/nologin "$pu"
chmod 750 "$home"

step "2. data folder $data"
mkdir -p "$data"
chown "$pu:$pu" "$data"
chmod 2750 "$data"
usermod -aG "$pu" "$admin"

step "sudo rule: $admin runs commands as $pu without a password"
# Only as $pu: root still needs $admin's password (notes/pi-setup.md, "Sudo rule").
tmp=$(mktemp)
printf '%s ALL=(%s) NOPASSWD: ALL\n' "$admin" "$pu" > "$tmp"
visudo -cqf "$tmp" || { echo "sudoers rule failed visudo: stopping" >&2; rm -f "$tmp"; exit 1; }
install -m 440 -o root -g root "$tmp" /etc/sudoers.d/howarddb
rm -f "$tmp"

step "4. deploy key"
if [ ! -f "$home/.ssh/github_deploy" ]; then
  as_pu "mkdir -p -m 700 .ssh && ssh-keygen -q -t ed25519 -f .ssh/github_deploy -N '' -C '$(hostname) $pu deploy'"
fi
printf 'Host github.com\n    IdentityFile ~/.ssh/github_deploy\n    IdentitiesOnly yes\n' |
  sudo -u "$pu" tee "$home/.ssh/config" >/dev/null
chmod 600 "$home/.ssh/config"
if ! grep -q '^github.com ssh-ed25519 ' "$home/.ssh/known_hosts" 2>/dev/null; then
  tmp=$(mktemp)
  ssh-keyscan -t ed25519 github.com 2>/dev/null > "$tmp"
  ssh-keygen -lf "$tmp" | grep -q "$GITHUB_FP" ||
    { echo "github.com host key does not match $GITHUB_FP: stopping" >&2; rm -f "$tmp"; exit 1; }
  cat "$tmp" | sudo -u "$pu" tee -a "$home/.ssh/known_hosts" >/dev/null
  rm -f "$tmp"
fi
if ! as_pu "ssh -T git@github.com 2>&1" | grep -q 'successfully authenticated'; then
  echo
  echo "Register this key in the repo's Settings > Deploy keys, write access UNCHECKED:"
  echo
  cat "$home/.ssh/github_deploy.pub"
  echo
  echo "then rerun: sudo sh $0 $pu"
  exit 2
fi
echo "deploy key works"

step "5. clone"
if [ -d "$home/howarddb/.git" ]; then
  as_pu "git -C howarddb pull --ff-only"
else
  as_pu "git clone $REPO_URL howarddb"
fi

step "6. venv"
[ -x "$home/venv/bin/python" ] || as_pu "python3 -m venv venv"
as_pu "venv/bin/pip install -q -r howarddb/requirements.txt && venv/bin/pip check && venv/bin/dbt --version"

step "done"
echo "Log out and back in so $admin picks up the $pu group."
echo "Next, at cutover: copy $data from the old server, then sudo sh $home/howarddb/ops/systemd/install.sh"
