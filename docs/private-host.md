# Schedule sync on an always-on host you control

Watch Snapshot does not require a public endpoint. Run the CLI on a private VPS, NAS, or home server and retrieve the resulting JSON via a private channel, such as SSH. Keep the repo checkout, Garmin key, and export in separate directories. Do not run the sync using secrets in a public fork or copy snapshots into `web/`.

On a trusted Linux host, use a dedicated account, install Python 3.12+, clone the project into `$HOME/watch-snapshot`, and install dependencies in a venv. Follow the README to create the private key and output directories. Then add this example to that user's crontab, changing the time as needed:

```cron
23 6 * * * cd "$HOME/watch-snapshot" && GARMIN_API_KEY_FILE="$HOME/.config/watch-snapshot/garmin-key" .venv/bin/python -m watchsnapshot pull --days 14 --out "$HOME/watch-snapshots/latest.json"
```

The scheduler uses the host's timezone; add `--timezone Region/City` to the pull command to control the reporting window. The CLI will not replace a good snapshot by default if Garmin fails. Review cron errors privately, and rotate the key in Garmin Connect before it expires. Revoke the key and delete the snapshot when retiring the setup.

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
