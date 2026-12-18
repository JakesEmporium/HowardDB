# Guides and visualizations

Plain-language explainers and diagrams for how HowardDB is set up. Each one is a
single self-contained file: open it in any browser, no internet or Claude needed.

| Guide | What it explains |
|---|---|
| [ssh-setup.html](ssh-setup.html) | How the laptop, desktop, Pi and GitHub trust each other. The default view (v2) adds Tailscale: a private network that reaches the Pi from anywhere, with SSH keys still deciding who logs in. The v1 view (`#v1`) is kept for history: key pairs as a key and a lock, how the laptop's key got onto the Pi, `known_hosts`, `~/.ssh/config`, ssh-agent, all on the home network only. Step-by-step commands are in `notes/pi-setup.md`. |
| [howarddb-map.html](howarddb-map.html) | The build plan and a map of the whole platform, in five views: the build phases (ten domain-agnostic phases, each domain's status, and the governance track; replaces the old Dead Pi to Data Stack plan), the repo's folders, the server's data folders (with a clickable breakdown of one raw file path), which machine does what, and the data flow from fetchers through bronze, silver and gold to Power BI and R. Built parts are solid, planned parts dashed. Update it when a planned part gets built. |

To view one from GitHub, download it (Raw, then save) and open the file; GitHub
shows HTML as source, not as a page.

Add new guides here with a row in the table.
