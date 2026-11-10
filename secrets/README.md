# Provider credentials

Supply `DEEPSEEK_API_KEY` or `KIMI_API_KEY` in the local process environment. The runner also accepts one UTF-8 key in `deepseek-api-key.txt` or `kimi-api-key.txt` in this directory; an environment variable takes precedence. The versioned configuration contains variable names only. Keep credentials out of prompts, command arguments, logs and version control.

The OpenAI configuration uses ChatGPT account authentication. Set `codex_home` to a local account-cache directory outside the package, then use the runner's `--login` command. Account caches and TIA runtime credentials are local installation inputs.

No credentials are required to read the report, inspect candidates, validate datasets or rerun the numerical analysis.
