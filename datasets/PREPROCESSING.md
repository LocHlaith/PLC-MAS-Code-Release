# Dataset preprocessing

## Format decision

The supplied JSON already stores complete English questions in Markdown under the `en` field. It is therefore the preferred structured source for extracting individual prompts. Re-OCR or free-form rewriting would add avoidable errors. The original PDF and JSON remain unchanged in their existing locations.

The official [OpenAI File Search guide](https://developers.openai.com/api/docs/guides/tools-file-search) lists Markdown, JSON, plain text and PDF among supported formats. The [File inputs guide](https://developers.openai.com/api/docs/guides/file-inputs) distinguishes PDF processing, which can include extracted text and page images, from text-document processing. These pages were consulted on 28 October 2026. They establish supported input paths, not a universal ranking of document quality.

For this dataset, UTF-8 Markdown is useful because a complete question and its interface can be read without a PDF parser. JSON preserves stable fields for indexing and validation; JSONL permits streaming one record at a time. JSONL is a local serialization choice, and no assumption is made that every hosted file-search interface accepts the `.jsonl` extension. Use the Markdown or JSON exports with those interfaces unless their supported-file list explicitly permits JSONL.

The representation choice is informed by [AutoPLC's](../references/catalog.md#autoplc) JSONL benchmarks, [Agents4PLC's](../references/catalog.md#agents4plc) use of requirements and interfaces, and the [local literature workflow](../references/workflow.md) for retaining source identity. The supplied-task conversion preserves the evaluation input while making each question directly accessible.

Preprocessing is a representation change for the supplied tasks. It adds no answer, reference implementation or inferred requirement to the model input. When a source includes meaningful diagrams or visual information that plain text cannot preserve, those visuals must remain part of the task. The present supplied question bank was reviewed as prose and interface tables; no control diagram was required to reconstruct the questions.

## Conversion and reconciliation

1. Parse the supplied JSON in original group and item order: 6 easy, 8 medium and 6 hard records.
2. Assign CP-001 through CP-020 in that order. Preserve each `en` string exactly as the prompt and as the individual Markdown file.
3. Extract all 25 PDF pages with `pypdf` in layout mode. Match each numbered question heading and record its page interval.
4. Normalize presentation syntax and repeated interface-table headers for comparison. Compare both text sequence and character inventories.
5. Store source hashes, page mappings, prompt hashes and the comparison outcome in the source and validation records.

Earlier preparation notes record visual inspection of pages 1 and 21. Images from that inspection are unavailable in this repository. The retained evidence is the [reconciliation report](reports/source_reconciliation.json), its source fingerprints, and the repeatable extraction tool.

The first extraction attempt without layout mode returned interface tables before surrounding prose. Layout mode restored question boundaries, but wrapped cells still reorder text. All 20 tasks have equal normalized character inventories after removing layout syntax. This detects character-count differences under the normalization but misses permutations. Exact preservation against the supplied JSON establishes the contents of the exported prompts.

The comparison does not alter parameters, interfaces, emergency-stop polarity, custom types or the `VARIANT` FIFO contract. Unspecified behaviors are recorded in [curation_review.md](reports/curation_review.md). They are not resolved by importing details from similar online questions.

## Files and reproducibility

| Artifact | Purpose |
| --- | --- |
| Original supplied PDF and JSON | Unchanged source of record |
| [Source manifest](sources/manifest.json) | SHA-256 of source files and pinned benchmark snapshots |
| [Reconciliation report](reports/source_reconciliation.json) | Twenty question-to-page mappings and comparison results |
| [Reconciliation tool](tools/reconcile_sources.py) | Repeatable layout extraction and normalized comparison |
| [Course JSON export](course_public/tasks.json) | Normalized metadata around unchanged prompt strings |
| [Course Markdown index](course_public/README.md) | Direct navigation to one complete prompt per file |

The source hashes were captured before conversion. `dataset.py validate` compares the current originals with that recorded evidence, checks the prompt strings against the originals, and checks the Markdown/JSON/JSONL views byte for byte against a fresh in-memory build. Build and validation do not need to revisit the web.

To repeat PDF reconciliation, install the optional PDF dependency and run these commands from the repository root:

```powershell
py -3 -m pip install -r datasets/tools/requirements-pdf.txt
py -3 datasets/tools/reconcile_sources.py
py -3 datasets/tools/dataset.py build
py -3 datasets/tools/dataset.py validate
```

Review any changed source hashes against the previous Git revision before accepting a regenerated report. The reconciliation script writes hashes from the current source files.
