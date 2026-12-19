# Notes for Claude

## Top rule: no personal data, ever

This repo may be shared or made public. Never add personal data to it, in files,
commit messages, PR titles or PR descriptions, for the life of the project. That
means no league IDs or league names, no friends' names or usernames, no surname or
old usernames, no email addresses, hostnames, IP addresses, local account names or
personal paths. The owner's first name, "Jake", is fine.

- Use the README placeholders (`PI_HOST`, `PI_IP`, `ADMIN_USER`, `PIPELINE_USER`)
  and obviously fake IDs (`000000000000000001`).
- Real values live only in gitignored local files, each with a committed
  `*.example.*` file next to it (see CONTRIBUTING.md). Never commit the real file,
  and never copy real values into an example, test fixture, doc or guide.
- Commit with the GitHub noreply address; never a personal email.
- Run `tools/pii_scan.sh --all` before pushing. Don't bypass the pre-commit hook or
  weaken a rule in `.gitleaks.toml` to get a change through; if a rule fires on
  something real, remove the value instead.
- If you notice personal data already in the repo, stop and tell the owner.

## Working in this repo

Start each session by reading the open issues
(`gh api repos/JakesEmporium/HowardDB/issues`): what's waiting on Jake and what's next.
When something is left for later, open an issue for it with one label (`story`,
`improvement`, `documentation`, `bug`, `chore`); close it when done, from the PR
(`Closes #N`). Issues are public: the no-personal-data rule applies to them too.

See README.md for the layout, CONTRIBUTING.md for the guardrails, and `decisions/`
for why things are the way they are. Keep `guides/howarddb-map.html` updated when
the structure changes.
