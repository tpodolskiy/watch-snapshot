# Schedule sync on an always-on host you control

Watch Snapshot does not need a public endpoint. Run it on a dedicated, trusted machine, VPS, or NAS. Keep the checkout, owner-only key, and private output in separate directories. Never use secrets in a public fork or place snapshots in `web/`.

Install Python 3.12+ and follow the [README](../README.md#pull-your-garmin-data) to prepare the venv, key file, and private directory. Test the command over SSH first:

```sh
cd "$HOME/watch-snapshot"
export GARMIN_API_KEY_FILE="$HOME/.config/watch-snapshot/garmin-key"
.venv/bin/python -m watchsnapshot serve --sync-minutes 60 --days 28 \
  --out "$HOME/watch-snapshots/latest.json"
```

For an always-on Linux host with systemd, install the example below in `~/.config/systemd/user/watch-snapshot.service` and run `systemctl --user daemon-reload` and `systemctl --user enable --now watch-snapshot`. Enable lingering for that dedicated account if you need it to run while signed out (`loginctl enable-linger USER`, subject to host policy).

```ini
[Unit]
Description=Watch Snapshot private sync and dashboard

[Service]
WorkingDirectory=%h/watch-snapshot
Environment=GARMIN_API_KEY_FILE=%h/.config/watch-snapshot/garmin-key
ExecStart=%h/watch-snapshot/.venv/bin/python -m watchsnapshot serve --out %h/watch-snapshots/latest.json --sync-minutes 60
Restart=on-failure
RestartSec=30
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=default.target
```

Run an authenticated tunnel from the computer where you browse, then open [http://127.0.0.1:8765](http://127.0.0.1:8765) there:

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 watchsync@YOUR_PRIVATE_HOST
```

Use the same port at both ends so the browser Host matches. Do not expose the port directly, put it behind a public proxy, or expect privacy from other users on the same machine. Use a private SSH transfer and the offline viewer instead if you cannot tunnel. The host must be running for sync; no client browser or laptop needs to stay open.

A refresh revisits the last three days by default. Use `--overlap` for more days if Garmin edits arrive later, and `--timezone Region/City` to align the window to your training dates. To pick up edits older than your overlap, stop the service and backfill into a **new** private file before switching paths. Only one process should write a given snapshot. If an update fails or returns no usable data, the old file is kept; inspect its generation time and check service logs. For portability or one-off scheduled exports, the original `pull` command still works.

## Optional Docker runner

From your checkout, after creating the private directories above:

```sh
docker build -t watch-snapshot:local .
docker run --rm --read-only --tmpfs /tmp \
  --user "$(id -u):$(id -g)" \
  --mount "type=bind,source=$HOME/.config/watch-snapshot/garmin-key,target=/run/garmin-key,readonly" \
  --mount "type=bind,source=$HOME/watch-snapshots,target=/output" \
  -e GARMIN_API_KEY_FILE=/run/garmin-key \
  watch-snapshot:local pull --days 14 --out /output/latest.json
```

The type of data you collect, retention, and access controls are your responsibility. Do not expose this single-user runner to other people's accounts.
