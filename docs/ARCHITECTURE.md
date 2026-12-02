# Architecture and contracts

AetherScholar v1.0 is a single-user local research system. SQLite owns transactional state; the CLI, read-only dashboard and editable local studio consume the same data. The provider layer is separate from storage. No model is trusted to write citations, screening judgments, or evidence.

- Exact identity: only normalized DOI, arXiv identifier, or provider-scoped ID can reconcile works. Contradictory canonical identities are rejected; titles never trigger automatic merges.
- Provenance: raw provider metadata plus normalized records are captured in content-addressed snapshots. A search run preserves its query, provider, result rank, snapshot link, and status. Repeated observations of identical metadata reuse the snapshot.
- Documents: user-imported text, EPUB spine text or page-level PDF extraction; content is SHA-256 addressed. Character offsets are Python Unicode code-point offsets in the stored text, not byte offsets. PDF extracts are not independently validated against page appearance.
- Evidence: a claim is linked only to an exact nonempty text span in a document belonging to a project candidate. Human-specified stance is not a proof of entailment.
- Screening: project-specific decisions and reasons are recorded; a new decision preserves prior events. Excluded and pending documents remain visible but are not counted as included support.
- Audit: checks content hashes, quote spans, foreign keys and SQLite integrity. A malicious writer with full database access can recompute hashes; this is not a cryptographic signature or authenticity proof.
- Research export: deterministic ordering, complete project metadata, document texts, evidence, and search provenance. It may contain copyrighted or confidential text; keep exports local unless authorized.
- Network: discovery is opt-in. The dashboard is read-only; the studio has explicit local POST operations. Provider requests do not send imported documents. Optional local LLM suggestions remain untrusted.

## Implementation stages

A: data and identities; B: provider adapters and provenance; C: claims and review; D: CLI and exports; E: read-only local dashboard and optional local model; F: assurance and portability. G: literature and licensed full text; H: local studio and review workflow; I: deterministic intelligence and optional model drafts; J: backup/recovery, book ingestion, installation and qualification. External provider availability, genuine independent collaboration and scientific validity are distinct verification gates.
