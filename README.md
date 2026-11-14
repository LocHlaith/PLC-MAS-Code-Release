<h1 align="center">
  <img src="docs/assets/plc-mas-banner.png" alt="PLC-MAS — Agent-guided PLC programming" width="1000">
</h1>

<p align="center">
  <a href="Tianyu%20Zhang%20et%20al.%20PLC-MAS%20Agent-Guided%20Generation%20of%20PLC%20Programs,%20Cross-Platform%20Testing,%20and%20Source-Level%20Verification.pdf"><strong>Report</strong></a> ·
  <a href="Tianyu%20Zhang%20et%20al.%20PLC-MAS%20Agent-Guided%20Generation%20of%20PLC%20Programs,%20Cross-Platform%20Testing,%20and%20Source-Level%20Verification.pptx"><strong>Slides</strong></a> ·
  <a href="datasets/README.md"><strong>Dataset</strong></a> ·
  <a href="evaluation/analysis/README.md"><strong>Results</strong></a>
</p>

**PLC-MAS** generates PLC programs with compiler-guided agents, tests them in CODESYS and TIA Portal, and verifies retained CODESYS candidates against fixed contracts.

<p align="center">
  <strong>50 tasks · 500 acceptance cases · 3 model configurations · 2 PLC platforms</strong>
</p>

## Generate. Test. Verify.

- **Generate** — Dialect guidance, bounded compiler repair, and optional intent clarification.
- **Test** — Native ST/SCL compilation and ten acceptance cases per task.
- **Verify** — PLCverif, source correspondence review, and an independent PLCModelChecker route.

[Workflow diagram](docs/assets/plc-mas-workflow.png) · [Compiler](agents/codex-st-compile-v1/README.md) · [Intent](agents/codex-st-intent-v1/README.md) · [Formal](agents/codex-st-formal-v1/README.md)

## Quick start

**Python 3.10+**. Inspect and validate the release without provider credentials or PLC software. Use `python3` on macOS/Linux if needed.

```bash
git clone https://github.com/LocHlaith/PLC-MAS-Code-Release.git
cd PLC-MAS-Code-Release
python -B datasets/tools/dataset.py validate
python -B evaluation/verify_package.py
```

Run package verification before local configuration edits. Browse the [task inventory](datasets/inventory.md) or [recompute the statistics](evaluation/analysis/README.md).

## Run an agent

**Windows · Python 3.12+ · Codex CLI 0.166.0 · CODESYS or TIA Portal**

Configure the [engineering tools](evaluation/README.md#new-executions) and [provider credentials](secrets/README.md), then open this checkout in Codex desktop and install the agents:

```powershell
python -B agents/desktop/install.py
```

Open a fresh chat, select **PLC Compiler** and `$compile-gpt`, then enter:

> Run CP-003 on CODESYS.

**PLC Intent** adds clarification; **PLC Formal** adds verification and requires PLCverif, Java, and NuSMV. Each agent supports `gpt-6.1-sol`, `deepseek-v4-pro`, and `kimi-k3.1-pro`.

Outputs are saved in `evaluation/desktop-runs/<run_id>/`. See the [desktop guide](agents/desktop/README.md) for model selection and custom tasks, or the [evaluation guide](evaluation/README.md) for batch reproduction. The desktop workflow does not run the private acceptance tests.

## Evidence & documentation

The release retains **40 conditions and 1,880 task observations**, covering **18,800 planned case evaluations**, including unassessed cases. Compilation, functional success, and formal evidence are reported separately; one retained generation per condition does not estimate repeated-generation variability.

| Explore | Contents |
| --- | --- |
| [Dataset](datasets/README.md) | Public prompts, fixed contracts, provenance, and acceptance cases |
| [Analysis](evaluation/analysis/README.md) | Reproduction commands, statistics, and resource accounting |
| [Evidence index](evaluation/evidence/index.json) | Candidate programs and case outcomes linked by hash |
| [Dependencies](third_party/README.md) | Tool versions, installation records, and upstream notices |

For hidden-specification generation, use only public prompts and the [invocation environment](datasets/EXECUTION_CONTRACT.md); full task archives contain evaluator-only material. Formal claims remain limited to the recorded contract, assumptions, and correspondence evidence.
