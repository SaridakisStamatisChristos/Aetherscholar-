# Campaign G — literature expansion

The v0.2 candidate adds bounded page discovery across existing providers plus Europe PMC, exact local document search, provider-reported citation edges with unresolved targets, and explicit open-access JATS acquisition.

The search scheduler is sequential and bounded (at most ten pages of up to 100 results per provider). It waits between pages within one command; it does not coordinate rate limits across multiple processes or implement background retries. Each page is independently transactional; earlier successful pages survive later failures. Europe PMC uses cursor pagination; Crossref uses bounded offset, arXiv start, OpenAlex numbered pages. Provider result sets can change between requests; no exhaustive completeness claim is made.

Open-access acquisition is restricted to matched Europe PMC metadata and explicit article-level CC-BY-4.0 or CC0-1.0 URL in JATS. Mismatched identities, absent licenses, ambiguous licenses, DTD/entity declarations and unsupported licenses are rejected. Raw bytes, source URI, metadata snapshot ID, acquisition time and exact derived paragraph locators are retained. The importer deliberately excludes tables and captions; it cannot establish rights of third-party embedded content. No arbitrary remote URLs or full-text paywall bypass.

Citation graphs are derived only from provider-reported Crossref DOI references and OpenAlex work IDs; unresolved edges remain visible. A graph is not a claim about citation completeness or semantic support.

References: https://europepmc.org/RestfulWebService ; https://www.crossref.org/documentation/retrieve-metadata/rest-api/ ; https://help.openalex.org/api/paging/ ; https://info.arxiv.org/help/api/user-manual.html

Deferred: exact live API compatibility, PubMed-native adapter, manual alias reconciliation, rate budget across processes, full project restore/import, richer citation graph UI. These require follow-up gates and are not represented as delivered.
