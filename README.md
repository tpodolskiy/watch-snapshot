# Watch Snapshot

**Sync your Garmin training and recovery summaries on a machine you control. Explore them in a browser without uploading a file.**

[Try the public demo](https://tpodolskiy.github.io/watch-snapshot/) · [Architecture](docs/architecture.md) · [Security](SECURITY.md) · [Contribute](CONTRIBUTING.md)

The public demo uses **synthetic data** and needs no account. For your own data, use the local CLI and your own Garmin Connect Personal API key. This is an independent open-source project, not a Garmin service or medical device.

## Try it in a minute

Open the demo to explore date and activity filters, workout and recovery charts, and CSV export. For a local viewer, clone or download this repository. Nothing needs to be built. From the repository root, run this and open [http://127.0.0.1:8000](http://127.0.0.1:8000):

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory web
```

It serves only the static `web` folder on your own machine and works without internet access. Keep real exports outside that folder. Opening `web/index.html` directly may also work, depending on your browser.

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

## Run it on your own host

Use the same CLI from a private machine, runner, or scheduled job you control. Use a private output directory, keep logs free of keys and records, and load the resulting JSON into your offline viewer. For example, schedule a daily or weekly run using a dedicated service account instead of running a browser or using a shared upload endpoint. See [private host and Docker setup](docs/private-host.md) and the [multi-user upgrade path](docs/architecture.md).

**Do not set a real Garmin key in this public repository or deploy your snapshots to GitHub Pages.** GitHub Pages hosts only the static viewer and synthetic fixture. A shared, hosted connection for other people's Garmin accounts is a separate project that should go through Garmin's developer program.

## Verify locally

```sh
python -m unittest discover -s tests -v
```

Browser-test setup lives in [CONTRIBUTING.md](CONTRIBUTING.md). Tests use fake API clients and synthetic fixtures; CI needs no real Garmin credential.

[MIT License](LICENSE) · [Project and launch notes](docs/launch.md)
