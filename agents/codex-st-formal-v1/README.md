# Formal verification

`codex-st-formal-v1` coordinates planner, coder, proof-author and source-reviewer roles around one retained candidate and fixed contract. Planning, dialect guidance and bounded compiler repair are inherited from Intent clarification. Verification begins after candidate retention. PLCverif supplies native evidence; PLCModelChecker has a separate original-source/property submission route.

## Candidate-specific evidence

`verification.py` creates a handoff that identifies the original solution, source and contract by hash. Hidden-generation roles receive the public question and selected answers; visible-generation roles additionally receive formal rules. Verification receives the fixed contract after generation. Private acceptance cases remain evaluator input.

For CODESYS source, the proof author supplies an explicit SCL binding and correspondence argument. `worker.py` accepts structured proof packages, writes them through the host and invokes the native engine under `evaluation/formal/`. A proof package can contain observers or explicit lemmas. Up to three proof proposals are retained separately. The reviewer receives original source and actual native evidence in a fresh invocation and examines binding, arithmetic, property coverage and termination.

The combined assessment retains native verdict, source review, coverage, combined status and website status separately. Hash identity establishes which artifacts were checked, not their semantic equivalence. A positive native lemma alone does not prove the full original-source contract. Model-authored correspondence reviews are written arguments rather than machine-checked proofs. The reported experiment did not use formal feedback to repair candidates.

## PLCModelChecker

The online route targets [PLCModelChecker](https://verify.agents4ics.com/), developed by Jingyi Wang's team. It uses the original source and the same fixed properties, independently of the local SCL abstraction. The runtime procedures in `.agents/skills/` specify submission and evidence collection. Route availability, property-level results, bounds and counterexamples have their own record; a preflight blocker is not a semantic verdict.

## Run and inspect

Use Python 3.12 or later. Install the tools described in `third_party/` and configure `tools.json` and the selected model configuration. Native compiler/verifier controls must pass on the local installation. `qualify.py`, `experiment.py`, `runner.py` and `verification.py` expose their operations through `--help`. New work uses fresh run directories and candidate-specific evidence.

For interactive verification, the orchestrating runtime instructions are `.agents/skills/codex-st-formal-v1/SKILL.md`. An existing retained candidate can be passed to `verification.py prepare` without regeneration. The local and online routes then operate on the same handoff. A changed candidate requires a new handoff and evidence.

The article's complete condition outcomes are in `evaluation/analysis/data/formal.csv`. The four evidence packages under `evaluation/evidence/formal/` include both CP-003 positive candidates and the CP-006 and CP-013 examples. They contain bindings, native archives, results, reviews when completed and website records. Report Appendix E gives the task outcome matrix; the main text explains the concrete obligations.
