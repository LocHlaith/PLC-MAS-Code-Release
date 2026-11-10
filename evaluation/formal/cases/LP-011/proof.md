# LP-011: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Each BYTE is converted to UDINT and multiplied by its exact positional weight1,256,65536 or16777216. The two branches assign these weights in the requested wire order. Each product and partial nonnegative sum is bounded by2^32-1, so the weighted value is exact and cannot overflow. Bytes is never written, and the harness checks both sampled values and candidate input copies.

## Invocation termination

Loop-free; bounded unsigned weighted products, sums and assignments.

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

## Fixed-size implementation

Assemble disjoint unsigned byte slices with exact weighted sums instead of platform-overloaded shift calls. The explicit finite clauses are the same elementwise transition; no runtime loop or dynamic array access remains. All writes are within the stated fixed bounds.
