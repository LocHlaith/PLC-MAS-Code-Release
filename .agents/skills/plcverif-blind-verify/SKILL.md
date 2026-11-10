---
name: plcverif-blind-verify
description: Verify a supplied PLC candidate against a fixed PLC-MAS task contract using the existing PLCverif proof-package architecture, without reference implementations, solved proof packages or test answers. Use for candidate integration and verification after code generation.
---

# Verify a PLC candidate without reference answers

Take a task ID, fixed contract, supplied Siemens SCL candidate and installed
tool paths. Return the candidate-specific proof package, native evidence and
an assessment. The candidate is the program under examination; reference
solutions and their completed proofs are excluded.

## Obtain an isolated work item

When working inside a blind kit, start from `handoff.json`. Work only within
that kit and the configured tool installations. Do not search parent folders,
Git history, remote repositories, other candidates, solved case directories
or previous result archives. The supplied formal specification is visible;
private test answers are not needed.

If the handoff includes `source_binding`, read its sealed original source,
artifact and correspondence argument as well as `candidate.scl`. Discharge
that relation in the source proof before lifting a native conclusion to the
original program; a reachable negative trace also needs original-source review.

For the existing TIA generation pipeline, the caller can pass the selected
attempt's `tia/candidate.scl` directly. If only a TIA `solution.json` is
available, the caller first serializes it with the existing
`evaluation.tia.adapter.render_solution`; that is not a CODESYS translation.

If only the full repository is available, a trusted operator must export a
kit before giving the task to the verification agent:

```text
python -m evaluation.formal.blind export --task TASK_ID --candidate NEW.scl --output OUTSIDE_REPOSITORY
```

The exporter copies an explicit allowlist: supplied candidate, question,
public formal rules, shared semantics, common runner, empty proof entry and
this skill. It excludes reference source, solved monitors/lemmas/proofs,
private tests, results and Git metadata. `--entry-point NAME` records a
different submitted entry name; explain its public-port binding in the proof.
`--contract-version 2.0` selects the frozen baseline at export time; the
default is the current dataset. Inside the kit the selection is fixed: use
the runner's default profile and do not select historical 2.1.

For a genuine blind experiment, grant the worker access only to the kit and
tools. The exporter and these instructions do not impose filesystem or
network permissions. Keep the original handoff manifest with the evaluator.

## Build and execute the proof

1. Run `python -m evaluation.formal.blind check --directory .`. Read the
   `task_file` from `handoff.json`, `datasets/EXECUTION_CONTRACT.md` and
   `datasets/FORMAL_SPECIFICATIONS.md`. Freeze the property IDs, domains,
   reset/edge/history rules, numeric policy and recorded contract hash.
   If question and rules conflict, report a concrete witness to the owner;
   do not revise the fixed rules inside a candidate verification.
2. Read the supplied `candidate.scl` and any sealed `source_binding` inputs to
   map public ports, private state, initialization, loops and called functions. Preserve
   its bytes. If the input is CODESYS-only ST or an incomplete snippet,
   identify the missing dialect/interface binding; do not silently replace
   it with a different program. The runner consumes Siemens SCL.
3. Read proof-package.md (`references/proof-package.md`). Create `proof/`
   containing `plan.json`, `proof.md` and either `harness.scl` or `lemmas/`.
   Prefer a whole-source monitor. Use related-state induction or mathematical
   decomposition when actual state size, unsupported semantics or numeric/
   parametric reasoning requires it. Derive the observer from the rules,
   rather than copying candidate decisions as its expected behavior.
4. Account for every property and every executable source region. Review
   the source-to-model relation, initialization, induction closure, arithmetic
   ranges/errors, memory frames and termination. Hashes identify that work;
   they do not prove it. Keep unresolved obligations explicit.
5. Pin the files and create a fresh immutable work item:

   ```text
   python -m evaluation.formal.blind pin --directory . --package proof
   python -m evaluation.formal prepare --task TASK_ID --candidate candidate.scl --proof-package proof --output runs/attempt-01
   python -m evaluation.formal run --work runs/attempt-01 --tools TOOLS.json
   python -m evaluation.formal report --directory runs/attempt-01
   ```

   Set `TOOLS.json` from `evaluation/formal/tools.example.json`, using existing
   PLCverif CLI, Java25 and NuSMV/nuXmv installations. Do not install another
   verification stack to work around an unsupported case. NuSMV is the
   backend for the model produced by PLCverif.
   If scratch writes must also stay inside the kit, set process-local
   `TEMP`/`TMP` to a kit scratch folder before running; the engine uses the
   platform temporary directory for its isolated PLCverif workspace.
6. Review the native conclusion together with the complete source argument.
   A failed arbitrary induction seed or isolated lemma is not automatically
   a reachable counterexample. An explicit unbounded induction conclusion
   can prove an invariant; reaching a finite bound cannot. Preserve tool
   errors and timeouts. Follow the specific diagnostics in the reference.
7. Run `check` again, then `python -m evaluation.formal pack --work runs/attempt-01`.
   Deliver the package and packed evidence. For a repair authorized by the
   user, use a new candidate/export and fresh attempt; retain the same task
   contract. Never weaken a property to obtain a pass.

## Report the outcome

State the task/version/contract hash and candidate hash, the runner verdict,
native obligations, source-proof review status and any remaining obligation.
Distinguish PROVED, DISPROVED, UNKNOWN and ERROR. When a complete mathematical
or source/model argument is still unreviewed, report the overall assessment
as UNKNOWN even if the runner says PROVED. Do not present a written proof as
a machine-checked theorem. A correct integration may conclude that the
candidate is wrong or that verification remains open.

Return paths to `proof/`, the run's `manifest.json`, `result.json` and
`evidence.zip`, plus any reachable counterexample. Do not run the generation
agent again, rewrite the candidate or publish/merge changes unless requested.
