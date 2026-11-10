# TIA compiler-context agent

This adapter supplies public Siemens SCL guidance to the existing Codex 0.166.0 generation and compiler-repair loop. It uses the same three models, reasoning efforts, artifact schema, one initial submission and two-repair budget as the TIA baseline. Formal specifications remain condition-dependent and acceptance cases remain private. Added context tokens are part of the measured cost.

The implementation occupies this directory. Existing CODESYS source, knowledge and configurations remain unchanged. runner.py (`runner.py`) loads reusable CODESYS helpers under private module names. Each invocation receives TIA context and a private transport binding without replacing shared selector or execution functions. experiment.py (`experiment.py`) reuses the queue engine with a process-local TIA dispatch. Compilation and execution use the existing `evaluation/tia` backends.

## Context and evidence

context.py (`context.py`) accepts only public question text. It selects fixed string, array, numeric and generic-interface cards using regular expressions, with the same 14,000-character limit. knowledge/common.md (`knowledge/common.md`) and knowledge/cards.json (`knowledge/cards.json`) contain general language guidance and Siemens sources. The selector reads no task identifiers, contracts, test cases or previous solutions. Each attempt records the exact context, selection and hashes.

audit.py (`audit.py`) reconstructs TIA instructions, visibility and same-task repair feedback from `tia/result.json`. It checks prompt and artifact hashes, conversation identifiers and tool events. qualify.py (`qualify.py`) provides four independent SCL controls and three negative controls. These controls qualify host syntax acceptance; candidate functional outcomes require the private tests.

Offline checks use no model or PLC processes:

```powershell
py -3 -S -B -m unittest discover -s agents/codex-st-compile-v1/tia -p 'test_*.py'
py -3 -S -B -m unittest discover -s agents/codex-st-compile-v1 -p 'test_*.py'
py -3 -S -B -m unittest discover -s evaluation -p 'test_*.py'
```

## Native qualification and launch

Finish the active TIA baseline before native qualification or a new model batch. The TIA launcher and qualifier check batch records and refuse overlapping or uncertain TIA execution. They do not stop another process. An archived record still marked running requires review before launch.

Use unused qualification and result paths. Regenerate the compiler, runtime and dialect controls on the target host. The runtime qualifier consumes retained independent fixtures and the trusted standard-PLCSIM bridge; it creates fresh observations. Keep the virtual CPU powered and private DPAPI credentials outside the repository.

```powershell
py -3 -B evaluation/tia/qualify.py --output evaluation/qualification/codex-st-compile-v1/tia-portal/compiler
py -3 -B evaluation/tia/qualify_functional.py --bridge D:/GenAI/log/tia-functional-probe/StandardBridge.exe --credentials-file D:/GenAI/log/tia-functional-probe/runtime-credentials.dpapi --fixtures D:/GenAI/log/tia-specification-visibility/control-fixtures --output evaluation/qualification/codex-st-compile-v1/tia-portal/functional
py -3 -B agents/codex-st-compile-v1/tia/qualify.py --output evaluation/qualification/codex-st-compile-v1/tia-portal/dialect
py -3 -B agents/codex-st-compile-v1/tia/runner.py --config agents/codex-st-compile-v1/tia/configs/gpt-6.1-sol.json --preflight
powershell -ExecutionPolicy Bypass -File agents/codex-st-compile-v1/tia/start.ps1 -Bridge D:/GenAI/log/tia-functional-probe/StandardBridge.exe -CredentialsFile D:/GenAI/log/tia-functional-probe/runtime-credentials.dpapi
```

The three model files under configs/ (`configs/`) retain the corresponding TIA baseline provider, authentication, host and timeout settings. Change host paths consistently when reproducing elsewhere. Native controls must pass before batch preparation succeeds. No compilation improvement is inferred from offline adapter tests.

The GPT configuration selects `tia_transport: https`. The runner applies a custom OpenAI provider identity with `supports_websockets=false` through per-call CLI overrides, using the existing ChatGPT authentication and default OpenAI endpoint. Each invocation retains `transport.json`. The fixed Codex version ignores this transport override on the built-in `openai` provider entry. Transport changes during an experiment require an explicit provenance record and separate latency segments. The TIA runner accepts `--resume` for stopped conditions with validated inputs and retained completed task records.

## Conditions and results

The optional parallel.py (`parallel.py`) entry point reuses the shared bounded scheduler for concurrent model requests in a newly frozen condition. Native compilation has one slot and holds the evaluator's host simulator lock. Each task has its own runtime directory, prompt, candidate and repair history. The shared ChatGPT account configuration is prepared before dispatch. transport.py (`transport.py`) records per-invocation HTTPS overrides without mutating another worker's execution function. The existing serial queue is unchanged.

```powershell
py -3 -S -B agents/codex-st-compile-v1/tia/parallel.py --config agents/codex-st-compile-v1/tia/configs/gpt-6.1-sol.json --run-id parallel-generation --workers 4
```

Use an unused run ID. The launch guard checks active TIA batches across Git worktrees. `--continue` accepts only a stopped parallel condition with matching source, toolchain, task list, provider and worker count. It preserves terminal tasks, archives the previous controller records and schedules only unstarted tasks. A directory from an unfinished invocation blocks continuation for inspection. Do not use the CODESYS recovery script on TIA results or migrate an active serial batch through this entry point.

This adapter does not enable simultaneous native compiles or multiple PLC downloads. Those require independently qualified project copies and explicit target routing. Functional execution retains `evaluation/tia/functional.py` and its host lock. Offline scheduler tests establish orchestration behavior only; native parallel throughput remains unmeasured.

The queue runs hidden GPT, DeepSeek and Kimi, then visible GPT, DeepSeek and Kimi. All six generation processes terminate before functional assessment starts. Each condition plans 50 tasks and 500 private cases under the current contract profile, including E001/E002. Failed generation conditions retain their compiled candidates for partial evaluation and later conditions continue. A native process exiting successfully with an interrupted manifest is recorded as a failed stage.

The default batch is `evaluation/batches/codex-st-compile-v1-tia-specification-visibility/`. Its configuration and evaluator inputs are copied and hashed before launch. Results follow `evaluation/results/codex-st-compile-v1/<model>/reasoning-<effort>/formal-specification-<hidden-or-visible>/tia-portal/{generation,functional}/`. Baseline and CODESYS results occupy separate paths. Reports retain the shared definitions of first and final compilation, repairs, latency, tokens, coverage and functional outcomes. Compare baseline and optimized inputs and contracts before attributing a change to the added guidance.
