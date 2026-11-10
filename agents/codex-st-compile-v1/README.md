# Compiler context

`codex-st-compile-v1` adds target-language guidance to the Codex CLI 0.166.0 baseline. A deterministic selector reads the public question, includes common dialect rules and adds matching API notes before generation. It preserves the model configuration, artifact schema, native compiler and initial-submission/two-repair budget.

## Implementation

`context.py` selects from `knowledge/common.md` and `knowledge/cards.json` with a 14,000-character budget. Selection uses regular expressions on public question text, without task-ID lookup, a model call, candidate retrieval or evaluator properties. CODESYS and TIA/SCL use their own platform material. `runner.py` supplies the selected context to the baseline generation function and retains compiler-guided repair. The baseline diagnostic summary is in `baseline-analysis.json`.

The context emphasizes interface fidelity, declaration/body separation, identifier collisions, numeric types, Standard functions and valid artifact syntax. `audit.py` reconstructs allowed context and checks reported tool events and artifact identities. The generation model cannot inspect private acceptance cases.

## Run and inspect

The package root README describes dependencies and local path configuration. Use a configuration under `configs/` or `tia/configs/`, run its runner with `--preflight`, then choose a fresh run identifier. Native qualification is available through `qualify.py`; `experiment.py` manages the configuration queue. Run `runner.py --help` for the precise invocation options.

```powershell
py -3 -B -m unittest discover -s agents/codex-st-compile-v1 -p 'test_*.py'
```

Reported condition counts are in `evaluation/analysis/data/conditions.csv`; candidate and case-outcome locators are in `evaluation/evidence/index.json`. Initial compilation uses original first submissions. Final compilation includes allowed repairs; functional outcomes require separate native tests. The reported comparisons are informed by in-sample baseline diagnostics and do not establish held-out generalization.
