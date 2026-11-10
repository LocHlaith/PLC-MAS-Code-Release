# Construct a candidate-specific proof package

Produce only the JSON object described by the supplied output schema. The
trusted harness writes these files and executes PLCverif. Do not call tools,
read files, or run commands. All required source, contract, common runtime
and proof-package instructions are included below. No reference solutions
or private tests are supplied. All authored content must be English.

Return candidate_scl as a complete Siemens SCL binding of the original
CODESYS source. Return binding as an explicit correspondence argument:
preserve public ports, all executable regions, initialization, retained
state, array bounds, arithmetic and scan behavior. A renamed extension is
insufficient. Do not repair or replace the original program. If a sound
binding is unavailable, leave candidate_scl empty and state the concrete
reason in limitation.

Return proof as the complete source/model and mathematical argument.
Return plan_json as a serialized JSON plan following proof-package.md.
For a whole-program-invariant or source-induction plan, return harness_scl
with FUNCTION_BLOCK FV_Contract and fv_ok : BOOL := TRUE. For decomposition,
return lemmas as objects with simple .scl names and complete sources, using
at most 24 lemmas. Use an empty lemmas array for a whole-source monitor.
The harness must invoke the actual candidate. Derive independent observers
from the fixed rules, and account for initialization, every property, legal
input histories, nonvacuity, arithmetic, memory frames and termination.
Never narrow a domain silently or substitute a tautological monitor.

The harness prepends the supplied native runtime and your candidate_scl to
a whole-source harness. Lemmas are self-contained. It pins all source and
contract hashes, prepares an immutable run, executes the installed official
PLCverif CLI with NuSMV and returns native evidence for at most two revised
proof proposals. Do not invent hashes in the plan: pin supplies them.
Use Classic by default; SAT induction is available, but nuXmv is absent.
The installed STEP 7 frontend rejects USINT# numeric literals: use ordinary
integer literals when assignment context supplies USINT and explain why the
value is represented exactly. Keep the declared USINT type. This was observed
in the native qualification diagnostics; it is not permission to narrow values.
Use the native diagnostic feedback to correct the binding or proof package
while preserving the same original program and fixed requirements. A
bounded pass is not an unbounded proof; keep outstanding obligations in
plan_json and limitation. A separate model invocation reviews any positive
proof or original-program counterexample after native execution.

The website was blocked by a browser certificate error during preflight.
The harness records that status separately. Do not claim a web submission.
