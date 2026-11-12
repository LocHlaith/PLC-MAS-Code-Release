# PLC-MAS

PLC-MAS studies how specification access, compiler guidance, clarification and formal verification affect PLC code generation. The course report is `plc-mas-report.pdf` in this directory. It evaluates 50 tasks with 500 acceptance cases using CODESYS and TIA Portal, three hosted model configurations, and four successive harness configurations built around Codex CLI 0.166.0.

The package contains executable implementations and a compact record of the reported experiments. `evaluation/analysis/data/results.json` holds 40 conditions and 1,880 task observations, covering 18,800 planned cases. `evaluation/evidence/index.json` connects these observations to retained candidate programs, compiler accounting and functional case outcomes. Native proof archives accompany the detailed formal examples.

## Materials

| Location | Contents |
| --- | --- |
| `datasets/` | Public questions, interfaces, formal contracts, acceptance cases, source snapshots and construction records |
| `baselines/codex/` | CLI/provider settings and model capability metadata |
| `agents/codex-st-compile-v1/` | Deterministic selection of target-language guidance |
| `agents/codex-st-intent-v1/` | Source-based planning and bounded clarification |
| `agents/codex-st-formal-v1/` | Candidate retention, proof authoring, native verification and correspondence review |
| `agents/desktop/` | Native Codex plugins, nine agent/model choices, execution progress and interactive clarification |
| `evaluation/` | Generation, compiler, functional-test and formal adapters; native templates |
| `evaluation/analysis/` | Statistical inputs, estimates, resource accounting and reproducible scripts |
| `evaluation/evidence/` | Candidate programs, per-case outcomes and selected native formal evidence |
| `references/` | Literature catalog, research synthesis, source records and bibliography |
| `third_party/` | Dependency versions, upstream source identifiers, notices and installation instructions |
| `secrets/` | Instructions for supplying provider credentials locally |
| `.agents/skills/` | Runtime instructions used by the formal-verification workflow |
| `.agents/plugins/` | Local marketplace for the three native desktop agents |

The report's Appendices A-F cover task provenance, implementation, behavioral results, resources, formal outcomes and reproduction. Task identifiers such as CP-003, LP-009 and PC-006 are shared by the report, task files and evidence index.

## Inspect the results

Start with the PDF and `evaluation/analysis/data/conditions.csv` for aggregate counts. `tasks.csv` and `results.json` retain planned and assessed denominators; an unassessed case receives no success credit but is distinct from an observed assertion failure. The primary functional endpoint requires all ten cases for a task to pass. One retained generation per condition supports task-level comparisons, not an estimate of repeated-generation variation.

The three added harnesses preserve native compiler admission and bounded repair. Compiler context changes the material supplied to the coder. Intent clarification adds a planner and a deterministic answer router. Formal verification checks a retained candidate against a fixed contract with PLCverif and a separate PLCModelChecker route. Native, correspondence-review, combined and website outcomes remain separate fields.

The compact evidence includes per-call usage/timing fields, compile status and per-case functional outcomes. Large native IDE workspaces and complete provider event streams are not required by the statistical reconstruction and are not part of this package. The formal examples retain native model/log archives and written correspondence arguments. Generation algorithms and evaluators are preserved; package-specific path and documentation adaptations are recorded in `evaluation/package-adaptations.json`.

## Offline checks and analysis

Use Python 3.10 or later. Dataset checks require only the standard library. Statistical analysis additionally requires NumPy, pandas, SciPy and statsmodels; install them in the intended Python environment before running the following commands from this directory.

```powershell
py -3 -B datasets/tools/dataset.py validate
py -3 -B datasets/tools/test_specifications.py
py -3 -B evaluation/analysis/tools/analyze_results.py
py -3 -B evaluation/analysis/tools/supplement_analysis.py
py -3 -B evaluation/analysis/tools/validate_analysis.py
py -3 -B evaluation/verify_package.py
```

These commands use retained records and make no model-provider calls. The analysis README defines pairing, sampling assumptions and resource allocation. File hashes are recorded in `evaluation/package-manifest.json`; `verify_package.py` checks both file integrity and candidate/result joins.

## Native reproduction

Native workflows use Python 3.12 or later, including Windows junction checks in formal recovery. Install Codex CLI 0.166.0, CODESYS V3.5 SP22 Patch 4 or TIA Portal V21 with S7-PLCSIM V21, and the required vendor libraries. The formal route also uses PLCverif, Java and NuSMV; versions and sources are described under `third_party/`. These tools are installed separately.

Adapt the selected JSON configuration in `evaluation/` or the relevant agent's `configs/` directory. `codex_executable` and `codex_home` use example locations `C:/PLC-MAS-Tools/codex.exe` and `C:/PLC-MAS-Auth/codex`. Set the CODESYS executable/profile/template or TIA API/compiler/template fields for the local installation. Configure the PLCverif tools in `agents/codex-st-formal-v1/tools.json`. Keep the declared model, reasoning setting, task population and information policy when reproducing a reported condition.

Supply credentials as described in `secrets/README.md`, qualify the compiler and runtime on that host, and use a fresh output directory. See `evaluation/README.md` for native commands and each agent README for its role interfaces. New generation or simulation produces new observations; it does not replace the retained results.

## Use the desktop agents

Open this directory in the official Codex desktop app. With Python 3.12 or later,
run `python -B agents/desktop/install.py`, then open a fresh chat or reload the app.
The native input menu offers PLC Compiler, PLC Intent and PLC Formal. Type
`$compile`, `$intent` or `$formal` to choose the corresponding model skill:
`gpt-6.1-sol`, `deepseek-v4-pro` or `kimi-k3.1-pro`. Supply a task ID or supported
custom requirements in the same conversation. `agents/desktop/README.md` covers
installation, inputs, progress states, result files and the verification scope.

## Task construction and information access

The 20 Course public questions preserve the supplied wording. Fifteen Library primitives tasks address bounded computational behavior; fifteen Process coordination tasks address equipment authorization, sequencing and shared resources. `datasets/DATASET_CARD.md`, `datasets/reports/curation_review.md` and source metadata explain source selection, edits, interpretation and coverage.

For hidden-specification generation, expose only the question and public invocation environment. The `tasks.json` archives and `evaluation/` task packages contain evaluator-only interpretations, properties and tests. The runner enforces that separation through its context construction; complete dataset archives must not be mounted as retrieval input.
