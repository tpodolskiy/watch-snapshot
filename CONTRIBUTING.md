# Contributing

Small fixes, accessibility improvements, fixtures, and documentation are welcome. Open an issue for changes to the snapshot format or data-handling boundaries.

- Use **invented** training data in tests, screenshots, and issue reproductions. Do not attach real Garmin exports, account IDs, activity maps, logs, cookies, or credentials.
- Keep Garmin access read-only and in the CLI. Browser changes should work offline, on a repository subpath, and without analytics or third-party chart services.
- Preserve the existing schema or document a version migration. Include test cases for missing or partial readings and for zero as a real measurement.
- Run the Python test suite from the root: `python -m unittest discover -s tests -v`. Run the browser workflow locally with the same commands as the repository's CI, using only the synthetic fixture.

A useful pull request describes the change, how it was verified, and any privacy or accessibility impact. Report suspected security issues using [SECURITY.md](SECURITY.md), not a public issue.

Browser suite:

```sh
npm ci --ignore-scripts
npm test
npx playwright install chromium
npm run test:e2e
```

CI runs the Python and JavaScript tests and the Chromium browser suite before deploying the five static demo files from `web/`. No live Garmin credentials are used in CI.
