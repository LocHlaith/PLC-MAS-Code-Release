# PC-006: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

LeftOffTicks and RightOffTicks initialize to ten. At entry the run outputs are the prior outputs; the two update branches therefore implement the independent off-time recurrences. Invariant 0..10 means the temporary increment is at most 11, before clamping. Post-update opposite counters gate direction commands. Conflicting requests suppress both outputs and set Conflict. No canceled request is stored.

## Invocation termination

Loop-free; counters remain in 0..10 and their temporary values fit the declared types.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02, P03, P04.

## One-step induction

The two private off-counters equal their independent observers and lie in 0..10. Both start ten. Previous run commands are unrestricted in this stronger step; all actual reachable outputs are included. Closure explicitly checks both counter equalities and bounds; the output properties enforce mutual exclusion on every successor.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
