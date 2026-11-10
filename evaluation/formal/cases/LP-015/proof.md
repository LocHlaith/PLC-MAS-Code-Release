# LP-015: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

The four masked shifted words are the four nibbles, each in 0..15. Error is exactly the disjunction of a digit above nine. Invalid digits force zero; valid digits yield the decimal weighted sum, at most 9999. DINT intermediates and the final UINT conversion therefore fit.

## Invocation termination

Loop-free; fixed shifts and bounded digit arithmetic.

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

## Explicit native types

Make the 16-bit shift input extension and output truncation explicit before nibble masking. These casts preserve the values established by the source bounds.
