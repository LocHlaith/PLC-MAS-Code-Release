# PLCverif proof-package interface

Use this reference while constructing the package. It contains engine
interfaces and proof obligations, not a solved PLC task.

## Fixed inputs

Read the one task from the JSON file named by `handoff.json:task_file`.
`prompt` is the original question. `formal_specification` contains the fixed
version, conventions, properties and trace contract. The shared documents
define call boundaries, observers, timing, types, tolerance and initialization.
The kit intentionally omits interpretation alternatives, examples, private
tests and their expected results.

`evaluation_prompt_sha256` retains the trusted evaluator's original full-record
identifier, including its undisclosed test package. It is not a hash of the
redacted JSON. Do not recompute or replace it. The runner separately seals the
actual redacted task snapshot. A proof produced here can be prepared against
the same original contract in the full repository because its contract ID
and candidate bytes are unchanged.

Current means 48 unchanged 2.0 tasks and CP-008/CP-009 numerical errata 2.0.1.
Use the actual supplied conventions; do not import the discarded global 2.1
requirements or its magnitude-scaled numeric allowance. CP-018 permits the
approved concrete scalar-type FIFO binding. Explain its port mapping, positive
DINT capacity and nonoverlapping Item/Buffer storage, without reading a FIFO
reference template. Derive its storage invariant from the submitted code.

## Whole-source or related-state monitor

`harness.scl` supplies a function block named `FV_Contract`, with a Boolean
output `fv_ok`. PLCverif chooses its input ports nondeterministically, calls
it repeatedly, and checks `instance.fv_ok` as an invariant. The candidate's
actual executable body is included unchanged before this harness.
The monitor flag is checked in the model's initial state too: initialize
`fv_ok` to TRUE and explicitly check P00 against candidate storage before
the first candidate call, rather than hiding initialization in that flag.

The harness must invoke the candidate and implement an independent observer
of the task. Save entry values before calling the candidate where pre-state
or edge/history predicates require them. Constrain only the stated input
domain, account for reset/error priority and check every required post-state
predicate. Private candidate names may be bound explicitly; they are not
part of the public interface. Show that the invariant is nonvacuous and that
each restriction follows from the supplied rules. Do not replace arithmetic
or loops with samples or an expected-output reference algorithm.

Admit only legal input traces. Wrapping a postcondition in a one-call domain
implication does not undo state changes from earlier illegal inputs. Use
valid input constructors or justify an exact skip/stutter projection.

For `source-induction`, arbitrary initial related states overapproximate a
concrete invocation. Prove initial correspondence and closure separately;
explain how each arbitrary state/input represents a concrete execution.
A failed step can be spurious until reachable from a legal initialization.

Native `plan.json` fields:

| Field | Meaning |
| --- | --- |
| `kind` | `whole-program-invariant` or `source-induction` |
| `covered_properties` | Actual property IDs covered by this package |
| `native_semantics_complete` | Set true only after accounting for every omitted/modelled source behavior |
| `termination_argument` | Finite bounds/ranking functions for all candidate and harness loops |
| `observer_definitions` | Optional explanation of observer state and its relation to the contract |
| `missing_obligations` | Outstanding work; an incomplete proof must remain UNKNOWN |

The `pin` command adds the exact candidate, contract, proof and harness hash
fields. It does not add coverage, certify review or set semantic completeness.

Start with default Classic checking. Optional `solver: "sat-induction"`,
`max_k` and `sat_timeout_seconds` request unbounded invariant induction on
the unchanged generated model after a clean Unknown front-end result.
An explicit invariant proof is required. For Ic3 use `algorithm: "Ic3"`
and a configured nuXmv binary. Keep raw front-end/backend outcomes visible.

## Decomposition

Use `kind: "decomposed"`, `covered_properties`, `termination_argument`, and
a nonempty `lemmas` list. Each entry supplies a simple `file` basename within
`lemmas/`, optionally `timeout`, `solver`, `max_k` and `sat_timeout_seconds`.
`pin` fills every lemma's `sha256` and the candidate/contract/proof hashes.
Each lemma is a self-contained native SCL input with `FV_Contract.fv_ok`;
the runner does not prepend the candidate or runtime to lemma files.

`proof.md` must reconstruct the whole candidate from those native obligations:

- Map each concrete field and executable region to an exact native region
  or an explicitly discharged mathematical obligation.
- State and establish initialization and the induction invariant. Account
  for all branches, array cells, frames, arithmetic operations and loops.
- For bit projection, prove that guards are independent of opaque data bits
  and that copy/zero operations commute with projection over every bit.
- For arithmetic abstractions, prove the concrete value/error/range and that
  every concrete transition instantiates the abstract inputs. Do not infer
  a numeric theorem from an arbitrary Boolean result witness.
- For arbitrary capacities, prove bounds, wraparound and ranks parametrically;
  one small buffer is not a proof of every capacity.
- Associate every required property with its complete argument and relevant
  native evidence. A lemma named after a property is insufficient.

These source/model and mathematical arguments require substantive review.
The runner verifies pinned files, property coverage and native obligations;
it cannot determine whether a prose argument is sound. For a material
abstraction, obtain an independent review when available, or explicitly
leave the overall review pending. Do not certify a tautological `fv_ok`.

## Tool failures and evidence

Keep parse/model errors as errors. The common runner includes the called
dependency closure of the installed official `builtin.scl`, not an alternate
PLC implementation. Diagnose unsupported syntax against the candidate's
declared dialect before changing anything. An explicit adapted source needs
its own reviewed correspondence and hash; it is a different candidate input.

Some PLCverif invariant-output combinations report Error even when backend
stdout contains true. Do not reinterpret that stdout as a proof. For a small
finite lemma, retry the default Classic CTL configuration in a new work item.
For a slow genuine invariant, try the supported induction path or reduce it
with a justified abstraction; a larger timeout alone does not reduce state.

The run retains typed original CFD/CFI models, generated checker input, native
reports/logs and execution receipts. `report` audits their hashes, including
child lemma receipts. `pack` keeps readable manifest/result JSON and seals
the remaining exact bytes in one evidence ZIP. Diagnose and retry in fresh
directories; do not edit a prepared work item or overwrite a failed attempt.
