# Contributing to HowardDB

## No personal data in the repo

This repo may be shared or made public, and git never forgets: a value that was
committed once stays in history even after it is deleted. So, **for the life of the
project, nothing personal is ever committed.** That covers:

- Fantasy league IDs, league names, and anything that identifies league members
  (friends' names, Sleeper usernames). A Sleeper league ID alone is enough to read
  every member's username and roster through the public API.
- Real names other than the owner's first name, surnames, email addresses and old
  usernames.
- Machine details: hostnames, IP addresses, local account names, personal paths
  (`/home/<name>`, `C:\Users\<name>`).
- Secrets of any kind: API keys, tokens, passwords, private keys, `.env` files.

Use the placeholders in the README (`PI_HOST`, `PI_IP`, `ADMIN_USER`,
`PIPELINE_USER`) in docs and examples, and obviously fake IDs such as
`000000000000000001`.

### Real values live in gitignored local files

Every setting that needs a real value follows the same pattern:

| Committed (example, placeholders only) | Local only (gitignored, real values) |
|---|---|
| `config/leagues.example.yml` | `config/leagues.yml` |
| `.gitleaks.local.example.toml` | `.gitleaks.local.toml` |

To add a new one, put the real file's path in `.gitignore` first, then commit an
`*.example.*` copy next to it with placeholder values and a comment saying how to
make the real one. Code reads the real file; the example only documents the format.

### Commit identity

Commit with your GitHub noreply address, never a personal email:

```
git config user.name "Jake"
git config user.email "<id>+<username>@users.noreply.github.com"
```

The exact address is under GitHub > Settings > Emails, with "Keep my email address
private" and "Block command line pushes that expose my email" turned on.

## Every column gets a description

- **Bronze brings the source's own descriptions.** Every new bronze source also fetches
  whatever descriptions the source publishes, as bronze, store-on-change: nflverse's
  dictionaries, Wikidata's property definitions, the tables on Open-Meteo's docs page.
  Where a source publishes only prose (Sleeper), they go in a hand-written seed taken from
  its docs. Bronze column descriptions point at them where they exist.
- **Past bronze, Jake defines.** A column used in a silver or gold model needs a
  description before it is used. Where the source has none, Jake writes it. Known gaps are
  listed in `notes/inbox.md` ("Data dictionary gaps").

## Issues and the project board

The to-do list lives in GitHub Issues, one label each: `story`, `improvement`,
`documentation`, `bug`, `chore`. The issue forms under `.github/ISSUE_TEMPLATE/` set the
label. Close an issue from the PR that finishes it (`Closes #N` in the description).

**Issues, comments and the project board are public, and their edit history is kept.**
Everything under "No personal data in the repo" applies to them, and the gitleaks checks
don't scan them, so check by eye before posting. Logs and error output pasted into an
issue use the README placeholders. Anything personal stays out of GitHub entirely.

## Set up the guardrails

Two checks run [gitleaks](https://github.com/gitleaks/gitleaks) with the same rules:

- **Before each commit**, a pre-commit hook scans what you staged.
- **On every push and pull request**, the `pii-scan` GitHub Actions check scans the
  whole history.

The rules come in two parts:

- `.gitleaks.toml` (committed) has gitleaks' built-in secret rules plus **generic**
  personal-data rules: long numeric IDs, private IP addresses, home-folder paths,
  email addresses. They name no one, so they are safe to publish.
- `.gitleaks.local.toml` (gitignored) adds rules that would leak a value just by
  being written down: your surname, old usernames, hostnames, account names,
  friends' names. CI rebuilds it from the repository secret `GITLEAKS_LOCAL_CONFIG`.

Once per machine:

1. Install gitleaks 8.30.1 or later from the
   [releases page](https://github.com/gitleaks/gitleaks/releases): pick the archive
   for your platform (`linux_arm64` on the Pi, `linux_x64`, `darwin_*`, `windows_x64`),
   check it against `gitleaks_<version>_checksums.txt`, and put the `gitleaks` binary
   on your PATH. Check with `gitleaks version`.
2. Install pre-commit: `pipx install pre-commit` (or `python3 -m pip install --user pre-commit`).

Once per clone:

```
pre-commit install
cp .gitleaks.local.example.toml .gitleaks.local.toml   # then put your real values in it
tools/pii_scan.sh --all                                 # should end with "no leaks found"
```

When you change `.gitleaks.local.toml`, paste its whole contents into the
`GITLEAKS_LOCAL_CONFIG` secret (Settings > Secrets and variables > Actions) so CI
uses the same rules.

### When the scan stops you

- **A real leak:** take the value out, use a placeholder or move it into a local
  file, and stage again.
- **A false positive:** add `# gitleaks:allow` (or the comment syntax of that file)
  to the end of the line, or add a narrow allowlist entry to the rule in
  `.gitleaks.toml`. Never allowlist a real value in a committed file.
- **Already committed but not pushed:** amend or rewrite the local commits before
  pushing. **Already pushed:** treat the value as public; tell the owner before doing
  anything else.

Never skip the hook with `git commit --no-verify` to get past a finding.
