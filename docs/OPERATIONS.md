# Operations and recovery

## Local startup
Install using README instructions, then invoke the installed CLI or the virtual environment Python. Use `--db /path/to/library.sqlite` before the command to select a library. The studio binds to loopback only; do not expose it through port forwarding, tunnels or reverse proxies. Reviewer labels are self-reported, not separate authenticated accounts.

## Data handling
SQLite stores source text, metadata snapshots, exact evidence, screening and review history. Library exports and model bundles can contain confidential or copyrighted source text. Preserve them locally. External discovery is opt-in and sends queries to selected services. Local Ollama is optional; do not enable a model unless you trust the local runtime and its settings.

For batch books, keep originals and use a separate library directory. Each supported file is independently atomic. An interrupted or failed run can be retried; identical bytes and identical extracted content deduplicate. A changed file produces a different work. Do not equate exact byte identity with editions or ISBNs. Text extracts are not independently validated against original presentation.

## Backup and recovery
1. Run backup to a nonexistent file on a trusted local filesystem supporting hard links.
2. Record the reported SHA-256 separately, keep a second copy, and verify recovery periodically.
3. Restore to a new unused path, optionally verifying the recorded checksum.
4. Open the recovered library, run audit, compare projects and evidence, then select that file using --db.
5. Keep the prior library until satisfied. Never copy a live WAL database main file alone.

Backup is a SQLite online snapshot, not an archive of original PDF/EPUB files. Restore only accepts current schema-v3 standalone backups, not untrusted downloaded databases. Backup and restore reject existing destination and journal sidecars; they do not delete user data. No in-place repair or overwrite. If upgrading an older trusted database, create a consistent backup using SQLite's backup API before opening it with a new version. No downgrade migration is offered.

## Qualification and incident response
Run doctor, case-study, benchmark and unit tests as documented. For failed CI, distinguish job cancellation from actual failing steps. Re-run only cancelled or failed jobs; investigate real failures. Live metadata smoke is optional and may fail because of credentials, rate limits or service outages. Do not weaken fixture tests to hide these conditions.

## Release acceptance
Require exact-head PR test matrix and package job success. Inspect the release-qualification artifact for actual timing and synthetic case evidence. Live-provider reports, target-hardware benchmarking, accessibility/usability and independent scholarly validation are separate from CI. A code release candidate is not a certification of scientific conclusions or production security.
