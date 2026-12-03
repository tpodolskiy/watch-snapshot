# Project positioning and launch

## What makes it useful

Watch Snapshot pairs an official read-only connector with a no-account sample demo and a dashboard that can open private exports offline. Lead with that trade-off, not a “first” claim. The ecosystem already includes [Garmin's official Python client](https://github.com/garmin/connect-personal-api-python), an [official-API remote MCP example](https://github.com/barcia/garmin-mcp), and a [self-hosted KPI dashboard](https://github.com/lucrach/garmin-kpi-dashboard). This project focuses on a portable snapshot format, a strict separation between public demo and personal data, and automated tests for that boundary.

## Suggested launch sequence

1. Pin the repository to your GitHub profile and place the demo link first in the README. Add topics such as `garmin-connect`, `fitness-dashboard`, `privacy`, `python`, and `self-hosted`.
2. Record a short screencast with **synthetic data**: load the demo, change the date range, export a filtered CSV, and show tests in CI. Use a clean unrelated browser profile to avoid exposing account details.
3. Open a few small starter issues: add an accessible chart view, document a private scheduler for another OS, and extend a synthetic fixture for missing data. Tag well-scoped tickets `good first issue`, and request minimal synthetic repros.
4. Share where projects are welcome (for example, a relevant Garmin developer community, a self-hosting community’s showcase thread, or Show HN). Read each community’s current posting rules before sharing. Ask for real feedback, not coordinated stars.

### Short launch draft

> I built Watch Snapshot, an open-source Garmin Connect dashboard that keeps credentials out of the browser. The [live demo](https://tpodolskiy.github.io/watch-snapshot/) uses synthetic data and opens without an account. For personal use, a small CLI reads the official Garmin API and saves a private JSON snapshot you can open offline. I’d love feedback on which recovery trends or data gaps the dashboard should explain better.

### Portfolio blurb

> Built Watch Snapshot, a privacy-first sync and dashboard for fitness data. Designed a read-only data pipeline with a versioned interchange format and separated an offline personal viewer from a public synthetic-data demo. Added fake-client tests and browser automation without needing production credentials in CI.

### Interview walkthrough

- **Problem:** Make wearable trends easy to explore without putting health data into a public SaaS.
- **Key decision:** Separate ingestion and storage from visualization. Users hold their keys; the hosted demo is deliberately synthetic.
- **Demonstrate:** Pull from a fake client in a test, show partial data in the chart, and export a filtered CSV. Point out what the UI does when the same input has no records.
- **Discuss trade-offs:** Metrics vary per device. Pull-based snapshots can be stale. Atomic writes and explicit coverage protect interpretation. Scaling to other users means an approved OAuth integration, isolation, consent, and deletion, not a shared key form.
