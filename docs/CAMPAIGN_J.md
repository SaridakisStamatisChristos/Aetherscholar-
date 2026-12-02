# Campaign J — release qualification (UCS-Pro R7)

## Contract and scope
Existing public CLI and SQLite schema v3 remain supported. No remote service, mandatory model, GPU, destructive recovery, or new mandatory dependencies. Local source files remain unchanged. Backups and restores create new files only; callers must retain independent copies. Backup input is a trusted existing AetherScholar v3 database. Restore accepts only standalone trusted backups; hashes are integrity checks, not signatures.

| ID | Requirement | Acceptance evidence | State before execution |
|---|---|---|---|
| J1 | Online SQLite backup, non-overwriting restore and integrity audit | round trip, WAL source, corruption/checksum, no-clobber tests | UNVERIFIED |
| J2 | Bounded local book/document corpus import including EPUB | dedup, failed-file isolation, malformed archive, path boundaries | UNVERIFIED |
| J3 | Reproducible benchmark and full synthetic review case | actual CI timings, expected counts, exact spans, recovery | UNVERIFIED |
| J4 | One-command platform installation and package verification | Linux/Windows installer smoke, installed wheel CLI | UNVERIFIED |
| J5 | Explicit live-provider qualification and security hardening | opt-in live results; malformed input and migration tests | UNVERIFIED |
| J6 | Release documentation and cross-platform assurance | exact-head CI and evidence ledger | UNVERIFIED |

## Assumptions and applicability
A1: trusted single-user local workstation, not an authenticated shared service (high confidence). A2: filesystem supports atomic same-directory hard links (medium; unsupported filesystem fails safely). A3: synthetic benchmark sizes are reproducibility workloads, not hardware-independent speed promises (high). A4: EPUB extraction targets unencrypted UTF-8 spine content, not DRM, OCR, embedded media, or full EPUB conformance (high). A5: live providers may require credentials or network access (high).

Distributed deployment, multi-tenant identity, container orchestration and production secrets: N/A. No benchmark superiority, clinical validation, universal provider availability, model accuracy or independent human quality claim. Release qualification is conditional on actual evidence.

## File batches
1. recovery.py, corpus.py, epub.py and contract: non-destructive storage and local book ingestion.
2. qualification.py, CLI and installer/CI integration, regression tests and operator documentation.

## Verification and release policy
The CI matrix retains Ubuntu, Windows and macOS with Python 3.11/3.13; Python 3.12 is used for packaging and benchmark. Branch-only push duplicates are removed in favor of PR validation and main-branch verification; all platform coverage remains. Installer smoke runs on Python 3.11 for every OS. Qualification artifacts contain actual timing data, environment and a synthetic case result. The live workflow is explicitly dispatched, independently of deterministic tests. OpenAlex currently documents bearer-token and query-parameter authentication: https://help.openalex.org/api/authentication/ ; the existing bearer header is retained to avoid exposing the key in URLs.

Migration upgrade is one transaction under a writer lock. Downgrade is not supported; keep a pre-upgrade SQLite backup. The recovery command checks schema signatures, relational/content audit and FTS5 index consistency on a private copy. Publication uses a same-directory hard link; no overwrite fallback. This is not a guarantee of filesystem power-loss durability or resistance to malicious local writers. Restore may fail on databases with inconsistent legacy state; do not bypass the audit.

Adversarial tests exercise live WAL backup, no overwrite, non-SQLite inputs, checksum mismatch, sidecars, wrong schema, tampered data, missing FTS entries, migration rollback, EPUB external paths/encryption, duplicate books, failed-file isolation, cross-project evidence and search provenance. Tests are generated, not verified until exact-revision CI reports success. Local repository clone was blocked by DNS in the execution environment, so no local end-to-end pass is asserted. An initial tree write was rejected for an incorrect tree identifier; the corrected identifier was used and no branch mutation occurred on failure.

## Residual gates
Live-provider fixture tests are not live service evidence. Real scholarly case assessment, accessibility audit by users/assistive technology, target Raspberry Pi or mini-PC performance, independent penetration testing, broader license support and independent scientific validity remain unverified. No tag or published release is authorized by passing CI alone. Verdict before exact-head CI: SYNTHESIS COMPLETE — verification incomplete.
