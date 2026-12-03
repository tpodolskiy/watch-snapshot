# Maintainer handbook

## Review and merge

1. Pull requests should keep CLI, real snapshots, and credentials out of the demo payload. Check the publish job's explicit file allowlist and make sure any demo fixtures are invented.
2. Run **Verify and publish demo** on the PR. Check Python and JavaScript unit tests, browser automation, and the Docker CLI smoke test. Do not merge with a failing check or missing browser result.
3. For boundary or schema changes, run one synthetic import, one corrupt import, and one partial-coverage fixture. Confirm that resetting the viewer or reloading the viewer leaves no persisted data. Review exports in a temporary trusted profile.
4. Merge to `main`. The workflow builds the Pages artifact from approved static files, then deploys it. Check the workflow's deploy result and open the demo on desktop and mobile. It should start in synthetic mode without authentication.

## Cut a viewer release

Use a new `vX.Y.Z` tag rather than modifying an old artifact. Review the exact commit first. Keep release notes focused on user-facing changes, compatibility, and any fix or migration.

1. Open **Actions → Verify and publish demo → Run workflow**.
2. Select `main` and enter the new tag in **release_version**, for example `v0.2.0`. Leave the field blank for ordinary verification and demo deployment.
3. Wait for all required checks and packaging, then verify the GitHub Release attaches `watch-snapshot-viewer-vX.Y.Z.zip` and `SHA256SUMS`. The versioned download is the **static viewer**, not the Python sync CLI. Use the source checkout for the latter.
4. Download both files to one directory and verify bytes before unzipping:

   ```sh
   sha256sum -c SHA256SUMS
   # macOS alternative
   shasum -a 256 -c SHA256SUMS
   ```

5. If the release workflow generated a GitHub build attestation, verify provenance as well. Replace `OWNER/REPO` with the release repository and use the actual file name:

   ```sh
   gh attestation verify watch-snapshot-viewer-v0.2.0.zip -R OWNER/REPO
   ```

   A matching checksum detects unexpected changes to the ZIP relative to the published digest. An attestation additionally binds the artifact to a GitHub build; it is not a substitute for code review. See [GitHub’s verification instructions](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations).
6. Unzip and serve only the viewer files over loopback. In a clean browser, open the demo, apply a date/type filter, check period comparison and coverage, export a CSV, and import a synthetic snapshot. Verify the downloaded copies have no private data.

## Roll back or respond to an incident

- **Broken demo:** Revert the bad change in a reviewed PR to restore the last known-good source. Let the normal Pages workflow rebuild from `main`, then recheck the live link. Avoid rebuilding from an unchecked local ZIP.
- **Broken release:** Mark it as superseded in the release notes and issue a new fixed version. Do not silently reuse a tag or replace published bytes under the same version.
- **Possible credential or private-data exposure:** Disable the affected deployment and asset downloads where applicable. Revoke and rotate any exposed Garmin key at Garmin; never wait for history cleanup to do that. Do not share payload details in public issues. Identify exposed files, releases, logs, cached copies, and forks; removing the main branch file alone is not sufficient. Follow the private channel in [SECURITY.md](../SECURITY.md).
- **Garmin availability:** Do not retry a rate‑limited pull in a tight loop. Preserve the last good file and show its timestamp. Reproduce test failures with synthetic data rather than soliciting logs containing real health data.

There is no public backend, production user registry, or shared Garmin integration to operate today. A hosted multi-user service requires the separate [Garmin developer approval and isolation plan](architecture.md).
