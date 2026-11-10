# PC-002: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

prevButton starts FALSE and is assigned Button after every branch. Reset or unavailable clears Requested; otherwise a fresh edge toggles its preceding value, and no edge preserves it. Thus an edge sampled while unavailable/reset cannot replay on recovery. Requested initially FALSE establishes P00 and invocation induction.

## Invocation termination

Loop-free; only Boolean assignments.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02.
