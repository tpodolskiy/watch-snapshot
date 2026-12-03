# Architecture

## What ships

![Public sample dashboard and private Garmin sync shown as separate paths](architecture.svg)

```mermaid
flowchart LR
  W[Wearable] --> C[Garmin Connect cloud]
  K[Owner's private key] --> S[Single-user Python CLI]
  C -->|Official read-only Personal API| S
  S -->|Allowlisted summaries| J[Private JSON snapshot]
  J -->|Local file selection| V[Static browser dashboard]
  F[Synthetic fixture] --> D[Public GitHub Pages demo]
```

The browser and sync process are independent. The CLI exchanges the owner's Personal API key for a short-lived access token, reads date-bounded Garmin Connect summaries, and writes a minimized snapshot. The dashboard does not call Garmin, need credentials, or upload imported data. A user's snapshot is never part of the demo build. The exporter distinguishes unavailable data from genuine zero values; do not infer training changes from an incomplete window.

The design is intentionally less operationally expensive than a shared application: there is no account database, public ingest endpoint, permanent snapshot storage service, or cross-user trust boundary. It also makes the dashboard portable; it can be used with an existing snapshot while offline. The trade-off is that there is no hosted one-click login or automatic phone-to-dashboard sync. See the [Garmin Personal API FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq) and [official endpoint reference](https://developer.garmin.com/gc-developer-program/personal/swagger-docs).

## Private scheduled sync

Run the CLI as a restricted user on a private server, home computer, or dedicated private runner you control. Put the key outside the checkout in a file readable only by that user or inject it with the scheduler's secret manager. Run from the checkout with the virtual environment's Python, set the key-file path in the scheduler, and write to a private directory. For example, on a machine where the checkout and private output directory already exist:

```cron
GARMIN_API_KEY_FILE=/home/watchsync/.config/watch-snapshot/garmin-key
20 6 * * * cd /home/watchsync/watch-snapshot && .venv/bin/python -m watchsnapshot pull --days 14 --out /home/watchsync/private/latest.json
```

Check the host's scheduled timezone before choosing a time. Do not log or publish the snapshot, place it under a web root, or transfer it through an untrusted channel. Use a private, authenticated channel if you need to retrieve it remotely. Allow for late device sync, key expiration, partial data and upstream rate limits. For privacy, keep only the history you need and remove unused snapshots and CSVs.

## Future: a genuinely multi-user service

Start with the [Garmin Connect Developer Program](https://developer.garmin.com/gc-developer-program/) and ask Garmin about appropriate access to the [Health API](https://developer.garmin.com/gc-developer-program/enterprise/health-api/) and [Activity API](https://developer.garmin.com/gc-developer-program/enterprise/activity-api/). Garmin distinguishes personal access from business integrations and documents [OAuth 2.0](https://developer.garmin.com/gc-developer-program/enterprise/program-faq/). Verify the permitted metrics, scopes, consent flow, storage and redistribution terms in the approved developer portal. Follow the [Garmin API Brand Guidelines](https://developer.garmin.com/downloads/brand/Garmin-Developer-API-Brand-Guidelines.pdf) for source attribution in the viewer and any downstream exports. This project does not imply affiliation, approval, or guaranteed access to any scope.

If approved, keep the viewer and versioned data contract, and replace the personal-key CLI connector with an approved, server-side connection:

1. **Connect.** An authenticated user starts consent. The server binds the approved OAuth flow to that user's session, validates state and redirect destinations, uses PKCE if supported or required, and records the granted scopes.
2. **Collect.** Ingest according to the approved API mechanism. Queue jobs by tenant, make processing idempotent, take bounded backfills, and use retry budgets and backoff. Never treat a failed import as a day with no training.
3. **Isolate.** Authorize each dashboard and export request against the authenticated tenant. Use scoped storage identities, tenant-specific filters enforced at the data layer, encryption in transit and at rest, and vault-managed credentials. Keep tokens out of logs and responses. Test cross-tenant denial explicitly.
4. **Disconnect and delete.** Stop new pulls, revoke access where supported, erase stored tokens and derived records, and document retention and backup expiry. Test disconnect and account deletion end to end.

Production gates: written approval and applicable terms review; documented privacy/consent and deletion; security and tenant-isolation review; synthetic integration and realistic failure tests; operational monitoring with no health values in telemetry. Do not bridge the gap by asking hosted users for personal keys.
