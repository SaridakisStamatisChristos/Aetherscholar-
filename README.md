<div align="center">

# AetherScholar

### Your private library. Your research laboratory. Your evidence.

**A local-first research workstation for academic literature, personal book collections, systematic review and evidence-constrained AI-assisted scholarship.**

[![Version](https://img.shields.io/badge/version-1.0.0-176b78?style=flat-square)](#release-evidence)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#installation)
[![SQLite](https://img.shields.io/badge/SQLite-FTS5-003B57?style=flat-square&logo=sqlite&logoColor=white)](#architecture)
[![CI](https://github.com/SaridakisStamatisChristos/Aetherscholar-/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SaridakisStamatisChristos/Aetherscholar-/actions/workflows/ci.yml)
[![Runtime](https://img.shields.io/badge/runtime%20dependencies-0-238636?style=flat-square)](#architecture)

[Quick start](#quick-start) · [Capabilities](#capabilities) · [Architecture](#architecture) · [Book library](#personal-book-library) · [Research workflow](#research-workflow) · [Performance](#measured-performance) · [Commands](#command-reference)

</div>

---

## What is AetherScholar?

AetherScholar brings a personal digital library and a structured scholarly research workflow into one lightweight application. Index books, discover academic literature, organize research projects, screen studies, record exact passages, compare opposing findings and produce traceable research packages.

It is designed for ordinary CPU hardware: the core uses Python and SQLite, not a mandatory language model, vector database, cloud account or GPU. The browser-based Research Studio and command-line interface share the same local database. Optional model-assisted drafting is deliberately separated from authoritative evidence.

> **Evidence before inference.** A quotation must correspond to exact stored source text. An AI draft is a proposal, never a verified scientific conclusion.

| Use AetherScholar as a… | What you can do |
| --- | --- |
| **Personal knowledge library** | Import a directory of EPUB, TXT, Markdown and optional PDF files; search their contents offline. |
| **Literature discovery workstation** | Search four scholarly metadata services, reconcile stable identifiers and retain raw provider observations. |
| **Systematic review workspace** | Define questions and criteria, screen studies, resolve disagreements, record structured extractions and track review flow. |
| **Evidence notebook** | Link individual claims to supporting, contradictory or contextual passages, with immutable source versions and exact offsets. |
| **Research intelligence engine** | Generate a deterministic evidence dossier or explicitly invoke a local drafting model and optional critic. |
| **Research archive** | Export bibliographies and research JSON, audit the database, and create verified non-overwriting backups. |

## Capabilities

| Domain | Implemented functionality |
| --- | --- |
| Ingestion | Single-document import; recursive book-directory import; byte-hash deduplication; per-file failure isolation |
| Discovery | Crossref, arXiv, OpenAlex, Europe PMC; bounded pagination; recorded search outcomes |
| Identity | DOI, arXiv and provider-scoped aliases; explicit conflict rejection; raw metadata snapshots |
| Full text | SQLite FTS5; conservative JATS extraction for supported open-access licenses; EPUB spine extraction |
| Organization | Projects, inclusion criteria, candidate queues, project-specific screening history |
| Systematic review | Abstract and full-text stages; distinct reviewer labels; separate adjudication; stale-decision invalidation |
| Evidence | Exact Unicode spans, source locators, SHA-256, human-annotated stances, structured extraction |
| Analysis | Research planning scaffold, lexical rank fusion, claim dossiers, contradiction classification, PRISMA-oriented counts |
| AI | Optional loopback Ollama draft and critic; claim-scoped citation validation; current-context verification |
| Interface | Editable Research Studio, read-only dashboard, command-line tools |
| Export | JSON research packages, BibTeX, RIS, model evidence packets |
| Reliability | Atomic schema migrations, content and relational audits, online backup, standalone restore, FTS consistency checks |
| Qualification | Cross-platform tests, installers, wheel, synthetic end-to-end review, measured corpus benchmark |

## Architecture

The core has no third-party runtime dependency. Python's standard library handles the application and its local HTTP interface; SQLite provides persistent relational storage and full-text search.

```mermaid
flowchart TB
    subgraph INPUTS["Sources"]
        direction LR
        BOOKS["Local books<br/>EPUB · TXT · MD · PDF"]
        META["Academic metadata<br/>4 providers"]
        OA["Licensed full text<br/>Europe PMC JATS"]
    end

    subgraph CORE["AetherScholar · local Python core"]
        direction TB
        ING["Corpus ingestion & identity"]
        REV["Research projects & screening"]
        EVI["Evidence & provenance"]
        RET["FTS5 retrieval & lexical fusion"]
        SYN["Evidence dossiers & contradiction analysis"]
        ING --> REV --> EVI
        EVI --> SYN
        RET --> SYN
    end

    DB[("SQLite · schema v3<br/>Works · snapshots · source text<br/>reviews · claims · evidence · FTS5")]
    CLI["Command-line interface"]
    UI["Research Studio<br/>localhost:8765"]
    AI["Optional local Ollama<br/>Draft model + critic"]
    OUT["Research JSON · BibTeX · RIS<br/>Verified SQLite backups"]

    BOOKS --> ING
    META --> ING
    OA --> ING
    ING --> DB
    REV <--> DB
    EVI <--> DB
    DB --> RET
    CLI --> CORE
    UI --> CORE
    SYN -. "explicit evidence packet" .-> AI
    AI -. "unverified draft" .-> CLI
    DB --> OUT

    classDef source fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef engine fill:#d9f3ed,stroke:#16836c,color:#103b34
    classDef storage fill:#fef3c7,stroke:#b7791f,color:#422006
    classDef optional fill:#ede9fe,stroke:#7c3aed,color:#312e81
    class BOOKS,META,OA source
    class ING,REV,EVI,RET,SYN,CLI,UI engine
    class DB,OUT storage
    class AI optional
```

The external boundaries are explicit. Literature discovery sends selected queries to public providers; model drafting sends an eligible evidence packet to the local Ollama endpoint only when requested. Neither is required for library search, screening, evidence dossiers or recovery.

### Evidence provenance

The fundamental distinction is between an academic work, a retrieved metadata observation, a specific version of source text and a human claim about that text.

```mermaid
erDiagram
    WORKS ||--o{ ALIASES : identifies
    WORKS ||--o{ SNAPSHOTS : observes
    WORKS ||--o{ DOCUMENTS : contains
    PROJECTS ||--o{ CANDIDATES : organizes
    WORKS ||--o{ CANDIDATES : selected_as
    CANDIDATES ||--o{ SCREENING_EVENTS : records
    CANDIDATES ||--o{ REVIEW_VOTES : receives
    PROJECTS ||--o{ CLAIMS : defines
    CLAIMS ||--o{ EVIDENCE : links
    DOCUMENTS ||--o{ EVIDENCE : anchors
    WORKS ||--o{ ACQUISITIONS : acquires

    WORKS {
        string id PK
        string title
        string doi
        string arxiv
    }
    DOCUMENTS {
        string id PK
        string locator
        string sha256
        string content
    }
    CLAIMS {
        integer id PK
        string statement
    }
    EVIDENCE {
        integer id PK
        integer start
        integer end
        string quote
        string stance
    }
```

This is a conceptual view of the principal relations, not a complete physical schema diagram. Each evidence item stores a source locator and exact Unicode character span, and inherits eligibility from project screening. A source may support one claim and contradict another. Hashes and structural validation detect inconsistencies; they do not prove source authenticity or scientific entailment.

## Installation

### Requirements

| Requirement | Details |
| --- | --- |
| Python | 3.11 or later; CI covers 3.11 and 3.13, packaging uses 3.12 |
| SQLite | Python's bundled or system SQLite must support FTS5 |
| CPU | No GPU required for deterministic core features |
| Storage | Depends on extracted source text and indexes; preserve original books separately |
| Network | Needed for cloning/install dependencies and explicit online discovery, not offline core operation |
| Optional PDF | `pypdf` via the PDF extra |
| Optional AI | Separately installed local Ollama and a compatible model |

The application is suitable for evaluation on desktop computers, laptops, mini PCs and Raspberry Pi systems with supported Python/SQLite. Raspberry Pi performance has not yet been measured.

### Windows PowerShell

```powershell
git clone https://github.com/SaridakisStamatisChristos/Aetherscholar-.git
cd Aetherscholar-
powershell -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\python.exe -m aetherscholar studio
```

Add `-Pdf` to the installer invocation to enable PDF extraction.

### Linux, macOS and Raspberry Pi OS

```bash
git clone https://github.com/SaridakisStamatisChristos/Aetherscholar-.git
cd Aetherscholar-
sh install.sh
.venv/bin/python -m aetherscholar studio
```

Add `--pdf` to the shell installer for PDF support. The OS may need a Python venv package installed. Installers may download build or optional PDF dependencies; the deterministic application runs offline afterward.

Open **[http://127.0.0.1:8765](http://127.0.0.1:8765)** in your browser. Use the virtual environment's Python for the following examples, or activate that environment first.

### Install directly with pip

```bash
python -m pip install .
# Alternatively, include optional PDF support:
python -m pip install ".[pdf]"
aetherscholar doctor
aetherscholar studio
```

The source checkout can also run directly with `python -m aetherscholar` without installation for core features.

## Quick start

Create a project, import synthetic example records and inspect the library:

```bash
python -m aetherscholar init
python -m aetherscholar project "My review" "What does the evidence show?" --criteria "Relevant methodology"
python -m aetherscholar import examples/works.json --project 1
python -m aetherscholar search retrieval
python -m aetherscholar studio
```

These example records are deliberately fictional. The project ID `1` assumes a fresh database. Use the IDs returned by the CLI in an existing library.

Select a different database using the global option **before** the command:

```bash
python -m aetherscholar --db my-library.sqlite studio
```

For an automated, self-contained demonstration that does not alter your personal database:

```bash
python -m aetherscholar case-study
```

## Personal book library

AetherScholar can organize and search a large collection of personal documents without requiring a research project or an AI model.

```mermaid
flowchart LR
    A["Book directory"] --> B["Recursive discovery<br/>Supported formats"]
    B --> C["SHA-256 of exact bytes"]
    C --> D["Parse pages or EPUB spine"]
    D --> E{"Valid source text?"}
    E -->|"Yes"| F["Atomic work + document import"]
    E -->|"No"| G["Record per-file failure"]
    F --> H[("SQLite + FTS5")]
    H --> I["Offline search"]
    H --> J["Optional project assignment"]

    classDef good fill:#d9f3ed,stroke:#16836c,color:#103b34
    classDef bad fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    class F,H,I,J good
    class G bad
```

```powershell
python -m aetherscholar ingest-directory "D:\Books" --max-files 10000
python -m aetherscholar search-text "dialectical materialism"
```

```bash
python -m aetherscholar ingest-directory "/home/user/books"
python -m aetherscholar search-text "algebraic topology" --limit 30
```

| Format | Extraction |
| --- | --- |
| EPUB | Unencrypted UTF-8 EPUB spine text, in reading order |
| PDF | Optional text extraction, page by page; no OCR |
| TXT / TEXT | UTF-8 text |
| Markdown | UTF-8 source text |

Identical file bytes resolve to one work identity; this is not ISBN or edition reconciliation. File names provide initial titles. Up to 10,000 supported files may be selected in one command, with a 64 MB input-file limit. Large files, unsupported or encrypted EPUBs and malformed inputs are rejected or reported as failed. Each file commits independently, so retrying is safe for already imported identical content.

Original book files remain untouched and are **not** included as binaries in the research database. Retain them separately. Use trusted local directories; ordinary symlinks are skipped.

To associate the imported books with a project, use `--project ID`.

## Research workflow

### 1. Discover literature

| Provider | Scope | Command |
| --- | --- | --- |
| [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) | DOI-linked scholarly metadata | `crossref` |
| [arXiv](https://info.arxiv.org/help/api/user-manual.html) | Preprints and research manuscripts | `arxiv` |
| [OpenAlex](https://help.openalex.org/api/) | Scholarly work metadata and citation references | `openalex` |
| [Europe PMC](https://europepmc.org/RestfulWebService) | Biomedical and life-science metadata; supported OA JATS | `europepmc` |

```bash
python -m aetherscholar discover-pages "retrieval augmented generation" --provider crossref --provider arxiv --project 1 --pages 3 --page-size 20
python -m aetherscholar discover-pages "cancer immunotherapy" --provider europepmc --project 1
python -m aetherscholar graph --project 1
```

The original `discover` command supports Crossref, arXiv and OpenAlex; use `discover-pages` for all four providers. Paginated searches are bounded to 10 pages per provider and 100 records per page. Provider failures are recorded independently; live services can impose quotas or require credentials.

Optional environment variables: `CROSSREF_MAILTO` and `OPENALEX_API_KEY`. Never commit credentials. Citation graph edges are drawn from available provider metadata, and unresolved references are retained instead of invented.

### 2. Acquire source text

```bash
python -m aetherscholar document WORK_ID source.pdf
python -m aetherscholar acquire WORK_ID PMC123456
python -m aetherscholar documents WORK_ID
python -m aetherscholar text DOCUMENT_ID
```

Replace the placeholder IDs with actual output values. For online acquisition, the work must have a matching Europe PMC open-access metadata snapshot. JATS identity and explicit article-level CC BY 4.0 or CC0 license URLs are validated. Unsupported licenses, XML or identity mismatches are rejected. The original acquisition XML and its digest are preserved, alongside conservatively extracted paragraphs. Article-level licenses do not necessarily cover third-party components.

### 3. Screen and adjudicate

The editable Research Studio exposes the same review state as the CLI. Use legacy direct screening for a simple personal project, or structured review with distinct reviewer labels and a separate adjudicator.

```mermaid
flowchart TD
    C["Candidate · pending"] --> A["Abstract votes<br/>At least 2 reviewer labels"]
    A --> D{"Separate adjudicator"}
    D -->|"Exclude"| X["Excluded"]
    D -->|"Include"| F["Stored full text<br/>Full-text votes"]
    F --> G{"Separate adjudicator"}
    G -->|"Exclude"| X
    G -->|"Include"| I["Included"]
    A -. "New or revised vote" .-> P["Invalidate stale decision<br/>Return to unresolved review"]
    F -. "New or revised vote" .-> P
    P --> C
    I --> E["Eligible claim-linked evidence"]

    classDef yes fill:#d9f3ed,stroke:#16836c,color:#103b34
    classDef no fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    classDef pending fill:#fef3c7,stroke:#b7791f,color:#422006
    class I,E yes
    class X no
    class C,P pending
```

This diagram summarizes the dependency rules; a changed abstract adjudication invalidates downstream full-text votes. New or revised votes invalidate the affected adjudication. Structured review prevents direct-screening bypass after votes begin. Reviewer labels are self-reported, not authenticated people or proof of independent review.

```bash
python -m aetherscholar reviewer 1 "Reviewer A"
python -m aetherscholar reviewer 1 "Reviewer B"
python -m aetherscholar reviewer 1 "Adjudicator"
python -m aetherscholar vote 1 WORK_ID "Reviewer A" abstract include "Relevant"
python -m aetherscholar vote 1 WORK_ID "Reviewer B" abstract include "Relevant"
python -m aetherscholar adjudicate 1 WORK_ID abstract include "Adjudicator" "Meets criteria"
python -m aetherscholar vote 1 WORK_ID "Reviewer A" fulltext include "Source reviewed"
python -m aetherscholar vote 1 WORK_ID "Reviewer B" fulltext include "Source reviewed"
python -m aetherscholar adjudicate 1 WORK_ID fulltext include "Adjudicator" "Meets criteria"
python -m aetherscholar flow 1
```

The full-text stage requires stored source text. Flow statistics distinguish discovered records, unique work IDs, duplicate records, additional candidates and stage outcomes. These are PRISMA-oriented counts, not a certified PRISMA report or unique-study count.

### 4. Link evidence and record extraction

```bash
python -m aetherscholar claim 1 "A specific, reviewable claim"
python -m aetherscholar quote CLAIM_ID DOCUMENT_ID "Exact unique source passage" supports
python -m aetherscholar evidence CLAIM_ID DOCUMENT_ID 0 42 contradicts
python -m aetherscholar report 1
```

Use a passage that actually exists in the stored text. The offsets above are illustrative; replace them with valid zero-based Python Unicode code-point offsets, using an exclusive end. The `quote` command rejects ambiguous repeated passages; use `evidence` to disambiguate by offsets.

Custom extraction fields and risk-of-bias annotations:

```bash
python -m aetherscholar field 1 "Sample size" "Number of participants reported"
python -m aetherscholar extract 1 WORK_ID "Sample size" "20" DOCUMENT_ID START END
python -m aetherscholar bias 1 WORK_ID "Selection" unclear "Insufficient information"
```

All stances and judgments are human-entered. AetherScholar preserves provenance and review history, but does not automatically establish truth, effect sizes or a validated risk-of-bias score.

## Scholarly intelligence

Three commands run without a model:

```bash
python -m aetherscholar plan 1
python -m aetherscholar retrieve 1 "immune response"
python -m aetherscholar synthesize 1
```

- **Planning:** a structured research checklist and existing user-authored claims.
- **Retrieval:** lexical BM25, term coverage and metadata rank fusion with exact passages. Included sources are the default scope; pending/all scopes are exploratory.
- **Synthesis:** a deterministic claim-level dossier with supporting, contradicting and contextual works; distinct work IDs are not necessarily independent studies.

Retrieval is bounded and does not use embeddings or semantic entailment. Passage scanning is limited to the first 200,000 Unicode code points of each selected document and truncation is disclosed in the results.

### Optional AI orchestration

```mermaid
flowchart TD
    DB[("Current research context")] --> A["Integrity audit + read snapshot"]
    A --> B["Eligible claim-linked evidence"]
    B --> C["Optional local draft model"]
    C --> D{"Claim-scoped citations valid?<br/>Opposing evidence retained?"}
    D -->|"No"| R["Reject draft"]
    D -->|"Yes"| E["Optional local critic"]
    E --> F["Recheck exact current evidence context"]
    F --> G{"Fresh and structurally valid?"}
    G -->|"No"| R
    G -->|"Yes"| H["Unverified JSON research bundle"]
    H --> I["Human scholarly assessment"]

    classDef engine fill:#d9f3ed,stroke:#16836c,color:#103b34
    classDef model fill:#ede9fe,stroke:#7c3aed,color:#312e81
    classDef stop fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    classDef human fill:#fef3c7,stroke:#b7791f,color:#422006
    class A,B,D,F,G,H engine
    class C,E model
    class R stop
    class I human
```

Install Ollama separately and select models that are already available on that machine.

```bash
python -m aetherscholar research-run 1 --model YOUR_LOCAL_MODEL --critic YOUR_SECOND_MODEL --output draft.json
python -m aetherscholar validate-draft 1 draft.json
```

The critic is optional. The model pipeline is bounded to one draft call and at most one critique call through the loopback Ollama endpoint. Its bundle contains the exact context and prompt fingerprints; subsequent validation rejects stale contexts, structurally invalid citations and invalid bundle status.

**A valid citation reference does not mean the model's prose is scientifically correct.** No model-generated claim, vote or evidence record is automatically written into the authoritative database. Live model quality has not been independently evaluated.

For the simpler suggestion interface, use `packet` and `suggest --model MODEL`.

## Research Studio

```bash
python -m aetherscholar studio --port 8765
```

Open the loopback address in a browser. The interface uses server-rendered HTML with no external JavaScript framework. The following diagram is a functional navigation map, not a screenshot.

```mermaid
flowchart TD
    HOME["Research Studio<br/>Projects & library"] --> LIB["Library search<br/>Manual metadata · project assignment"]
    HOME --> PR["Research project<br/>Question & inclusion criteria"]
    PR --> DISC["Provider discovery"]
    PR --> QUEUE["Candidate queue"]
    PR --> FLOW["Review flow statistics"]
    PR --> CLAIMS["Claims & evidence"]
    PR --> INTEL["Intelligence view"]
    PR --> EXP["JSON export"]
    QUEUE --> WORK["Work details"]
    WORK --> VOTES["Votes & adjudication"]
    WORK --> DOCS["Source documents"]
    WORK --> BIAS["Bias & extraction"]
    DOCS --> QUOTE["Exact quotation linking"]
    INTEL --> RET["Included passage retrieval"]
    INTEL --> SYN["Evidence dossier"]

    classDef ui fill:#d9f3ed,stroke:#16836c,color:#103b34
    class HOME,PR,WORK,INTEL ui
```

For read-only inspection, use `python -m aetherscholar serve` instead. Do not expose either HTTP server via a public tunnel, port forwarding or reverse proxy. The studio is designed for a trusted single-user workstation, not a shared authenticated web service.

## Export and data recovery

### Research exports

```bash
python -m aetherscholar export 1 review.json
python -m aetherscholar export 1 review.bib --format bibtex
python -m aetherscholar export 1 review.ris --format ris
```

JSON includes the project, works, source text, search provenance, review history, acquisitions, claims and evidence. BibTeX and RIS contain the project's candidate works, including excluded ones. Use JSON for screening status and source provenance. Export does not overwrite existing files. JSON export is not the full-database restoration format.

### Verified backup and restore

```mermaid
flowchart LR
    LIVE[("Active library<br/>SQLite + WAL")] --> SNAP["Online SQLite snapshot"]
    SNAP --> TEMP["Private temporary copy"]
    TEMP --> AUDIT{"Schema, content,<br/>relations & FTS valid?"}
    AUDIT -->|"Yes"| SAVE[("New backup<br/>SHA-256")]
    AUDIT -->|"No"| FAIL["Reject; no publication"]
    SAVE --> CHECK["Verify optional expected hash"]
    CHECK --> RESTORE["Revalidate standalone copy"]
    RESTORE --> REC[("New restored library")]
    REC --> HUMAN["Inspect before switching"]

    classDef secure fill:#d9f3ed,stroke:#16836c,color:#103b34
    classDef rejected fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    class LIVE,SAVE,REC secure
    class FAIL rejected
```

```bash
python -m aetherscholar --db library.sqlite backup library-backup.sqlite
python -m aetherscholar restore library-backup.sqlite recovered.sqlite
python -m aetherscholar --db recovered.sqlite audit
```

Use `--sha256 HASH` on restore to check against a previously recorded backup digest. Recovery accepts trusted standalone schema-v3 backups, verifies integrity and refuses existing destination files or journal sidecars. Publication requires same-directory hard-link support. It is not in-place repair. Keep independent backup copies and your original book files.

Before upgrading an older trusted database, make a consistent SQLite backup using an appropriate SQLite tool. Do not copy just the main file of an active WAL database. The current schema is **v3**; upgrade migrations are transactional, and downgrade is not supported.

## Measured performance

The following measurements are from the actual [v1.0 release qualification run](https://github.com/SaridakisStamatisChristos/Aetherscholar-/actions/runs/46988177907), not projected performance.

| Metric | Recorded result |
| --- | ---: |
| Synthetic works | 10,000 |
| Synthetic documents | 10,000 |
| Batched database ingestion | **0.978 s** |
| Median FTS search (7 samples) | **0.602 ms** |
| Maximum FTS search (7 samples) | 1.165 ms |
| Bounded intelligence retrieval, including audit | 144.76 ms |
| Complete integrity audit | 132.35 ms |
| Verified database backup | 278.14 ms |
| SQLite database file | 18,296,832 bytes (18.30 MB) |
| Expected keyword matches | 100 |

```mermaid
xychart-beta
    title "Recorded operation latency (milliseconds)"
    x-axis ["FTS median", "FTS max", "Audit", "Retrieval + audit", "Backup"]
    y-axis "ms" 0 --> 300
    bar [0.602, 1.165, 132.35, 144.76, 278.14]
```

**Environment:** GitHub Actions Linux x86-64 Azure runner; Python 3.12.16; SQLite 3.46.1. Artifact: `release-qualification`, ID `15662203259`. Archive SHA-256:

```text
b76d04689582c2a94af39272f7044fc9f72c7e9fb085d6d95d7ca5dad6aa6a77
```

The benchmark uses synthetic short documents and batched insertion into the database, not EPUB/PDF parsing or 10,000 full-length books. These timings do not establish Raspberry Pi performance, real-corpus retrieval quality or superiority over other search engines. Artifact retention is governed by GitHub Actions.

Reproduce on your own hardware:

```bash
python -m aetherscholar benchmark --works 10000 --queries 7
```

The synthetic case study separately checked five discovered records, four unique works, two included, one excluded and one pending candidate, conflicting annotated evidence, and exact equality of the project export after restoration.

## Command reference

All commands accept the global `--db PATH` before the subcommand. Run `python -m aetherscholar COMMAND --help` for the precise argument definitions.

| Category | Command | Purpose |
| --- | --- | --- |
| Setup | `init` | Initialize a local library |
| Setup | `doctor` | Check Python, SQLite, FTS5 and optional PDF availability |
| Projects | `project` | Create a research project |
| Library | `add` | Add manual scholarly metadata |
| Library | `import` | Import a JSON array of works |
| Library | `ingest-directory` | Recursively import supported book/document files |
| Discovery | `discover` | Single-page metadata discovery |
| Discovery | `discover-pages` | Bounded multi-page discovery |
| Discovery | `graph` | Citation graph from provider observations |
| Full text | `acquire` | Acquire supported licensed Europe PMC JATS |
| Full text | `document` | Import one source file for a work |
| Full text | `documents` | List a work's stored documents |
| Full text | `text` | Read a stored source |
| Search | `search` | Search metadata |
| Search | `search-text` | Search source text |
| Review | `candidate` | Assign a work to a project |
| Review | `screen` | Legacy direct screening |
| Review | `reviewer` | Register a self-reported reviewer label |
| Review | `vote` | Record an abstract or full-text vote |
| Review | `adjudicate` | Resolve a structured review stage |
| Review | `flow` | Report PRISMA-oriented local flow counts |
| Extraction | `field` | Define a custom extraction field |
| Extraction | `extract` | Save an extracted value with exact source span |
| Extraction | `bias` | Record a custom bias judgment |
| Evidence | `claim` | Add a user-authored claim |
| Evidence | `evidence` | Link evidence using exact offsets |
| Evidence | `quote` | Link a unique exact quotation |
| Intelligence | `plan` | Generate a deterministic planning scaffold |
| Intelligence | `retrieve` | Retrieve ranked exact passages |
| Intelligence | `synthesize` | Generate an evidence dossier |
| Intelligence | `packet` | Prepare a bounded model evidence packet |
| Intelligence | `suggest` | Request optional local model suggestions |
| Intelligence | `research-run` | Optional local draft and critic pipeline |
| Intelligence | `validate-draft` | Validate bundle citations and current context |
| Reporting | `report` | Show project, claims and review history |
| Reporting | `export` | Export JSON, BibTeX or RIS |
| Interface | `studio` | Launch editable local Research Studio |
| Interface | `serve` | Launch read-only dashboard |
| Recovery | `audit` | Check data integrity and provenance |
| Recovery | `backup` | Create a new verified SQLite snapshot |
| Recovery | `restore` | Validate and restore to a new file |
| Qualification | `case-study` | Run isolated synthetic review and recovery |
| Qualification | `benchmark` | Measure synthetic corpus ingestion/search/audit/backup |
| Qualification | `live-smoke` | Explicit public metadata service probe |

## Repository map

```text
Aetherscholar-/
├── aetherscholar/
│   ├── model.py           Canonical identity and content hashes
│   ├── store.py           SQLite schema, transactions, audit and export
│   ├── providers.py       Scholarly metadata adapters
│   ├── literature.py      Pagination and citation graph
│   ├── fulltext.py        Licensed acquisition and FTS
│   ├── exports.py         File import, BibTeX and RIS
│   ├── corpus.py          Bulk book and document ingestion
│   ├── epub.py            Conservative EPUB spine extraction
│   ├── review.py          Screening, adjudication and extraction
│   ├── intelligence.py    Planning, retrieval, evidence dossiers
│   ├── assistant.py       Basic optional model suggestions
│   ├── orchestration.py   Local draft/critic orchestration
│   ├── recovery.py        Verified backup and restore
│   ├── qualification.py   Diagnostics, case study and benchmark
│   ├── dashboard.py       Read-only browser interface
│   ├── studio.py          Editable browser workspace
│   └── cli.py             Public command interface
├── tests/                 Regression and adversarial tests
├── examples/              Fictional demonstration records
├── docs/                  Architecture, campaigns and operations
├── .github/workflows/     CI and opt-in live qualification
├── install.sh             Unix installation
├── install.ps1            Windows installation
└── pyproject.toml         Packaging and optional dependencies
```

## Release evidence

Version 1.0.0 is merged into main. All ten planned implementation campaigns have passed their declared CI gates. The final candidate's exact revision `e04de512523f0d8a7fa70d3081171503af470bf7` passed the following [qualification workflow](https://github.com/SaridakisStamatisChristos/Aetherscholar-/actions/runs/46988177907):

| Environment | Python 3.11 | Python 3.13 |
| --- | --- | --- |
| Ubuntu | PASS + installer | PASS |
| Windows | PASS + installer | PASS |
| macOS | PASS + installer | PASS |

A separate Linux Python 3.12 job built the wheel, installed it in an isolated virtual environment, ran installed CLI diagnostics, executed the synthetic review/recovery and recorded the 10,000-document benchmark.

```mermaid
flowchart LR
    A["A–C<br/>Identity · discovery · evidence"] --> D["D–F<br/>CLI · dashboard · assurance"]
    D --> G["G<br/>Literature expansion"]
    G --> H["H<br/>Research Studio"]
    H --> I["I<br/>Scholarly intelligence"]
    I --> J["J<br/>Recovery · packaging · qualification"]
    J --> V["v1.0.0<br/>Merged"]

    classDef done fill:#d9f3ed,stroke:#16836c,color:#103b34
    class A,D,G,H,I,J,V done
```

To run the verification suite locally:

```bash
python -m compileall -q aetherscholar tests
python -m unittest discover -s tests -v
python -m aetherscholar doctor
python -m aetherscholar case-study
python -m aetherscholar benchmark --works 10000 --queries 7
```

An explicit `python -m aetherscholar live-smoke` contacts public metadata services with a fixed public query, without sending personal library contents. Live provider availability is a separate qualification gate.

**Qualification scope:** verified for declared CI targets. No public release tag or independent security/scientific certification is implied.

## Security, privacy and limitations

AetherScholar's boundary is the trusted single-user local workstation.

- The core and deterministic analysis run offline. External literature requests and model drafting are explicit.
- The interactive server binds to loopback and checks Host, Origin and per-process form tokens for writes. Untrusted text is escaped and restrictive browser headers are used.
- Recovery refuses overwrites and checks schema, source hashes, relational integrity and FTS consistency.
- Hashes are not signatures. A malicious writer with full filesystem access can alter data and recompute hashes.
- Local source text, backups, exports and model bundles may contain sensitive or copyrighted material. Do not redistribute without authority.
- No authenticated collaboration, validated clinical bias instruments, OCR, DRM support, vector embeddings or automatic scientific truth certification.
- Real-world retrieval quality, independent scholarly assessment, accessibility/usability, security penetration testing, live API compatibility and target mini-PC/Raspberry Pi performance require additional evaluation.

## Documentation

| Document | Purpose |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Data contracts and implementation structure |
| [Roadmap](docs/ROADMAP.md) | Campaign history and outstanding qualification |
| [Campaign G](docs/CAMPAIGN_G.md) | Literature expansion and licensed source acquisition |
| [Campaign H](docs/CAMPAIGN_H.md) | Review workflow and Research Studio |
| [Campaign I](docs/CAMPAIGN_I.md) | Evidence-constrained intelligence |
| [Campaign J](docs/CAMPAIGN_J.md) | Release assurance and recovery |
| [Operations](docs/OPERATIONS.md) | Installation, local operation, backup and incident response |
| [CI workflow](.github/workflows/ci.yml) | Cross-platform test and packaging gates |

---

<div align="center">

**AetherScholar**

*Keep the library local. Keep the sources traceable. Keep judgment human.*

</div>
