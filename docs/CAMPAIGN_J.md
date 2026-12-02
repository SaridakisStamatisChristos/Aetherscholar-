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
