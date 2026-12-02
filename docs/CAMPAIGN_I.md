# Campaign I: evidence-constrained scholarly intelligence

## Contract (UCS-Pro R7)
All research remains local by default. Existing v3 schema and commands are preserved. Models are optional and can propose but cannot write claims, votes, or evidence. No automatic scholarly approval, external model requests, background jobs or hidden paid dependency.

| Requirement | Acceptance evidence | Surface | State before CI |
| --- | --- | --- | --- |
| I1 structured plan | project-scoped plan, no invented findings | intelligence.plan | UNVERIFIED |
| I2 bounded lexical hybrid retrieval | scope, exact span and deterministic ranking tests | intelligence.retrieve | UNVERIFIED |
| I3 deterministic synthesis | eligible evidence, stable digest, empty case | intelligence.synthesize | UNVERIFIED |
| I4 contradictions and uncertainty | distinct work counts and opposing stance tests | intelligence.classify | UNVERIFIED |
| I5 structural citation validation | cross-claim, missing opposition, stale context, tamper tests | intelligence.audit_bundle | UNVERIFIED |
| I6 optional bounded local model | fixture transport, malformed responses, no-evidence refusal, unchanged database | orchestration | UNVERIFIED |
| I7 integration | CLI, read-only browser intelligence page and full existing CI | cli/studio/tests | UNVERIFIED |

## Assumptions
A1: single-user loopback deployment, inherited (high confidence, invalidated by a multi-user/cloud requirement). A2: lexical fusion is adequate as a CPU-first baseline (medium confidence, invalidated by retrieval quality benchmarks); embeddings are not implemented. A3: Ollama local runtime is optional and user-installed (medium confidence; live smoke required). Semantic entailment, independent reviewer quality, clinical validation, and ranking superiority are explicitly unverified.

## Design
Batch 1: intelligence.py, orchestration.py and contract. Batch 2: CLI and studio integration, docs and tests. No new schema migration is necessary; research results are JSON values or explicit external files, never authoritative database mutations. Retrieval is project-scoped, included-only by default; optional pending/all scopes are exploratory and never enter the model packet. The document shortlist is bounded and scanning is truncated to 200k Unicode code points per selected document. Metadata rank boosts lexical document hits; no vector embedding or semantic reranking claims. Exact quoted offsets are relative to immutable stored text.

Synthesis enumerates every current included claim-linked source, distinguishes contextual/support/contradiction annotations and counts distinct work IDs rather than assuming independent studies. The model pipeline is one draft call plus at most one optional critique call; it accepts no arbitrary endpoints, tools, or action instructions. Model output references only eligible evidence belonging to the claimed statement and must retain every annotated opposing evidence ID when drafting that claim. A model can still misrepresent evidence in prose; citation integrity is not entailment. Bundle hashes detect accidental changes, not malicious authorship. Current evidence context must still match after model calls and during later validation. Human judgment remains mandatory.

## Applicability
Distributed services, account auth, deployment, secret changes and new migrations: N/A for this local read-only extension. Loopback transport, data scope, resource bounds, malformed outputs and stale decisions are applicable. CI verifies fixture behavior across supported platforms; live model quality, real-world retrieval evaluation, and security certification are not asserted.

## Evidence closure and adversarial checkpoint
Model bundles embed the exact evidence context and prompt fingerprints; they may contain sensitive or copyrighted source text and must remain local unless authorized. A valid hash is not a signature. Draft and critique shape, scope, status, and current context are revalidated. SQLite read snapshots bind audit and retrieval/context reads; they are released before model calls. The retrieval shortlist is bounded, but the inherited whole-library audit can be expensive on large libraries. Model calls are sequential and use socket timeouts, not a guaranteed wall-clock deadline. No performance claim is made.

Tests exercise empty context, Unicode spans, project and screening boundaries, duplicate/cross-claim IDs, omission of opposing evidence, forged status, missing critique, dependency failure, tampering and stale context. These tests are fixtures; actual model judgment and scientific entailment are not verified. Release verdict remains SYNTHESIS COMPLETE — verification incomplete until exact-revision CI is observed.
