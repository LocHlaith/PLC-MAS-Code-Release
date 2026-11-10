# PLC clarification answers

plc-intent-v1.json (`plc-intent-v1.json`) is a frozen evaluator-owned answer bank for the hidden-contract clarification comparison. Its 61 natural-language clauses cover all 50 tasks. build_bank.py (`build_bank.py`) is the authoritative authored source; rebuilding binds each clause to the public prompt hash and a contract projection that excludes test cases.

An entry contains one generic topic, lexical scope groups, a bounded English answer and private provenance. The responder requires the correct task and topic and at least one identifier-bounded match from every scope group. It never chooses an answer by searching tests, generated code or simulator feedback. There is one entry per task/topic, and no catch-all answer. An unsupported question receives an unavailable notice.

For example, a CP-017 question tagged `simultaneous_requests` and naming an operation signal can receive the query/add/delete/modify priority clause. A question with the same words under `numeric_boundary` receives no answer. A CP-018 question cannot authorize replacing the required generic interface with a fixed integer queue. Under the default capability policy, that task is classified before any planner call and receives no question or answer.

All delivered clauses are labeled `selected_contract_clause`. This is selective disclosure of the fixed requirement interpretation, including task-specific conventions; omitting formal notation does not make the extra information disappear. Full provenance is host-only. The coder sees the four-field transcript, not this bank, entry IDs, provenance, matching terms or other possible answers. No-answer processing reads none of the bank or private contract fields.

The authored answers have been compared with the frozen conventions, interpretation notes and relevant property definitions. They have not received independent human review. Lexical matching is deliberately reproducible but does not prove semantic relevance. Review saved questions and replies before interpreting routing coverage as question quality; revise a future bank version separately instead of changing replies during a comparison.

```powershell
py -3 -B evaluation/clarifications/build_bank.py
py -3 -B evaluation/clarifications/build_bank.py --check
```

These are artifact-build commands. They do not run a model, PLC compiler or simulator. The comparison protocol (`../analysis/clarification-design-20261107/report.md`) defines information budgets, pairing and later measurements.
