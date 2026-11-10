# Codex baseline

The baseline uses Codex CLI 0.166.0, source revision `6ff1e1ca3b30fc8b914720681fcf5fe62e95f856`. Provider configuration and native PLC compilation are separate components. The host validates the returned artifact, writes its source and invokes CODESYS or TIA Portal. Each task permits one initial submission and at most two compiler-guided repairs.

| Configuration | Model | Reasoning | Authentication |
| --- | --- | --- | --- |
| `config.chatgpt.toml` | gpt-6.1-sol | max | ChatGPT account |
| `config.toml` | deepseek-v4-pro | high | DEEPSEEK_API_KEY |
| `config.kimi.toml` | kimi-k3.1-pro | max | KIMI_API_KEY |

`models.json` and `models.kimi.json` retain capability metadata and instruction templates. Kimi receives the artifact schema in its prompt; the other configurations use the CLI output-schema constraint. Host validation and compiler admission apply to all three.

Generation receives the public question and invocation environment. Visible-specification conditions add selected formal fields and shared semantics. Tests, interpretation notes and source snapshots stay with the evaluator. Generation workspaces are isolated; shell, image, memory, web, plugins and delegation are disabled. Compiler diagnostics may return during repair, but private functional results are collected afterward.

Install the pinned CLI and set executable/account-cache paths in the selected `evaluation/config.*.json`. Authentication instructions are in `secrets/README.md`; compiler qualification and run commands are in `evaluation/README.md`. The retained experiment records and candidate programs are under `evaluation/analysis/` and `evaluation/evidence/`.
