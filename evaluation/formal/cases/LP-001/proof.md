# LP-001: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

diff is the masked XOR. After the first j fixed bit clauses, MismatchCount is the number of set bits at positions0..j-1. The next clause tests exactly position j and increments if and only if it is set. Induction over the32 literal clauses gives the full population count in0..32. Match is exactly count=0, including a zero mask.

## Invocation termination

The source is loop-free, with32 fixed bit tests; every increment has a result in0..32.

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

## Fixed-size implementation

Count the fixed 32 bit positions explicitly, preserving the population-count invariant while removing overloaded shifts and runtime loop control. The explicit finite clauses are the same elementwise transition; no runtime loop or dynamic array access remains. All writes are within the stated fixed bounds.
