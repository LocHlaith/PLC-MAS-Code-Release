# Native Codex agents

PLC Compiler, PLC Intent and PLC Formal run in the official Codex desktop
conversation. The input menu exposes three plugins with distinct icons and
descriptions. Each plugin provides three model skills. A local MCP service
connects the conversation to the PLC agent, engineering tool and retained
execution records.

| Native entry | Agent | Icon and progress | Platforms |
| --- | --- | --- | --- |
| PLC Compiler | `codex-st-compile-v1` | Teal code brackets; generation, compilation and diagnostic repair | CODESYS, TIA Portal |
| PLC Intent | `codex-st-intent-v1` | Terracotta question bubble; planning, clarification and compilation | CODESYS, TIA Portal |
| PLC Formal | `codex-st-formal-v1` | Purple proof shield; proof construction, PLCverif, correspondence review and PLCModelChecker | CODESYS |

The selected execution model is exactly `gpt-6.1-sol`, `deepseek-v4-pro` or
`kimi-k3.1-pro`. It remains fixed across the roles in a run. The model hosting
the desktop conversation coordinates the selected agent's tools and replies.
Compiler acceptance, local proof assessment and website results are separate
outcomes.

## Install

Use Windows, standalone CPython 3.12 or later, and a Codex desktop version supporting local
plugins, skills and stdio MCP servers. Configure the agent JSON files for the
installed Codex CLI and engineering tools as described in each agent README.
Compiler and intent runs need the selected engineering installation. Formal
runs also need PLCverif, Java and NuSMV configured in
`agents/codex-st-formal-v1/tools.json`.

From the checkout root:

```powershell
python -B agents/desktop/install.py
```

The installer registers `plc_mas` and enables the three local plugins in
`.codex/config.toml`. It preserves unrelated settings and records the selected
Python executable and checkout location. It probes the interpreter's actual
version and `tomllib` support, including CPython installations managed by uv.
The entry points can bootstrap from an older Python launcher. On Windows they
select native MSVC CPython, excluding versioned Store runtimes and Store aliases.
Run it again after moving the checkout
or changing Python. Open a fresh chat or reload Codex after registration so the
app discovers the current tool connection and plugin files.

For GPT execution, sign in to the desktop app. The worker uses the current
`CODEX_HOME`, or `~/.codex`, without copying credentials or rewriting its
configuration. `PLC_MAS_CHATGPT_HOME` can select another account cache. DeepSeek
and Kimi use the environment variables or local credential files described in
`secrets/README.md`. Authentication failures and provider limits remain failed
calls with their diagnostics; another model is never substituted automatically.

## Select an agent and model

In the native input menu, choose PLC Compiler, PLC Intent or PLC Formal. Type
`$compile`, `$intent` or `$formal` and select the skill bearing the exact model
name. The nine skill names are:

| Agent | GPT | DeepSeek | Kimi |
| --- | --- | --- | --- |
| Compiler | `$compile-gpt` | `$compile-deepseek` | `$compile-kimi` |
| Intent | `$intent-gpt` | `$intent-deepseek` | `$intent-kimi` |
| Formal | `$formal-gpt` | `$formal-deepseek` | `$formal-kimi` |

For example, select `$formal-deepseek` and enter “Run CP-003 on CODESYS.”
The default platform is CODESYS. Compiler and Intent also accept TIA Portal.
All three agents accept catalog IDs such as CP-003, LP-009 and PC-006. Compiler
and Intent additionally accept custom requirements. Intent needs an explicit
public interface table with Direction, Name and Type columns. Formal uses the
catalog's fixed contract and shared scan semantics.

Specifications remain hidden during generation unless visibility is explicitly
selected; Intent uses hidden mode. Verification receives the frozen contract.
Private acceptance cases are excluded from desktop job inputs and model
contexts. The desktop execution does not run the private functional evaluator.

When Intent or Formal asks about an unresolved requirement, the question appears
in the native conversation. The worker waits for the reply. A declined question
retains a provisional assumption. A catalog run can instead request the fixed
answer bank or no answers. Replies are recorded with the candidate's inputs.

## Progress and results

The conversation reports actual transitions: input checks, planning, waiting
for clarification, generation, compiler waiting, compilation and repair.
Formal adds proof construction, native verification, correspondence review and
the website handoff. Native compilations are serialized per platform. A stop
request terminates the run's owned subprocess and keeps existing artifacts.

Runs are stored under `evaluation/desktop-runs/<run_id>/`. `request.json` records
the selected model, configuration and public inputs. `events.jsonl` and
`status.json` record progress. `outcome.json` identifies the accepted source,
compiler result and diagnostic or verification evidence. Successful compilation
produces `candidate.st` or `candidate.scl`. The conversation returns the code and
artifact locations. Retain the run ID to resume progress inspection after
closing the conversation.

Each start accepts a `request_id` (a fresh UUID in lowercase hexadecimal). The
skills retain this value before submitting the request; it becomes the run ID.
Repeating the same request returns that run, while different inputs under the
same ID are rejected. Worker import failures are recorded as failed runs.

If a conversation's MCP connection times out, the skills continue through
`python -B agents/desktop/control.py TOOL --arguments-file PATH`, using the same
tool names and a UTF-8 JSON arguments file. They first inspect the retained run
ID, then retry a missing start with the same ID. This avoids duplicate model
calls even if the original request arrives late. The local entry point also
supports progress, clarification replies, cancellation and website collection.
Reinstall and open a fresh chat to refresh the MCP connection. Active workers
and retained artifacts survive a connection refresh.

For Formal, the candidate and contract are sealed before verification. The
conversation executes the bundled PLCModelChecker skill using the handoff's
exact output directory, then collects the local and website assessments.
Website access failure is recorded as BLOCKED. A pending web handoff is not
reported as completed. A proof claim is limited to the recorded contract,
assumptions, native model and correspondence evidence; a bounded website pass
alone does not establish an unbounded proof of the original program.

## Check the integration

```powershell
python -B agents/desktop/build_plugins.py --check
python -B agents/desktop/install.py --check
python -B -m unittest discover -s agents/desktop -p test_desktop.py
python -B agents/desktop/check_native.py --codex C:/path/to/codex.exe
# Optional: inspect the actual account configuration and an existing run.
python -B agents/desktop/check_native.py --codex C:/path/to/codex.exe --current-home --run-id RUN_ID
```

The unit checks exercise all fifteen supported agent/model/platform routes
with simulated external operations, input boundaries, clarification, cancellation,
account configuration preservation, runtime selection, startup failures,
duplicate-request handling and concurrent stdio polling. The native
check starts an isolated ephemeral Codex app-server session, discovers all eight
MCP tools and calls them without requesting model generation or creating a
persisted chat. Its optional account check reads existing configuration and run
state without modifying either. Native compiler and provider behavior require separate live
observations.

`catalog.py` owns choices and public projections. `build_plugins.py` generates
the marketplace and plugin files. `jobs.py` persists run state, `worker.py`
invokes the selected agent, and `server.py` exposes the MCP tools. The native
desktop executable and its bundled application files are unchanged.
