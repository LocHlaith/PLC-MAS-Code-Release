# Search and verification log

## Scope and date

The collection was assembled on **28 October 2026** using targeted web searches, citation snowballing, known foundational works, and direct verification against primary bibliographic sources. It is a curated research map rather than an exhaustive systematic review. Search rankings are not retained as evidence of scientific quality.

The target topics were PLC/ST generation, agents, multi-agent systems, execution harnesses, retrieval, code evaluation, formal verification, and practical local reference management. Course requirements and dataset examples were consulted only to orient relevance toward PLC programming and CODESYS ST. No system implementation or experiment was part of this collection.

## Search routes

The following are representative queries and routes used during collection. Foundational seeds were also verified directly; not every record was discovered through a new keyword search.

| Route | Queries or approach | Selection outcome |
| --- | --- | --- |
| PLC generation | `PLC structured text large language models code generation benchmark agents arxiv`; `PLC multi agent LLM generation verification AutoPLC PLCGen` | Direct generation, retrieval, compilation feedback, and agent studies |
| Recent PLC work | `PLC code generation LLM 2026 benchmark ST arxiv`; `programmable logic controller LLM survey 2025 2026` | Recent work including scan-aware and closed-loop evaluation |
| Direct follow-up | Exact titles/identifiers for LLM4PLC, Agents4PLC, AutoPLC, SemaPLC, and Spec2Control | Title/identifier reconciliation and publication/preprint merges |
| PLC retrieval | Control-code retrieval and Koziolek-related author searches | Proprietary library and function-block retrieval studies |
| Agent methods | Known ReAct, Reflexion, Toolformer, planning, and memory works followed to primary arXiv records | Reasoning, tools, planning, and context coverage |
| Multi-agent systems | Collaboration surveys, software agents, debate, and failure-analysis queries | Frameworks, communication, workflow search, and limitations |
| Harnesses | Coding-agent interfaces; harness anatomy, effects, testing, and long-context evidence management | Runtime research and recent preprints |
| Code evaluation | HumanEval, MBPP, SWE-bench, EvalPlus, LiveCodeBench, CodeT, and related primary records | Functional assessment, test adequacy, contamination, and repair |
| Formal verification | `PLC formal verification survey PLCverif`; exact K-ST and FRET/PLC searches | Semantics, requirement formalization, model checking, and tools |
| Industrial foundations | PROSA, ADACOR, Contract Net, and manufacturing-agent reviews | Earlier MAS concepts and industrial context |
| OpenAI practice | Official-domain searches for Codex project context, documentation MCP, file search, retrieval, and citations | Official workflow and retrieval documentation |
| Community management | Zotero collections/tags/export; Better BibTeX keys and automatic export | Local organization and stable citation practices |
| Platform sources | Official IEC and CODESYS pages; PLCverif, RuSTy, and Beremiz maintainer documentation | Version, language, compiler, and execution context |
| Language cross-check | Chinese-language searches combining PLC, large language models, code generation, and papers | Translations, duplicate reporting, and patents were not counted as additional papers |

Publisher pages, arXiv, author institutions, official project repositories, and official documentation were preferred over secondary articles. Search-engine excerpts were used when a primary publisher page was blocked, and that reading status is explicit.

## Inclusion and counting

Included scholarly works have a direct connection to at least one target topic and a resolvable primary identifier or bibliographic record. The collection includes journal articles, conference/workshop papers, and research preprints. The count is not a count of peer-reviewed publications only.

Excluded from the scholarly count are standards, API documentation, software READMEs, general product pages, translated reposts, patents, and duplicate versions of the same work. The initial collection retained 22 documentation and standards entries for interpretation and local management. The writing and workflow review below added nine technical resources.

The normalized result is 90 distinct scholarly works: 27 use registered publication metadata and 63 use arXiv citations. Formal publication status was not exhaustively reconciled for the latter 63. Primary metadata caches contain 72 arXiv records, 26 Crossref records, and one DataCite record. Nine publication/preprint overlaps are merged, yielding 90 works rather than 99 records.

## Identifier and version corrections

| Issue found during curation | Resolution |
| --- | --- |
| An initial multi-agent candidate identifier, `2305.11792`, resolved to Cue-CoT rather than the intended ensemble paper | Removed the mismatched candidate; verified `more_agents` against arXiv `2402.05120` |
| A guessed nuXmv chapter DOI ending in `_26` resolved to a different chapter | Removed it and verified `10.1007/978-3-319-08867-9_22` against the publisher |
| PLCverif's proceedings DOI returned a Crossref 404 | Verified `10.18429/JACoW-ICALEPCS2015-WEPGF092` through DataCite; a registry-specific 404 is not proof of invalidity |
| A control-code author manuscript contained a placeholder DOI | Used the registered DOI `10.1145/3643795.3648384` for `plc_rag` |
| Contract Net metadata lacked the author's given name | Supplemented Reid G. Smith using the original-paper first-page/abstract evidence |
| The PLC model-checking survey has a 2014 online date and a 2016 volume citation | Preserved source metadata and used 2016 for the volume 15(4) citation with an explicit note |
| A prompting paper has `2025` in its DOI but a 2026 publication record | Used the publication year rather than inferring a year from the DOI string |
| AutoPLC searches returned similarly named unrelated repositories | Used the author repository `cangkui/AutoPLC`; did not substitute a similarly named project |

The following overlaps use one stable work ID: `llm4plc`, `agents4plc`, `graphic_plc`, `ld_to_sfc`, `vendor_aware_plc`, `plant_aware`, `llm_agent_survey`, `alphacode`, and `spec2control`. Publication metadata takes precedence for citation fields; the preprint identifier and consulted version remain attached. Agents4PLC has author-list differences across versions, so its raw source records are retained separately.

Recent 2026 papers were checked against retrieved primary pages and version identifiers, rather than assumed from a model's remembered literature. Versioned arXiv links are retained for evidence. A later version does not automatically inherit the reading status of an earlier version.

## Reading and access boundaries

All 90 works have verified bibliographic metadata. The substantive reading depth is more limited and is recorded separately:

| Reading depth | Scholarly works | Meaning |
| --- | ---: | --- |
| Selected sections read | 3 | Agents4PLC methods, SemaPLC methods/evaluation and selected earlier results/limitations, CycleBench data/method material |
| Repository README read | 1 | AutoPLC author README; no full code audit or execution |
| Abstract screened | 82 | Primary abstract or publisher-deposited abstract, without claiming full-paper reading |
| Publisher-indexed excerpt | 3 | PROSA, ADACOR, and the industrial prompting paper |
| Metadata verified only | 1 | The foundational temporal-logic paper |

Direct ScienceDirect access returned HTTP 403 for some historical manufacturing records; publisher-indexed summaries were retained instead. A direct MPC-Coder page request returned HTTP 429; publisher-indexed information and a Crossref abstract supplied the available evidence. K-ST was checked through an author-institution publication record. Springer public abstracts supplied several formal-methods entries.

The IEC 2013 and 2025 entries were checked through public product descriptions only. No paid standard was obtained. Technical documentation was consulted as live web content on the snapshot date; mutable pages are not immutable software-version specifications.

No complete paper archive, experimental reproduction, or quantitative meta-analysis is claimed. Concise annotations are original summaries and project interpretations. Cached files retain bibliographic facts and response/abstract fingerprints without redistributing full abstracts or full texts. Fingerprints alone do not enable reconstruction of the original responses.

## Compiler-generation reading on 5 November 2026

Revisited six existing works for the first-submission compilation problem: AutoPLC, PLC RAG, vendor-aware industrial agents, Agents4PLC, LLM4PLC and Self-Refine. Consulted versions and section scopes are recorded in curation and summarized in the review (`review.md#improving-initial-compilation`). AutoPLC's arXiv v2 method extends its earlier README-only reading record. Citation identity and publication metadata remain unchanged.

Targeted searches used `AutoPLC vendor aware Structured Text error knowledge generation arxiv`, CODESYS ST FOR/DIV/MID/ARRAY queries, and `Codex CLI output schema configuration`. The source set adds one official CLI resource and deeper CODESYS documentation evidence. The CODESYS Test Manager expression grammar surfaced in division searches; its infix DIV syntax was excluded because the experiment compiles ST. Native dialect controls establish the installed compiler behavior separately.

Five works moved to selected-section reading, bringing that count to eight; Agents4PLC's existing method reading was refreshed. The earlier reading-depth table describes the original collection. No additional scholarly work was required. The implementation uses a small rule-selected context corpus and preserves the model-call budget; it does not reproduce the papers' complete systems or reported scores.

## Behavior-planning review

On 7 November 2026, the CODESYS failure analysis prompted selected-section reading of Agents4PLC v1, AutoPLC v2, CycleBench v1 and SemaPLC v2. The NASA author manuscript for FRET integration was read through its workflow and case-study sections, raising the selected-section count from eight to nine. The review (`review.md#planning-observable-behavior`) records the mechanisms, limits and local adaptations; the curation records (`sources/curation.json`) retain exact versions and reading scope.

Targeted searches used `Codex CLI exec ephemeral output schema` on official OpenAI domains and the FRET/PLCverif paper title to locate the NASA manuscript. Primary pages were opened for Codex non-interactive execution, structured repair handoffs, CODESYS ANY and variable-length arrays. Four technical-resource records were added, bringing the collection to 90 scholarly works and 36 technical resources. No additional scholarly identity was needed. This reading supports a prospective behavior-planning design; no paper's experiment or aggregate score was reproduced.

## Local verification

The offline tool (`tools/library.py`) rebuilds all views from the input records and checks consistency, uniqueness, provenance, local links, required annotations, and counts. The workflow (`workflow.md`) documents the exact commands. URL validation in that tool checks syntax only; it does not make a live availability claim.

Before a future experimental claim is based on a paper, deepen the relevant reading, record the exact sections and version, and inspect its task definition, model, platform, budget, and evaluation oracle. That targeted follow-up is more useful than automatically repeating this entire search.

## Writing and workflow review

On 28 October 2026, a targeted documentation review covered direct technical prose, section headings, academic claims, project context, code review, and English commit messages. It reused the scholarly collection without repeating the literature search.

| Search or reading route | Sources and use |
| --- | --- |
| `Codex prompting concise prose instructions`; `Codex workflows git commits review`, restricted to official OpenAI sites | OpenAI prompt engineering, prompting, development workflows, code review, and worktrees; concrete instructions and evidence-based iteration |
| Google developer documentation style guide | Heading wording and hierarchy; direct prose and tone |
| MIT EECS Communication Lab paper planning and results guides | Audience, claims, evidence, outlines, and reporting observations |
| Pro Git, Contributing to a Project, Commit Guidelines | Coherent changesets, imperative English subjects, rationale, and diff review |

The relevant primary pages were opened and read. OpenAI's Markdown endpoints supplied readable page content where the web reader rejected the Markdown content type. A candidate MIT page at `/be/commkit/scientific-claim/` was inaccessible; the accessible EECS planning and results pages supplied the academic-writing guidance. The older OpenAI execution-plan recipe was inspected as historical context; the maintenance conventions use the current development-workflow guidance.

Nine new entries in documents.json (`sources/documents.json`) record the URLs, access dates, and sections consulted. The existing `openai_context` entry covers the development-workflow recipe. The library now contains 90 scholarly works and 31 technical resources. WRITING_STYLE.md (`../WRITING_STYLE.md`) and CONTRIBUTING.md (`../CONTRIBUTING.md`) distinguish source guidance from project conventions.

The editorial review also found a link to an absent PDF review-image directory. The preprocessing notes now identify the retained reconciliation evidence and the unavailable images separately. The dataset generator was adjusted to end the curation report with one newline; task contracts were preserved.

## Clarification methods, 7 November 2026

Targeted searches for requirement clarification in code generation located ClarifyGPT (arXiv:2310.10996v1), ClarifyCoder under its revised title (arXiv:2504.16331v2), and ClarifyCodeBench (arXiv:2607.00711v2). Read the primary HTML sections recorded in curation, retrieved landing-page metadata with the existing tool, and added three distinct scholarly records. No experiments from those papers were reproduced. The ClarifyGPT entry identifies the inspected preprint; its later ACM version was not used for method claims. Fixed answer clauses, information-source restrictions and deterministic routing are project choices rather than direct reproductions of these methods.

## Terminology and figure review, 10 November 2026

This review extends WRITING_STYLE.md (`../WRITING_STYLE.md`) and defines MAPING_STYLE.md (`../MAPING_STYLE.md`). It uses the retained baseline, compiler-context, intent, and formal-agent closeouts to distinguish planned configurations from reported outcomes. No new generation, compilation, simulation, or formal-checking experiment was run for this documentation work.

| Search or reading route | Consulted material and use |
| --- | --- |
| `evaluation best practices agents trace grading`; `prompt engineering instructions examples context`, restricted to official OpenAI documentation | Opened prompt engineering, evaluation best practices, and trace grading. Used their instructions/examples and task-specific/process-check concepts, without treating them as academic graphics standards. |
| Existing PLC/agent reference library and primary method pages | Revisited Agents4PLC v1 section III, HumanEval section 2.1/Figure 3, and PLCverif source and verification-case documentation. Clarified roles, sample-based metrics, input languages, and proof scope. |
| NIST engineering-statistics handbook; `experimental arm` | Opened design, variables/levels, full factorial, and proportion-interval pages; opened the NCATS glossary for an established use of arm. Condition is the local preferred label. |
| `Rougier Droettboom Bourne ten simple rules better figures`; `Nature research figure guide`; `Okabe Ito color universal design` | Read selected Rules 2-7 of Rougier et al., Nature artwork guidance, and Okabe-Ito drawing, redundant-coding, palette, and color-selection sections. Exact style settings remain project choices. |
| `Crameri Shephard Heron misuse colour science` | Consulted the publisher-indexed abstract and verified DOI metadata. Direct Nature HTML/PDF access failed at a cookie redirect; PMC and the author-linked rdcu route returned browser challenges. Full text was not read. |
| Matplotlib primary documentation | Opened constrained-layout and colormap guidance for aligned axes, shared colorbars, lightness ordering, and correct categorical/continuous encodings. |
| SciPy and statsmodels primary documentation | Read paired bootstrap, interval methods, degenerate-distribution handling, exact McNemar calculation, and Holm adjustment. These describe methods; applicability remains conditional on the experiment's units and dependence. |

Added two scholarly identities (`better_figures`, `colour_misuse`) through verified Crossref metadata, with a reporting/visualization category, and twelve technical resources through the existing document records. HumanEval moved from abstract screening to selected-section reading; Agents4PLC and PLCverif received additional targeted reading notes. The resulting library contains 95 scholarly works and 48 technical resources. The original search tables above retain their historical scope.

The writing guide distinguishes established terms, overloaded engineering vocabulary, and unsupported claims; it does not label an unfamiliar word a hallucination merely because it is unfamiliar. The figure plan specifies local style choices, canonical data sources, denominators, paired comparisons, and conditional analyses. No figure, statistical interval, hypothesis test, accessibility preview, or newly corrected experimental score is claimed as produced by this review.

Validation passed for the reference-library rebuild, `library.py validate`, and `library.py build --check`. Local checks also passed for document links and anchors, heading hierarchy, code fences, UTF-8 text, the 12 main and 18 supplementary figure IDs, and removal of the four obsolete plot links and files. `git diff --check` reported no whitespace errors.
