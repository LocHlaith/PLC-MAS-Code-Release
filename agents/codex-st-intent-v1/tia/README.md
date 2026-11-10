# TIA intent and clarification adapter

This adapter combines the shared behavior planner and bounded clarification protocol with Siemens TIA Portal V21 SCL and the existing S7-1500 template. Choose a configuration from configs (`configs/`). The shared runner dispatches through backend.py (`backend.py`), preserving the TIA host's installation paths, provider settings and native integration.

## Conditions and context

All six configurations hide the formal specification: GPT, DeepSeek and Kimi each have `no_answer` and `answered` conditions. A no-answer run generates a plan and optional questions. Its paired answered run requires that completed run through `--planning-source`, copies only the pre-answer planner evidence and returns matched clauses from the shared frozen answer bank. Both arms keep the same task order, model, source context, native template and repair budget.

The planner sees the public question, shared invocation contract and inherited Siemens SCL guidance. The coder additionally sees the validated plan and the bounded clarification transcript. Full formal contracts, tests, bank provenance and the other arm's code remain outside generation context. Selected natural-language answers deliberately disclose part of the task contract; their character count and routing outcomes are recorded. The plan and transcript stay fixed during compiler repairs. Invalid plans consume their shared planning call and fall back to inherited TIA context.

The platform profile (`platform-profile.json`) pins the CPU, Portal build, template and inherited TIA sources. It has no qualified pre-generation rejection rule. CODESYS's unavailable `VARIANT` classification cannot establish a TIA incompatibility. Native compilation and private trace evaluation determine the TIA outcomes. The public-interface screen supports quoted SCL identifiers and equivalent `STRING(n)`/`STRING[n]` capacities while preserving array bounds, directions and concrete types.

GPT retains HTTPS transport for each fresh planner or coder invocation. Planner reuse copies the original `transport.json` without starting another model call. The runner checks this record before coding; the audit also verifies its origin, file hash and transport options. DeepSeek and Kimi retain their existing transports, and Kimi retains schema-in-prompt output. One shared planner and up to three coder calls are allocated to each arm; executed-call and token totals distinguish reuse from a fresh invocation.

## Checks and later execution

The combined 27-test offline suite passed after integration. It covers all 50 public task projections, hidden conditions, provider settings, SCL interfaces, invalid-plan fallback, bounded repairs, prompt reconstruction, selective answers and copied transport tampering. External execution and native compilation in task-loop checks are fixtures. No model, native compiler, simulator or benchmark run was launched during integration.

The following preflight and generation commands are for the TIA host, after its active work has finished and native qualifications have been reviewed. They have not been executed during integration.

```powershell
py -3 -S -B -m unittest discover -s agents/codex-st-intent-v1 -p 'test_*.py'
py -3 -S -B agents/codex-st-intent-v1/runner.py --config agents/codex-st-intent-v1/tia/configs/no-answer-gpt-6.1-sol.json --preflight
py -3 -S -B agents/codex-st-intent-v1/runner.py --config agents/codex-st-intent-v1/tia/configs/no-answer-gpt-6.1-sol.json --run-id generation
py -3 -S -B agents/codex-st-intent-v1/runner.py --config agents/codex-st-intent-v1/tia/configs/answered-gpt-6.1-sol.json --run-id generation --planning-source evaluation/results/codex-st-intent-v1/gpt-6.1-sol/reasoning-max/formal-specification-hidden/clarification-no-answer/tia-portal/generation
```

Repeat the pair with the matching DeepSeek or Kimi files. Outputs use `evaluation/results/codex-st-intent-v1/<model>/reasoning-<effort>/formal-specification-hidden/clarification-<no-answer-or-answered>/tia-portal/generation`. Attempt evidence uses `attempt-NN/tia/result.json`. Existing destinations are rejected, and the host idle guard is retained.

After standalone generation, run the shared `audit.py --run <generation-directory>`. Private execution uses `evaluation/tia/functional.py`, a separate functional output directory, the qualified standard-PLCSIM bridge and the host's private credential file. Its qualification and resume rules remain unchanged. The CODESYS functional entry point does not apply to TIA.

## Bounded TIA execution

The shared `parallel.py` now dispatches TIA tasks with concurrent model calls and exactly one native compiler slot. Every native compile also holds the existing host simulator lock. GPT planner and coder calls keep their per-invocation HTTPS settings. Live worker adoption and multiple native compiler slots are rejected for TIA. This does not implement concurrent Portal compilation or multi-CPU functional testing.

For a new batch, prepare the six paired conditions with explicit TIA qualification paths, then start the bounded queue. Replace the bridge and credential paths with the host's qualified private locations:

```powershell
py -3 -S -B agents/codex-st-intent-v1/experiment.py --prepare --platform tia --batch-id codex-st-intent-v1-tia-clarification --qualification-root evaluation/qualification/codex-st-compile-v1/tia-portal --bridge D:/GenAI/log/tia-functional-probe/StandardBridge.exe --credentials-file D:/GenAI/log/tia-functional-probe/runtime-credentials.dpapi
py -3 -S -B agents/codex-st-intent-v1/parallel.py --batch evaluation/batches/codex-st-intent-v1-tia-clarification --workers 4 --compiler-workers 1
```

Preparation freezes source, configurations, the complete native template, qualifications and the answer bank. Generation runs the three no-answer conditions before their answered counterparts. Each answered condition reuses only its matching completed pre-answer planning evidence; an incomplete source skips that partner. The queue audits generation and starts serial TIA functional evaluation after all generation conditions terminate. JSON state and summaries are retained; the TIA queue does not generate narrative reports.

For a stopped individual parallel condition, use the same config, run ID and worker count with `--continue`. Completed tasks are retained, previous aggregate records are archived, and unfinished invocation directories block automatic reissue. Frozen source and native identity must still match. Existing serial experiments must keep their original frozen runtime and recovery procedure. Do not resume them with this controller.
