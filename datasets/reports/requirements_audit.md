# Dataset deliverables

The collection contains 50 questions, preferred predicate-LTL contracts and 500 private test designs. Dataset release 2.0 separates generation inputs from evaluator material.

| Deliverable | Artifact |
| --- | --- |
| Preserve the supplied questions | Original PDF/JSON and 20 byte-identical course Markdown prompts |
| Two curated collections | 15 library primitives and 15 process-coordination tasks |
| Source and adaptation records | Pinned source snapshots, source hashes and per-task curation metadata |
| PLC rationality and diversity | [Dataset card](../DATASET_CARD.md), [coverage](coverage.json) and [selection review](selection_review.md) |
| LTL for all questions | Evaluator packages with predicate definitions, initialization and transition properties |
| Interpretation review | [Curation review](curation_review.md): question basis, preferred behavior, competing reading, reason and remaining convention |
| Tests for all questions | Ten private procedures per task, with corresponding native test definitions |
| Generation inputs | Question Markdown and three public-field-only agent.jsonl exports, plus the invocation environment |

## Contract review

The 30 curated prompts retain design parameters and interfaces while replacing algorithmic instructions with engineering requirements. Their private contracts explain sample acceptance, state retention, command arbitration, job identity and deadline handling. Acceptance examples are removed from the public prompts.

The supplied questions retain their original bytes. Fresh operator confirmations are preferred in CP-001 and CP-011, and a fresh start in CP-007. CP-014 accepts up to three decimal digits per octet, including leading zeros, following the interface's length remark. CP-015 leaves D open at the stated end of the sequence; an unstated empty-level transition is removed. CP-018 allows optional clearing of unused buffer cells on reset.

Some source questions still leave policy choices, such as pump tie order, moving-window resizing and concurrent recipe operations. Their evaluator records identify the selected policy. That distinction matters when interpreting a hidden-contract failure.

## Validation

Run from the repository root:

```powershell
py -3 -B datasets/tools/dataset.py build
py -3 -B datasets/tools/dataset.py validate
py -3 -B datasets/tools/test_specifications.py
py -3 -B -m unittest discover -s evaluation -p 'test_*.py'
```

The [validation report](validation.json) records structural counts, source preservation, regeneration, public/private export checks and local links. Regression tests check malformed specifications, missing rationale, input leakage, source hashes, independent arithmetic examples and generation-context construction. These checks do not execute generated ST or prove the predicate contracts.

On 3 November 2026, dataset validation passed for all 50 records, along with 12 specification regressions and 51 evaluation-harness tests. The 500 native test designs contain 5,385 checkpoints; CODESYS and TIA generators agree on their case IDs, call indices, expected values and tolerances. The longest trace is 6,000 calls. Independent scan recurrences also replay all ten cases for eight tasks covering timing, shutdown priority and acknowledgment history. No model generation or native PLC execution was performed for this release.
