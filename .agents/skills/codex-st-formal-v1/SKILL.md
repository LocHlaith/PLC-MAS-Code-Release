---
name: codex-st-formal-v1
description: Run the PLC-MAS intent agent with integrated local PLCverif proof and browser-based PLCModelChecker verification. Use one frozen candidate and contract for both skills, then collect native evidence and website checks into a single assessment without modifying codex-st-intent-v1.
---

# Generate, compile and verify with both tools

Work in the PLC-MAS checkout containing `agents/codex-st-formal-v1/runner.py`.
Read its `README.md`. Preserve `agents/codex-st-intent-v1` and historical scores.
The final agent orchestrates two verification skills, not just the website.

1. Select the requested model, platform, tasks and clarification policy. Run
   the new runner with a fresh run ID and configuration. Answered generation
   in the original paired configurations requires its matching completed
   no-answer planner source. Independent `hidden-answered-*` and `visible-*`
   configurations instead use fresh planning through `experiment.py`.
   Planner/coder stay tool-free; only visible conditions receive the public
   formal rules, and no condition receives private tests.
   Do not run every model condition when only one candidate is requested.
2. For every compiled candidate, open `<task>/formal/handoff.json`. It freezes
   the original solution, source, full public contract and shared semantics,
   and bundles both `plcverif-blind-verify` and `plcmodelchecker-web`. For an
   existing compiled candidate, create that same job with `verification.py
   prepare`; do not regenerate the program. Never read reference solutions,
   solved proof packages or private tests to complete either route.
3. Execute the **local PLCverif route** with the bundled local skill:
   - TIA SCL can use the frozen source directly. For CODESYS or any adapted
     input, create an explicit SCL binding and `binding.md` explaining its
     source correspondence. Retain all original types, arrays, branches,
     initialization, arithmetic and scan behavior or account for each change
     mathematically. Merely renaming ST to SCL is not a translation proof.
   - Call `verification.py local-kit` with a fresh directory outside the
     repository, plus `--candidate` and `--binding` when needed. This reuses
     the existing blind exporter and verifies the same frozen contract. The
     kit seals the original source and binding argument when adapted. Perform
     local verification within that kit and configured existing tools; its
     native instruction still requires candidate-specific monitors/proofs.
   - Follow the local skill to build the package, run the existing PLCverif
     engine, inspect `report` and `pack` the run. Review the complete original
     source-to-model argument, any binding, property coverage and termination.
     For a negative result, review a reachable trace against the original code;
     a failed abstract lemma is insufficient.
   - Import the packed run with `verification.py collect-local`. Supply a
     written review and `--review-complete` only after those obligations are
     discharged. This is an explicit mathematical review claim; hashes do not
     machine-check it. Pending review leaves an otherwise positive result
     UNKNOWN. If tools or a sound binding are unavailable, use `local-status`
     to record BLOCKED/ERROR/UNKNOWN and its concrete reason.
4. Execute the **website route** with the bundled web skill against the same
   original `candidate.st` and `task.json`. Attempt it even when local checking
   times out or is unsupported. Save the attempt at `output_directory`; copy
   the source byte-for-byte and the task as `contract.json`. Save exact
   submitted properties, terminal output, method/bounds, covered IDs and
   traces. Include `web-evidence.txt` and fingerprint all evidence in
   `web-result.json`. Record a browser blocker without claiming submission.
5. Run `runner.py --formal-report RUN_DIRECTORY`. The unified report retains
   both routes. A website pass alone is not a complete proof. A reviewed native
   proof can establish PROVED; a confirmed original-program counterexample
   establishes DISPROVED. A native proof and confirmed website counterexample
   produce CONFLICT and require inspecting source bindings, numeric/scan
   semantics and property translations. Do not vote between tools or silently
   discard their disagreement. `execution_complete` records whether either
   route still has pending work.

Do not stop at kit creation when the required tools are available. Both routes
belong to one verification role after generation has frozen the candidate;
full-contract disclosure is confined to that role. A user-requested repair
creates a new candidate and both new attempts under the same contract. Record
formal-feedback disclosure separately from the original hidden-specification
generation experiment; never revise its candidate or score in place.

For unattended CODESYS batches, `worker.py` implements the local role using
structured proof proposals followed by trusted file writing, blind export,
native execution and a fresh review call. It preserves all three possible
attempts and records the website's concrete preflight blocker when a browser
session is unavailable. Qualify the installed CLI and compiler before batch
launch; `start.ps1` launches the prepared queue without logging out GPT.
