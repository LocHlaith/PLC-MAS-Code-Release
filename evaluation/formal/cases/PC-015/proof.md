# PC-015: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Activate/Deactivate histories start FALSE and update on all paths. Reset overrides everything. For entry states 0..2 a Deactivate edge has priority and enters deactivating with elapsed zero. Activation requires healthy and inactive feedback; activating prioritizes unhealthy, then success feedback, then the 100-call timeout. Active monitoring faults on either lost condition. Deactivation prioritizes cleared feedback over its timeout. Fault is absorbing until reset. Commands decode the post-state exactly.

## Invocation termination

Loop-free. elapsed increments only before a timeout transition, stays <=100, and resets on each newly started operation.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02, P03, P04, P05, P06, P07.

## One-step induction

The relation includes the state in 0..4, elapsed=observer time in 0..100, a strict time<100 in either waiting state, and both request histories. Initial state/time/history are zero/FALSE. Every post-state and timer/history component is checked in addition to all original outputs; feedback still precedes timeout at the exact boundary.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
