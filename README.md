<h1 align="center">
  <img src="docs/assets/plc-mas-banner.png" alt="PLC-MAS — Agent-guided PLC programming" width="1000">
</h1>

<p align="center">
  <a href="Tianyu%20Zhang%20et%20al.%20PLC-MAS%20Agent-Guided%20Generation%20of%20PLC%20Programs,%20Cross-Platform%20Testing,%20and%20Source-Level%20Verification.pdf"><strong>Report</strong></a> ·
  <a href="Tianyu%20Zhang%20et%20al.%20PLC-MAS%20Agent-Guided%20Generation%20of%20PLC%20Programs,%20Cross-Platform%20Testing,%20and%20Source-Level%20Verification.pptx"><strong>Slides</strong></a> ·
  <a href="datasets/README.md"><strong>Dataset</strong></a> ·
  <a href="evaluation/analysis/README.md"><strong>Results</strong></a>
</p>

<p align="center">
  Compiler-guided PLC generation, native testing, and source-level verification.<br>
  <sub>50 tasks · 500 acceptance cases · CODESYS &amp; TIA Portal</sub>
</p>

<br>

## Quick start

**Python 3.10+**. Validate the unmodified release offline; no provider credentials or PLC software needed. Use `python3` on macOS/Linux if needed.

```bash
git clone https://github.com/LocHlaith/PLC-MAS-Code-Release.git
cd PLC-MAS-Code-Release
python -B datasets/tools/dataset.py validate
python -B evaluation/verify_package.py
```

[Browse tasks](datasets/inventory.md) · [Recompute statistics](evaluation/analysis/README.md) · [Run native experiments](evaluation/README.md)

<br>

## Desktop agents

**Windows + Python 3.12+**. Configure the [engineering tools](evaluation/README.md#new-executions) and [provider credentials](secrets/README.md), then install from the checkout root:

```powershell
python -B agents/desktop/install.py
```

In a fresh Codex desktop chat, select **PLC Compiler** and `$compile-gpt`, then enter:

> Run CP-003 on CODESYS.

[Compiler](agents/codex-st-compile-v1/README.md) adds dialect guidance; [Intent](agents/codex-st-intent-v1/README.md) adds clarification; [Formal](agents/codex-st-formal-v1/README.md) adds fixed-contract verification on CODESYS.

Outputs: `evaluation/desktop-runs/<run_id>/`. See the [desktop guide](agents/desktop/README.md) for setup, models, and verification scope. Private acceptance tests run separately through the evaluation harness.
