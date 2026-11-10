# Literature workflow

Use the local library to find sources, preserve citation identity, and record deeper reading. The offline tools require Python 3.10 or later and no third-party packages. Run the commands below from the repository root.

## Find a source

```powershell
py -3 references/tools/library.py search "verification" --category PLC
py -3 references/tools/library.py search --tag scan-cycle
py -3 references/tools/library.py search --category MAS --priority P0
py -3 references/tools/library.py show agents4plc
py -3 references/tools/library.py stats
```

Search matches all query terms, case-insensitively, across record text. Category, priority, and exact tag filters can be combined; `--limit` controls the number displayed. Start with three to six relevant records, then read their evidence scope and limitations. Open the primary source for exact definitions, numeric claims, or quotations.

## Cite a source

Stable IDs such as `agents4plc` and `cyclebench` are the citation keys. A preprint and its published version normally share one identity; metadata changes retain the key and version provenance.

For a LaTeX document built from the repository root:

```tex
\usepackage[backend=biber,style=numeric]{biblatex}
\addbibresource{references/references.bib}
% In the document:
\cite{agents4plc,cyclebench}
\printbibliography
```

The export uses BibLaTeX fields and Biber. For Pandoc, use `[@agents4plc; @cyclebench]` with `--citeproc --bibliography=references/references.csl.json`. Both exports include scholarly and technical records. Select references by their relevance to the claim; filter by `kind` when a scholarly-only list is needed. Document compilation requires the corresponding external tools.

## Edit and rebuild

| Input | What belongs there |
| --- | --- |
| arXiv seeds (`sources/arxiv-seeds.json`), DOI seeds (`sources/doi-seeds.json`) | Verified identifiers and categories for metadata retrieval |
| arXiv (`sources/arxiv-metadata.json`), Crossref (`sources/crossref-metadata.json`), DataCite (`sources/datacite-metadata.json`) metadata | Bibliographic facts and response fingerprints |
| Annotations (`sources/annotations.json`) | Contribution, relevance, limitations, priority, and tags |
| Curation (`sources/curation.json`) | Version merges, corrected fields, reading depth, and supporting evidence |
| Documents (`sources/documents.json`) | Standards and technical resources, counted separately from research papers |

Edit these inputs, then regenerate library.json (`library.json`), catalog.md (`catalog.md`), references.bib (`references.bib`), and references.csl.json (`references.csl.json`):

```powershell
py -3 references/tools/library.py build
py -3 references/tools/library.py validate
py -3 references/tools/library.py build --check
```

Validation checks record identity, required fields, provenance, generated views, local links, and English prose. Remote URL checks cover syntax; source reading establishes whether a cited claim is supported. A response fingerprint identifies retrieved bytes but cannot reconstruct them.

Record deeper reading in the relevant annotation or curation entry: exact version and sections, supported claim, method and assumptions, project interpretation, unresolved issue, and reading date. Upgrade `reading_level` only to match the evidence actually consulted.

## Refresh metadata

Refresh for a missing topic, a material source revision, a bibliographic correction, or a changing software interface. Routine reuse stays offline.

```powershell
# Fetch missing metadata for listed seeds.
py -3 references/tools/fetch_metadata.py
py -3 references/tools/fetch_crossref.py

# Deliberately refresh one arXiv record.
py -3 references/tools/fetch_metadata.py --refresh --ids semaplc
```

These commands access the network. Compare identifiers, author order, title, year, and version before rebuilding. Update reading evidence separately from fetched metadata. The DataCite record currently requires manual refresh through its recorded API endpoint. Record a changed collection date in curation and snapshot documentation when appropriate.

## Reference managers and retrieval

Zotero can provide a graphical interface using [collections and tags](https://www.zotero.org/support/collections_and_tags). Better BibTeX supports [stable citation keys](https://retorque.re/zotero-better-bibtex/citing/) and [automatic exports](https://retorque.re/zotero-better-bibtex/exporting/auto/). Preserve the existing keys, export to a separate file for review, and keep the actual Zotero library backed up: [bibliography export is not a full backup](https://www.zotero.org/support/kb/exporting). This repository currently uses the Python workflow.

For hosted retrieval, retain a mapping from uploaded files to stable IDs, source versions, and evidence scope. The existing records for OpenAI file search (`catalog.md#openai_file_search`), retrieval (`catalog.md#openai_retrieval`), and structured outputs (`catalog.md#openai_structured`) provide starting points. The local JSON and Markdown files remain the bibliography's source of record.

Project-wide validation and Git history conventions are in CONTRIBUTING.md (`../CONTRIBUTING.md`).
