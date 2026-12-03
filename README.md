# Watch Snapshot

**Explore training and recovery from Garmin Connect without handing your API key or health data to a hosted dashboard.**

[![Verify and publish demo](https://github.com/tpodolskiy/watch-snapshot/actions/workflows/verify-and-publish.yml/badge.svg)](https://github.com/tpodolskiy/watch-snapshot/actions/workflows/verify-and-publish.yml)

**[Open the live demo →](https://tpodolskiy.github.io/watch-snapshot/)** · [Download the viewer](https://github.com/tpodolskiy/watch-snapshot/releases) · [Architecture](docs/architecture.md) · [Contribute](CONTRIBUTING.md)

| I want to… | Start here |
| --- | --- |
| Try the dashboard without a Garmin account | Open the [public synthetic demo](https://tpodolskiy.github.io/watch-snapshot/). Filter workouts, compare equal periods, explore the daily heatmap, and export CSV. |
| Explore my own records | [Pull a private snapshot](#pull-your-garmin-data) with the read-only CLI, then import it into the [local viewer](#run-the-local-viewer). |
| Keep my dashboard up to date | Run the [private auto-sync dashboard](#run-it-on-your-own-host) on a laptop, home server, or private VPS. |
| Ask an AI client about my records | Opt into the [read-only local MCP adapter](docs/mcp.md). |

![Architecture showing two independent data paths. The public Pages viewer loads a synthetic example; a private runner reads the Garmin Connect Personal API and generates a private JSON file for the browser or local MCP.](docs/architecture.svg)

The public site publishes only static code and invented data. There is no account system, hosted key form, or shared personal sync service. Watch Snapshot is independent of Garmin and is not a medical device.

## Run the local viewer

From the repository root, run the command below, then open [http://127.0.0.1:8000](http://127.0.0.1:8000). Nothing needs to be built.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory web
```

This serves only the static `web` folder over loopback. Keep real exports outside that folder. The [viewer archive](https://github.com/tpodolskiy/watch-snapshot/releases), when available, contains those same files. Unzip it and serve the resulting directory over loopback. Opening `index.html` directly may also work, depending on your browser.

## Pull your Garmin data

1. Install **Python 3.12+**, then run these commands in your copy of this repository:

   ```sh
   python3 -m venv .venv
   . .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. In Garmin Connect Web, create a key using [Garmin's Personal API instructions](https://developer.garmin.com/gc-developer-program/personal/personal-faq). Save it somewhere private **outside this repo** (the example below uses a key file in your home directory). Garmin shows the key once. This is not your Garmin password or a GitHub token.
3. Point the CLI at your key file. On macOS or Linux:

   ```sh
   # If needed, create the private folder before saving the key there.
   mkdir -p -m 700 "$HOME/.config/watch-snapshot"
   chmod 600 "$HOME/.config/watch-snapshot/garmin-key"
   export GARMIN_API_KEY_FILE="$HOME/.config/watch-snapshot/garmin-key"
   mkdir -p -m 700 "$HOME/watch-snapshots"
   python -m watchsnapshot pull --days 14 --out "$HOME/watch-snapshots/latest.json"
   ```

   The example assumes you've saved the key at that path. You can instead inject `GARMIN_PERSONAL_API_KEY` from your own secret manager or a trusted process environment. Don't put a key on the command line, in a checked-in file, or into the dashboard.

4. Open the local viewer above, select the JSON snapshot, and explore. The file is read in your browser; the viewer does not accept API keys or upload your file. Treat both JSON and exported CSV as private fitness records.

Use `--start YYYY-MM-DD --end YYYY-MM-DD` instead of `--days` for an exact inclusive range of 1–366 days. Large backfills may run into Garmin's request limits. Add `--timezone Region/City` to calculate a rolling window in your own time zone (default UTC). Run `python -m watchsnapshot pull --help` for supported flags. If some endpoints fail, the default is to preserve the previous snapshot; choose `--accept-partial` only if you're comfortable replacing it with an explicitly marked partial result. Authentication and rate-limit failures still stop the pull without replacing your file.

Your watch must first sync to Garmin Connect. The CLI reads supported summaries rather than raw sensor streams or GPS routes. Coverage varies by device and sync history. Missing readings are not zero, and a snapshot is not a live feed or a diagnosis.

## Inspect a snapshot

Validate a local snapshot without a Garmin account or network request. The command reports the requested date range, row counts, metric coverage, and warning count, not health measurements.

```sh
python -m watchsnapshot inspect "$HOME/watch-snapshots/latest.json"
python -m watchsnapshot inspect "$HOME/watch-snapshots/latest.json" --json
```

The [v1 JSON Schema](schema/snapshot-v1.schema.json) is a portable description of the file; the CLI additionally checks dates and other relationships between fields.

## Run it on your own host

After installing the CLI and setting up the key file above, replace manual export and import with one command:

```sh
python -m watchsnapshot serve --out "$HOME/watch-snapshots/latest.json" --sync-minutes 60
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The background worker fetches 28 days the first time, then refreshes recent dates and catches up after downtime. The browser shows when the snapshot was generated, loads updates automatically, and keeps the last good data if an update fails. The Garmin watch still has to sync to Garmin Connect. For a no-key preview of a file you already pulled, omit `--sync-minutes`.

The viewer listens only on loopback and has no login. Run it on a trusted single-user machine, never expose its port directly, and use the [private hosting guide](docs/private-host.md) for an always-on Linux host. The public demo remains static; it never uses the private endpoint.

**Do not set a real Garmin key in this public repository or deploy your snapshots to GitHub Pages.** GitHub Pages hosts only the static viewer and synthetic fixture. A shared, hosted connection for other people's Garmin accounts is a separate project that should go through Garmin's developer program.

## Verify locally

```sh
python -m pip install -r requirements.txt -r requirements-mcp.txt
python -m unittest discover -s tests -v
```

Browser-test setup lives in [CONTRIBUTING.md](CONTRIBUTING.md). Tests use fake API clients and synthetic fixtures; CI needs no real Garmin credential.

[MIT License](LICENSE) · [Security](SECURITY.md) · [Maintainer handbook](docs/maintainer.md) · [Project and launch notes](docs/launch.md)
