# Changelog

## Unreleased

- Add opt-in private self-hosted auto-sync. Refresh a bounded recent window, retain older days and preserve the last good snapshot on errors.
- Add a daily heatmap for the active trend metric, distinguishing missing readings from zero.
- Add an optional stdio MCP adapter for recent workouts and coverage-aware period comparisons, with no Garmin key or network endpoint.
- Exercise the live loopback viewer and MCP protocol with synthetic data in CI.

## 0.2.0

- Compare a selected window with the previous equal-length period. Coverage and partial data are visible; comparisons with missing data do not invent deltas.
- Validate snapshots locally with a versioned JSON Schema and a CLI inspector that reports coverage without printing readings.
- Add a non-root container smoke check, reproducible viewer archive, release checksums, and GitHub build provenance.
- Document the project architecture, maintainer workflow, rollback, and privacy incident handling.

## Initial public demo

- Read-only personal exporter, synthetic GitHub Pages demo, private browser import, trend charts, and filtered CSV export.
