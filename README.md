# AetherScholar

**Local-first scientific research and evidence workspace.** v1.0 release candidate.

AetherScholar separates literature discovery, identity, source text, evidence, and human scholarly judgment. It runs on ordinary CPU hardware; no mandatory API key, model or cloud database.

## Installation

Linux, macOS and Raspberry Pi OS (Python 3.11+ with SQLite FTS5 and venv):

```sh
sh install.sh
.venv/bin/python -m aetherscholar studio
```

Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\python.exe -m aetherscholar studio
```

Open http://127.0.0.1:8765. Add `--pdf` on Unix or `-Pdf` on PowerShell for the optional PDF dependency. Installers may download build or PDF dependencies; runtime core is offline. No admin privileges required. Use a trusted local machine.

## Quick start (Windows / Linux / macOS)

Requires Python 3.11+ with SQLite FTS5. Run from repository root without installing anything:

```sh
python -m aetherscholar init
python -m aetherscholar project "My review" "What does the evidence show?" --criteria "Peer reviewed, relevant methodology"
python -m aetherscholar import examples/works.json --project 1
python -m aetherscholar search retrieval
```

The example records are deliberately synthetic, not real scholarly evidence. Copy the work ID returned by import/search, replace WORK_ID and DOC_ID below with actual output values.

```sh
python -m aetherscholar screen 1 WORK_ID include "Synthetic workflow demonstration"
python -m aetherscholar document WORK_ID examples/evidence.txt
python -m aetherscholar claim 1 "The synthetic retrieval demo found seven items."
python -m aetherscholar quote 1 DOC_ID "The retrieval method found seven of ten items in the demonstration." supports
python -m aetherscholar report 1
python -m aetherscholar audit
python -m aetherscholar export 1 review.json
python -m aetherscholar export 1 review.bib --format bibtex
python -m aetherscholar serve
```

Open http://127.0.0.1:8765 for the read-only library and project dashboard. Use the separate studio command for editable browser workflows. Use `--db path.sqlite` before the command to select another database.

## Real literature discovery

```sh
python -m aetherscholar discover "retrieval augmented generation" --provider crossref --provider arxiv --provider openalex --project 1 --limit 20
```

Discovery is explicit, bounded to 100 results per provider per command, with search provenance and separate failure reporting. Set CROSSREF_MAILTO optionally for polite access; OPENALEX_API_KEY can be supplied as an environment variable subject to provider access limits. API credentials are not committed. Live metadata APIs may be unavailable or rate-limited. Full-text acquisition is explicit and license-gated.

Provider references: [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/), [arXiv API](https://info.arxiv.org/help/api/user-manual.html), [OpenAlex API](https://help.openalex.org/api/).

## Optional components

- PDF text import: `python -m pip install ".[pdf]"`. Extracts page-by-page, without OCR; check extraction against the original.
- Local Ollama suggestion mode: run Ollama separately and install a model. Then `python -m aetherscholar suggest 1 --model YOUR_MODEL`. Only included exact evidence is passed to the loopback model. Suggestions are never saved as authoritative evidence. Review all statements; valid evidence IDs do not prove entailment.
- `python -m aetherscholar packet 1` exports the bounded model input to stdout without calling a model.
- Bibliography outputs include all project candidates (including excluded ones); screening status is preserved in JSON.
- `python -m aetherscholar --help` lists the complete CLI.

## Verification and release

```sh
python -m unittest discover -s tests -v
```

See [architecture and contracts](docs/ARCHITECTURE.md) and [release roadmap](docs/ROADMAP.md). This is a release candidate, not independently certified or a complete automated systematic-review product. Database hashes detect accidental changes; they do not prove source authenticity. Do not upload research exports containing confidential or copyrighted source text without authorization.

## Literature expansion (v0.2)

```sh
python -m aetherscholar discover-pages "cancer immunotherapy" --provider europepmc --project 1 --pages 3 --page-size 20
python -m aetherscholar graph --project 1
python -m aetherscholar acquire WORK_ID PMC123456
python -m aetherscholar search-text "immune response" --project 1
```

Replace WORK_ID and PMCID with identifiers from a matching Europe PMC open-access discovery result. Only explicit CC-BY-4.0/CC0 JATS with matching identity is accepted; unsupported XML and licenses are rejected. The database migrates from schema 1 to 2 on open; back up the database before upgrading. Existing JSON exports remain schema 1 with additive extension fields. See [Campaign G](docs/CAMPAIGN_G.md) for limitations.

## Interactive research studio (v0.3)

```sh
python -m aetherscholar studio
```

Open http://127.0.0.1:8765. The interactive studio supports explicit discovery, project and candidate management, two-stage screening and adjudication, text paste, evidence linking, extraction, bias judgments, full-text search and JSON download. Reviewer names are local self-reported labels, not authenticated accounts. The old read-only `serve` command still works. Schema 3 migrates existing libraries on open; back up first. See [Campaign H](docs/CAMPAIGN_H.md) for security boundaries, review semantics and limitations.

## Scholarly intelligence (v0.4)

```sh
python -m aetherscholar plan 1
python -m aetherscholar retrieve 1 "immune response"
python -m aetherscholar synthesize 1
python -m aetherscholar research-run 1 --model YOUR_LOCAL_MODEL --critic YOUR_SECOND_LOCAL_MODEL --output draft.json
python -m aetherscholar validate-draft 1 draft.json
```

The first three commands need no model or network. The optional fourth command contacts only the local Ollama instance and only sends included, claim-linked evidence. Model names must refer to installed models. Its outputs are drafts, not verified claims; the final command checks exact current context and structural citations, not semantic truth. Studio includes an Intelligence view for deterministic retrieval and evidence assessment. No database schema change. See [Campaign I](docs/CAMPAIGN_I.md).

## Local book library

```sh
python -m aetherscholar ingest-directory "/path/to/books" --max-files 10000
python -m aetherscholar search-text "dialectical materialism"
```

Supports unencrypted UTF-8 EPUB, TXT, Markdown and optional text-based PDF. Files are identified by their SHA-256 bytes, with duplicate copies sharing a work identity. The filename supplies a title; this is not automatic ISBN/author cataloguing. The extracted texts and source filename/hash provenance are retained, not the original binaries. Maintain your original book files. No OCR, DRM handling or MOBI support. Failed files are reported without rolling back successful ones. Symlinks are skipped in ordinary traversal; use trusted source directories. To add books to an existing project, include `--project ID`.

## Backup and recovery

```sh
python -m aetherscholar --db library.sqlite backup library-backup.sqlite
python -m aetherscholar restore library-backup.sqlite recovered.sqlite
python -m aetherscholar --db recovered.sqlite audit
```

The backup reports a SHA-256; optionally pass it to restore with `--sha256 HASH`. Recovery accepts trusted standalone schema-v3 backups, validates the library and FTS consistency, and never overwrites existing files or stale sidecars. Restore to a new name, inspect it, and only then switch to that database. Requires a filesystem supporting same-directory hard links. For older databases, preserve a consistent SQLite backup before upgrading with a supported SQLite tool; never copy only the main file of an active WAL database. Keep independent backup copies.

## Release qualification

```sh
python -m aetherscholar doctor
python -m aetherscholar case-study
python -m aetherscholar benchmark --works 10000 --queries 7
python -m aetherscholar live-smoke
```

Only the last command contacts public metadata services. It sends a fixed public query, not library contents. CI executes deterministic tests, installer smoke, wheel packaging, a synthetic review/recovery case and a measured synthetic corpus benchmark. Live provider qualification is separate and explicitly invoked. See [Campaign J](docs/CAMPAIGN_J.md) and [Operations](docs/OPERATIONS.md) for precise guarantees and outstanding external qualification.
