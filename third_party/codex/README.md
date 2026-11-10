# Codex CLI source

The experiment uses Codex CLI 0.166.0, tag `rust-v0.166.0`, source revision `6ff1e1ca3b30fc8b914720681fcf5fe62e95f856`. Obtain the source from [OpenAI Codex](https://github.com/openai/codex) and check out that revision when inspecting the implementation. The source identifies the generation loop, context handling and tool policy described in the report.

Install the corresponding CLI executable separately and set `codex_executable` in the selected configuration. Model/provider settings are under `baselines/codex/`. This directory contains the version record and upstream notices.
