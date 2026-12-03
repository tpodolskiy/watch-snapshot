# Security policy

## Reporting

If this repository has **Security → Report a vulnerability** enabled, use that private channel. If it is unavailable, ask a maintainer in a public issue to enable private reporting without including details. Never post keys, tokens, snapshots, exports, or exploitable proof-of-concept material to an issue.

## Boundaries

- The public demo hosts synthetic data. It never needs a Garmin account or key.
- A personal sync process sends requests to Garmin using the official Personal API. Keep the API key scoped to your own installation, in a private key file or secret manager. Do not commit it, place it on a command line, or include it in logs.
- Keep real snapshots and exports outside the repository and any public web root. The viewer imports locally; downloaded CSVs still contain personal data.
- The optional live viewer is loopback-only and has no account system. Do not expose it to the network or use it on a shared host. Use SSH forwarding or an offline export instead.
- The optional MCP adapter is read-only and uses stdio, but its client can send tool results to a model provider. Enable it only in a client you trust with health data.
- Take care with shared machines and third-party browser extensions. If you need an isolated viewer, use a trusted browser profile and the checked-out static files offline.
- If a key may have been exposed, revoke it in Garmin Connect Web, rotate it, and check for existing copies of related exports. Revocation does not delete data already downloaded.

See [architecture and scheduling guidance](docs/architecture.md) for details. The project is not intended as a hosted multi-user service.
