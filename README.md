<h1 align="center">
  <img src="docs/assets/plc-mas-banner.png" alt="PLC-MAS — Agent-guided PLC programming" width="1000">
</h1>

<p align="center">
  <a href="Tianyu%20Zhang%20et%20al.%20PLC-MAS%20Agent-Guided%20Generation%20of%20PLC%20Programs,%20Cross-Platform%20Testing,%20and%20Source-Level%20Verification.pdf">Read the report</a> &nbsp; / &nbsp;
  <a href="Tianyu%20Zhang%20et%20al.%20PLC-MAS%20Agent-Guided%20Generation%20of%20PLC%20Programs,%20Cross-Platform%20Testing,%20and%20Source-Level%20Verification.pptx">Presentation slides</a>
</p>

**PLC-MAS turns control requirements into Structured Text and keeps the evidence needed to inspect the result.** It combines compiler-guided generation, native testing in CODESYS and TIA Portal, and fixed-contract verification of CODESYS candidates.

The release includes **50 tasks and 500 acceptance cases**, the agent implementations, and retained experiment records. Compiler adds dialect guidance and bounded repair; Intent introduces clarification before coding; Formal adds proof construction and source correspondence review.

## Start with a task

The quickest way to explore the project is offline. With **Python 3.10+**, clone the repository and check the retained release:

```bash
git clone https://github.com/LocHlaith/PLC-MAS-Code-Release.git
cd PLC-MAS-Code-Release
python -B datasets/tools/dataset.py validate
python -B evaluation/verify_package.py
```

Use `python3` on macOS/Linux if needed. The dataset check reports `"status": "pass"` for 50 tasks. Run package verification before changing configurations or regenerating outputs.

For a concrete example, `CP-003` is an alarm manager with hysteresis:

```bash
python -B datasets/tools/dataset.py show CP-003
```

This prints the public requirements and interface. Add `--evaluator` to inspect its contract and ten acceptance cases. Public prompts are generation input; evaluator material stays separate. The other collections cover library primitives (`LP`) and process coordination (`PC`).

## Generate PLC code

Native runs need **Windows, Python 3.12+, Codex CLI 0.166.0**, and either **CODESYS V3.5 SP22 Patch 4** or **TIA Portal / S7-PLCSIM V21**. Offline inspection and analysis need none of these engineering tools.

For the CODESYS example, edit `agents/codex-st-compile-v1/configs/gpt-6.1-sol.json` with your Codex executable and CODESYS executable/profile/template paths. TIA configurations are in the agent's `tia/configs/` directory. Then open the checkout in Codex desktop and install the plugins:

```powershell
python -B agents/desktop/install.py
```

Open a fresh chat, choose **PLC Compiler**, select `$compile-gpt`, and ask:

> Run CP-003 on CODESYS.

GPT uses your signed-in desktop account. To use DeepSeek or Kimi, set `DEEPSEEK_API_KEY` or `KIMI_API_KEY` locally and choose `$compile-deepseek` or `$compile-kimi`.

**PLC Intent** (`$intent-gpt`) adds clarification before generation. **PLC Formal** (`$formal-gpt`) verifies fixed contracts on CODESYS and also requires PLCverif, Java, and NuSMV configured in `agents/codex-st-formal-v1/tools.json`. Each agent offers the same three model choices.

Each run is retained under `evaluation/desktop-runs/<run_id>/`. `status.json` records progress; `outcome.json` locates the compiler and verification evidence. Successful compilation produces `candidate.st` or `candidate.scl`.

Private acceptance tests run separately through the evaluation harness. A compiler pass, an all-ten-case functional pass, and a formal assessment are distinct results.

## Reproduce the analysis

To rebuild the reported statistics from stored observations, install the four analysis dependencies and run:

```bash
python -m pip install numpy pandas scipy statsmodels
python -B evaluation/analysis/tools/analyze_results.py
python -B evaluation/analysis/tools/supplement_analysis.py
python -B evaluation/analysis/tools/validate_analysis.py
```

The scripts write tables to `evaluation/analysis/data/` and a cross-check summary to `evaluation/analysis/qa/analysis-validation.json`. They make no model-provider calls.

The archive contains **40 conditions and 1,880 task observations**, including unassessed cases. Original candidates and case outcomes are joined by hash in `evaluation/evidence/index.json`. Each task–condition pair has one retained generation run, so the archive does not estimate variability across fresh generations. Formal claims remain limited to their recorded contracts, assumptions, and correspondence evidence.
