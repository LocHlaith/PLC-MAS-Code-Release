# Source register and attribution

## Pinned benchmark pool

The four JSONL files under `autoplc/` were downloaded from the public [AutoPLC author repository](https://github.com/cangkui/AutoPLC) at commit `be641cad8d3f8780497e0b540787b322d7b9ce53` on 28 October 2026. The repository identifies these four benchmark subsets in its README. Each curated task points to exact one-based JSONL line numbers, the upstream record's name and a SHA-256 of the raw record bytes excluding its line terminator. Full-file hashes are in [manifest.json](manifest.json).

| Subset | Snapshot records | Why it was considered | Scope of provenance |
| --- | ---: | --- | --- |
| [OSCAT](autoplc/oscat.jsonl) | 718 | Reusable automation functions, signal conditioning and device-control building blocks | The distributed AutoPLC OSCAT benchmark; not a fresh extraction of the current OSCAT library |
| [LGF](autoplc/lgf.jsonl) | 151 | Structured function-library tasks in numeric, encoding, array and device operations | The distributed AutoPLC LGF benchmark; not a claim of compatibility with a particular Siemens library version |
| [Competition](autoplc/competition.jsonl) | 45 | Complete operational scenarios, operator signals and interfaces | Described by AutoPLC as an industrial code-generation competition dataset; the original competition edition is not established here |
| [Agents4PLC](autoplc/agents4plc.jsonl) | 23 | Published PLC-generation benchmark with Boolean, monitoring and stateful tasks | The copy distributed by AutoPLC; not assumed to contain the complete original verification artifacts |

The benchmarks were selected for PLC relevance, accessible records, and inspectable interfaces. Their common distribution channel and different origins are recorded separately in the table.

Screening covered task names and selected descriptions. Detailed adaptation used **38 distinct source records** for 30 curated tasks. The remaining rows preserve source context and line locations.

## Primary-source context

- [AutoPLC in the literature catalog](../../references/catalog.md#autoplc), together with the [author README](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/README.md), connects the benchmark pool to vendor-aware ST-generation research.
- [Agents4PLC in the catalog](../../references/catalog.md#agents4plc) and its [benchmark-construction section](https://arxiv.org/html/2410.14209v1#S4) describe the original 23-task benchmark. The local records come from AutoPLC's copy, which is the exact adaptation input.
- The [Eclipse OSCAT project](https://eclipse.dev/oscat/) and [legacy archive](https://github.com/eclipse-oscat/oscat-libs-archive) establish the library ecosystem. The archive explicitly distinguishes legacy license terms from the modern project's EPL-2.0 licensing.
- Siemens identifies LGF as its Library of General Functions under [support entry 109479728](https://support.industry.siemens.com/cs/ww/en/view/109479728). The current support page returned an access error during this collection, so it was not used to claim exact current signatures or version details. The pinned AutoPLC records are the inspected task source.

The local `competition` subset is attributed to AutoPLC. Its original competition edition is unconfirmed, so its lineage remains separate from the Siemens Cup materials suggested in the course requirements.

## Adaptation and synthesis

No selected upstream record is used as an unchanged added evaluation prompt. Every added task has a bounded CODESYS-oriented contract, a concrete interface, explicit state or validation behavior, and two illustrative cases. The record's `curation.source_type` distinguishes adaptation from synthesis; `changes` and `review` state what was changed and inspected. All source references remain available in [the review report](../reports/curation_review.md).

The current dataset requires no upstream solution code or runtime library. Upstream snippets and declarations remain only in source snapshots. Source tasks may contain ambiguities or errors; their inclusion in a published benchmark does not make them an unquestionable behavioral oracle. The selected defects and exclusions are documented in [selection_review.md](../reports/selection_review.md).

## Notices and reuse

The AutoPLC repository declares an MIT license, copyright (c) 2025 SKLSDE, Beihang University. The unmodified [LICENSE](autoplc/LICENSE) accompanies its copied benchmark artifacts. This records the distributor's license declaration; it does not establish that every incorporated third-party library text has identical licensing. Preserve attribution and any applicable upstream terms when redistributing these materials. The OSCAT legacy/current distinction must not be collapsed into a blanket EPL-2.0 statement for the snapshot.

The supplied course files have no separately provided redistribution license in this repository. Their presence here is for the course project. No broader license is assigned to them by this dataset preparation. Newly written task contracts are identified as adapted or synthesized and retain their source lineage.

## Source refresh

The dataset tools operate offline. To refresh a source deliberately, obtain the new upstream commit and files, inspect record-name and line changes, update the revision in `tools/dataset.py`, and review affected task contracts. Then rebuild and validate. Do not silently replace source snapshots with branch-head files or change a prompt's meaning while retaining its old fingerprint.
