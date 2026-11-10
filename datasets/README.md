# PLC programming tasks

The collections contain **50 English Structured Text generation tasks**. Markdown prompts, JSON arrays, and JSONL streams represent the same records.

| Collection | IDs | Tasks | Easy | Medium | Hard | Focus |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [Course Public Tasks](course_public/README.md) | CP-001 to CP-020 | 20 | 6 | 8 | 6 | Supplied evaluation tasks |
| [PLC Library Primitives](library_primitives/README.md) | LP-001 to LP-015 | 15 | 5 | 5 | 5 | Computation, data handling, and signal processing |
| [PLC Process Coordination](process_control/README.md) | PC-001 to PC-015 | 15 | 3 | 6 | 6 | Equipment, commands, resources, and process sequences |
| Total | | 50 | 14 | 19 | 17 | |

Release 2.0 separates generation inputs from evaluation material. Give an agent `tasks/<ID>.md` or the `prompt` field in `agent.jsonl`, together with the [invocation environment](EXECUTION_CONTRACT.md). These inputs contain the question and interface, without LTL, interpretation notes or acceptance cases. Record `prompt_sha256` and the invocation-environment hash.

The `tasks.json` and `tasks.jsonl` archives include private evaluator fields. Their `evaluation_prompt` field and `evaluation/<ID>.md` packages contain the question, preferred interpretation, predicate-LTL contract and ten test designs. They belong to the evaluator. The 20 supplied questions retain their original bytes; all 30 curated questions use revised engineering prose.

The [numerical errata](curation/formal_errata.py) change only CP-008 and CP-009
to specification 2.0.1. CP-008 keeps every finite result allowed by 2.0 and
also permits correctly signed final-overflow infinity. CP-009 keeps the
absolute `1e-6` tolerance, measured against the correctly rounded exact mean.
The other 48 specifications and all 50 questions remain unchanged.
`datasets.tools.dataset.expected_records(False)` reconstructs the uncorrected
2.0 records; the default includes these two errata.
CP-008 T06 and CP-009 T07 retain their original steps and append numerical
boundary checks. Both CODESYS and TIA functional runners accept
`--contract-profile frozen-2.0` for the original tests; new runs record the
selected profile and applicable erratum IDs.

## Documentation

| File | Contents |
| --- | --- |
| [Task inventory](inventory.md) | All IDs, families, and prompt links |
| [Dataset card](DATASET_CARD.md) | Collection design, construction, diversity, and limitations |
| [Source register](sources/README.md) | Pinned benchmarks and attribution |
| [Preprocessing notes](PREPROCESSING.md) | Format choice, PDF reconciliation, and source preservation |
| [Selection review](reports/selection_review.md) | Exclusions, source defects, and related tasks |
| [Curation review](reports/curation_review.md) | Per-task changes, original ambiguities and links to evaluation conventions |
| [Validation report](reports/validation.json) | Consistency checks and outcomes |
| [LTL semantics](FORMAL_SPECIFICATIONS.md) | Trace interpretation, predicates, observers and testing conventions |
| [Invocation environment](EXECUTION_CONTRACT.md) | Public timing and interface conventions |
| [Requirements audit](reports/requirements_audit.md) | Dataset deliverables checked against the assignment |

## Build and inspect

Run from the repository root with Python 3.10 or later:

```powershell
py -3 datasets/tools/dataset.py build
py -3 datasets/tools/dataset.py validate
py -3 datasets/tools/dataset.py show LP-008
py -3 datasets/tools/dataset.py show LP-008 --evaluator
```

The tools use the standard library and checked-in inputs. Edit [custom task definitions](curation/custom_tasks.py), [course review notes](curation/course_review.json), [interpretation records](curation/interpretations.py), or [formal specifications](curation/formal_specs.py), then rebuild generated views. The [schema](schema/task.schema.json) defines record fields; [coverage.json](reports/coverage.json) summarizes task characteristics. Run `py -3 -B datasets/tools/test_specifications.py` for specification-validator regression checks.

The release includes requirements, interfaces, LTL specifications, test procedures, and provenance. See the [dataset card](DATASET_CARD.md#validation-and-limitations) for the validation scope and implementation dependencies.

Each task has ten private cases (500 total). Edit [additional_cases.py](curation/additional_cases.py) for T04..T10; it supplies both the generated manual procedures and executable traces. Tests exercise only the input domain allowed by the contract, including its defined error cases.

The [test expectation audit](reports/test_case_validation.json) replays all 500 cases against independent Python recurrences of the task predicates, including exact rational calculations for the two numerical boundary suites. Run `py -3 -B evaluation/case_oracles.py` to regenerate it. Native execution and generic interface binding are assessed separately.
