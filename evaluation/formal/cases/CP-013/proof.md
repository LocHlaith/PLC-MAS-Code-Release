# CP-013: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

DelayCounter starts at zero and equals min(3000, consecutive occupied non-purge calls). It clears immediately on absence or purge, and increments only below 3000. Fan output uses the updated counter. For legal mode 0..3, the CASE computes the four occupancy/energy adjustments in the contract; the final clamp leaves all those values unchanged. The sticky domain guard excludes a trace at its first illegal mode, as required by the environmental assumption.

## Invocation termination

Loop-free; timer stays in 0..3000 and adjustment in 0..4.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02, P03.

## One-step induction

The complete persistent state is DelayCounter, related to observer b in 0..3000. Both start zero. The native post-relation checks this equality and its bounds after each legal mode, while all public outputs are checked independently. No timer reachability enumeration is needed.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
