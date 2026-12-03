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
  S -->|Optional rolling refresh| J
  J -->|Local read| L[Private loopback dashboard]
  J -->|Local read| M[Optional read-only stdio MCP]
  F[Synthetic fixture] --> D[Public GitHub Pages demo]
```

The browser and sync process are independent. The CLI exchanges the owner's Personal API key for a short-lived access token, reads date-bounded Garmin Connect summaries, and writes a minimized snapshot. The dashboard does not call Garmin, need credentials, or upload imported data. A user's snapshot is never part of the demo build. The exporter distinguishes unavailable data from genuine zero values; do not infer training changes from an incomplete window.

The design is intentionally less operationally expensive than a shared application: there is no account database, public ingest endpoint, permanent snapshot storage service, or cross-user trust boundary. It also makes the dashboard portable; it can be used with an existing snapshot while offline. The trade-off is that there is no hosted one-click login. Private refresh starts after Garmin Connect receives the watch data. See the [Garmin Personal API FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq) and [official endpoint reference](https://developer.garmin.com/gc-developer-program/personal/swagger-docs).

## Private scheduled sync

The opt-in `serve` process owns a single rolling snapshot. It backfills on first run, then refetches the configured overlap and any uncovered dates after downtime; it replaces the refreshed dates rather than appending duplicates. Strict normalization and an atomic rename protect the last good file. Edits older than the overlap need a fresh backfill. Use one writer per path.

A private viewer reads the file through a same-origin loopback endpoint with no public listener, using hostname checks, cache prevention, and no uploads. The browser polls the local file, not Garmin. The optional stdio MCP adapter reads the same file on demand without a Garmin credential or sync tool. Public Pages never ships the live endpoint, MCP, or snapshots.

See [private deployment](private-host.md) and [MCP setup](mcp.md). Use a dedicated single-user host if you need an always-on deployment.

## Related projects

[garmin-dash](https://github.com/yong-space/garmin-dash) demonstrates scheduled, self-hosted sync and calendar views. [garmin-personal-mcp](https://github.com/indaco/garmin-personal-mcp) demonstrates direct Garmin access in AI clients. Watch Snapshot implements those ideas independently, with a static synthetic demo and tools that read only a local, minimized snapshot.

## Future: a genuinely multi-user service

Start with the [Garmin Connect Developer Program](https://developer.garmin.com/gc-developer-program/) and ask Garmin about appropriate access to the [Health API](https://developer.garmin.com/gc-developer-program/enterprise/health-api/) and [Activity API](https://developer.garmin.com/gc-developer-program/enterprise/activity-api/). Garmin distinguishes personal access from business integrations and documents [OAuth 2.0](https://developer.garmin.com/gc-developer-program/enterprise/program-faq/). Verify the permitted metrics, scopes, consent flow, storage and redistribution terms in the approved developer portal. Follow the [Garmin API Brand Guidelines](https://developer.garmin.com/downloads/brand/Garmin-Developer-API-Brand-Guidelines.pdf) for source attribution in the viewer and any downstream exports. This project does not imply affiliation, approval, or guaranteed access to any scope.

If approved, keep the viewer and versioned data contract, and replace the personal-key CLI connector with an approved, server-side connection:

1. **Connect.** An authenticated user starts consent. The server binds the approved OAuth flow to that user's session, validates state and redirect destinations, uses PKCE if supported or required, and records the granted scopes.
2. **Collect.** Ingest according to the approved API mechanism. Queue jobs by tenant, make processing idempotent, take bounded backfills, and use retry budgets and backoff. Never treat a failed import as a day with no training.
3. **Isolate.** Authorize each dashboard and export request against the authenticated tenant. Use scoped storage identities, tenant-specific filters enforced at the data layer, encryption in transit and at rest, and vault-managed credentials. Keep tokens out of logs and responses. Test cross-tenant denial explicitly.
4. **Disconnect and delete.** Stop new pulls, revoke access where supported, erase stored tokens and derived records, and document retention and backup expiry. Test disconnect and account deletion end to end.

Production gates: written approval and applicable terms review; documented privacy/consent and deletion; security and tenant-isolation review; synthetic integration and realistic failure tests; operational monitoring with no health values in telemetry. Do not bridge the gap by asking hosted users for personal keys.
