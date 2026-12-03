# Optional local MCP

Use Watch Snapshot with an MCP client that launches a **stdio** server. The adapter has two read-only tools: recent normalized workouts and equal-window summaries with coverage and data freshness. It reads one file chosen at setup; clients cannot choose another path, start sync, see the key, or ask it to call Garmin. It does not serve HTTP.

Install the optional dependency and verify the command from your checkout:

```sh
. .venv/bin/activate
python -m pip install -r requirements-mcp.txt
python -m watchsnapshot.agent --help
```

Configure your client with the repository as the working directory and absolute paths. Here is the stdio configuration in TOML for clients such as Codex that use this format. Replace the sample paths:

```toml
[mcp_servers.watch_snapshot]
command = "/home/me/watch-snapshot/.venv/bin/python"
args = ["-m", "watchsnapshot.agent", "--snapshot", "/home/me/watch-snapshots/latest.json"]
cwd = "/home/me/watch-snapshot"
```

Try “Compare my last 14 Garmin days with the previous 14” or “Show my last five workouts.” The summaries contain dates and health data. Only connect clients you trust with that information: a client may send tool results to its model provider even though the adapter itself does not use a network endpoint. Use `serve --sync-minutes` separately to keep the file current; the adapter has no write tools.
