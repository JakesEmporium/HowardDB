# Guides and visualizations

Plain-language explainers and diagrams for how HowardDB is set up. Each one is a
single self-contained file: open it in any browser, no internet or Claude needed.

| Guide | What it explains |
|---|---|
| [ssh-setup.html](ssh-setup.html) | How the laptop, desktop, Pi and GitHub trust each other. The default view (v2) adds Tailscale: a private network that reaches the Pi from anywhere, with SSH keys still deciding who logs in. The v1 view (`#v1`) is kept for history: key pairs as a key and a lock, how the laptop's key got onto the Pi, `known_hosts`, `~/.ssh/config`, ssh-agent, all on the home network only. Step-by-step commands are in `notes/pi-setup.md`. |
| [howarddb-map.html](howarddb-map.html) | A one-page picture of HowardDB and its Bluesky feeds: the vision, what works now, what's next and what's later, then three ways to drill into any part (a clickable system map, a story, and the ten build phases by domain), plus a History tab of milestones. Running parts are solid, parts being built amber, planned parts dashed. Kept in sync weekly. |

To view one from GitHub, download it (Raw, then save) and open the file; GitHub
shows HTML as source, not as a page.

Add new guides here with a row in the table.
