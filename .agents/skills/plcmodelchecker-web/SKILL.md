---
name: plcmodelchecker-web
description: Submit a supplied PLC program and its fixed properties to the PLCModelChecker website at verify.agents4ics.com using a browser, inspect the returned results, and save a scoped web verification record. Use after code generation when the user requests the teacher's online PLC checker.
---

# Check a PLC candidate on the website

Use https://verify.agents4ics.com/ as a browser-operated checker. This skill
does not install software or add a backend to the local PLCverif runner.
Take the supplied PLC source, task ID or requirements, and an output directory.
Submit that candidate, inspect the actual response, and return its evidence.

## Select the inputs

- Read the supplied program, entry point, public interface and dependencies.
  Do not regenerate it or replace its algorithm to make verification pass.
  Ask for missing source or an entry point only when it cannot be inferred.
- For PLC-MAS, use the caller-selected contract version; otherwise use the
  current public task record under `datasets/*/tasks.json`. In a blind kit,
  use `handoff.json` and its task file. Read the public question, formal
  specification and shared execution contract, excluding reference programs,
  solved proofs, private tests, other candidates and result archives.
- Freeze the original source bytes, task/version and contract before opening
  a run. Reuse those properties when a new candidate for that task arrives.
  A property may need syntax conversion; its meaning must remain fixed.

## Operate the page

1. Use the available browser-control tool and its documented APIs. Prefer an
   already accessible tab for the exact site. Preserve any existing user
   input by opening a separate tab when necessary. Inspect the live page;
   discover controls by their current labels instead of assuming selectors,
   button names, request URLs, property syntax or supported PLC dialects.
2. Read the page's instructions and examples before submitting. Identify how
   it accepts source and properties, how the entry point is selected, and
   whether it exposes initial state, scan/input assumptions, checker method,
   bounds and timeouts. Record unspecified semantics as unspecified.
   A browser certificate warning requires user takeover. Resume only after
   the user has opened the page. If the browser connection is unavailable,
   record BLOCKED; never claim a submission occurred.
3. Enter the complete candidate and required dependencies using the page's
   supported input method. Keep the original file. If the page requires an
   entry wrapper or dialect adjustment, save `submitted.st` separately and
   explain every adjustment and its semantic effect. Unsupported arrays,
   types, libraries or language features remain explicit limitations; do not
   silently shrink arrays, narrow inputs, replace floating point with reals,
   remove branches, or substitute a hand-written simplified algorithm.
4. Translate the fixed properties into the syntax documented on the page.
   Save the exact submitted property text and its mapping to the task's
   property IDs. Include the necessary reset, history, edge and input-domain
   assumptions. If the site generates properties, inspect them against the
   fixed contract: record omissions or changes rather than adopting them.
   If it accepts no custom properties, run its available built-in checks and
   state that scope explicitly; this cannot establish the full task contract.
5. Read the completed input fields back before submitting. Confirm that the
   candidate is complete and the properties/options match this attempt.
   Submit the requested check once, then observe the job until a terminal
   result or a concrete timeout/error. Do not duplicate a still-running job.
   Retry a transport failure once only after confirming no active job.
   Correcting a rejected property syntax is allowed in a new recorded attempt;
   changing the candidate requires the user's repair request.
6. Inspect every returned property result, diagnostics, warnings and available
   trace. Save visible result text and download reports/models/logs when the
   page offers them. A click, queued job or progress indicator is not a result.

## Assess and record

Keep website output separate from the claim about the original program:

- A reported pass covers only the properties, assumptions and method actually
  submitted. A bounded search with no counterexample is not an unbounded proof.
  A syntax check is not a functional verification result.
- For a reported failure, replay the returned trace against the original
  source and fixed contract. Check initialization, legal inputs, scan order,
  arithmetic and any binding changes. Mark a counterexample confirmed only
  when it witnesses a requirement violation in that original program.
- If submitting an explicitly requested simplified model, record the relation
  to the original source and the unresolved lifting obligations. A model pass
  alone does not prove the original candidate.

Create a fresh attempt directory containing the original `candidate.st`,
the public `contract.json` when supplied, exact `properties.txt`, and
`web-evidence.txt` with page observations, submitted options, terminal output
and the counterexample analysis. Include `submitted.st` only if it differs
from the original, plus any available downloaded evidence or screenshot.
Write `web-result.json` with these fields:

```json
{
  "site_url": "https://verify.agents4ics.com/",
  "recorded_at": "ISO-8601 timestamp with timezone",
  "task_id": null,
  "specification_version": null,
  "sha256": {"candidate.st": "...", "properties.txt": "..."},
  "submitted": false,
  "site_result": null,
  "assessment": "BLOCKED",
  "checked_property_ids": [],
  "missing_property_ids": [],
  "method_and_bound": null,
  "assumptions_and_adjustments": [],
  "counterexample_confirmed": false,
  "limitations": [],
  "evidence_files": []
}
```

Replace the example values with observed facts. Hash every submitted source,
contract, property and downloaded evidence file; retain the exact visible
site result. Use assessment WEB_PASS, WEB_FAIL, UNKNOWN, ERROR or BLOCKED.
An unexplained failure remains WEB_FAIL with an unconfirmed counterexample.
Do not fabricate a local runner `result.json`, execution receipt or PROVED
verdict from this web record. Finish with the website outcome, checked scope,
confirmed counterexample or concrete limitation, and links to the record.
