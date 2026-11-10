# PLC-MAS literature library

The library covers PLC programming with language models, agents, multi-agent systems, execution harnesses, retrieval, evaluation, formal verification, and scientific reporting. The collection contains **95 distinct scholarly works** and **48 technical resources**, including writing, visualization, statistical methods, and project-maintenance guidance. The original snapshot was assembled on 28 October 2026; targeted compiler-generation reading was added on 5 November, behavior-planning and clarification reading on 7 November, and terminology/figure guidance on 10 November 2026. Preprints and publications of the same work share one record.

## Read and search

| File | Contents |
| --- | --- |
| Research review (`review.md`) | Research findings, design questions, and a reading route for PLC code generation |
| Annotated catalog (`catalog.md`) | All 143 records with contribution, project relevance, limitations, reading depth, and source links |
| Library workflow (`workflow.md`) | Offline search, citations, source ownership, and updates |
| Search log (`search-log.md`) | Search routes, selection, identifier corrections, and access limitations |
| JSON library (`library.json`) | Normalized records with stable IDs and provenance |
| BibLaTeX (`references.bib`) and CSL JSON (`references.csl.json`) | Citation exports |

Run from the repository root with Python 3.10 or later:

```powershell
py -3 references/tools/library.py search "PLC" --priority P0
py -3 references/tools/library.py show agents4plc
```

A useful first reading sequence is LLM4PLC (`catalog.md#llm4plc`), Agents4PLC (`catalog.md#agents4plc`), and AutoPLC (`catalog.md#autoplc`) for generation methods; SemaPLC (`catalog.md#semaplc`) and CycleBench (`catalog.md#cyclebench`) for behavioral assessment; then Agentless (`catalog.md#agentless`), multi-agent failures (`catalog.md#mas_failures`), and PLCverif (`catalog.md#plcverif_paper`) for comparison and verification questions. P0, P1, and P2 indicate project relevance.

## Coverage and reading depth

| Category | Scholarly works |
| --- | ---: |
| PLC generation | 17 |
| Agent reasoning, tools, and memory | 16 |
| Multi-agent collaboration | 13 |
| Harnesses and execution environments | 8 |
| Code generation, repair, and evaluation | 18 |
| Retrieval and repository context | 7 |
| Agent and manufacturing foundations | 5 |
| Formal methods | 9 |
| Scientific reporting and visualization | 2 |
| Total | 95 |

Of these works, 29 use registered publication metadata and 66 use arXiv citations. Publication status for the latter group was not exhaustively reconciled. Current reading depth comprises 76 abstract screenings, 14 selected-section readings, four publisher-indexed excerpts, and one metadata-only record. The search log (`search-log.md`) records the details; the IEC entries cover public product descriptions. Published experiments were not reproduced in this collection.

Use the local records for routine work and revisit a primary source when a claim needs deeper reading or updated information. WRITING_STYLE.md (`../WRITING_STYLE.md`) defines how to report that evidence; MAPING_STYLE.md (`../MAPING_STYLE.md`) defines figure design and statistical displays.
