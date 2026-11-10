# PC-013: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Owner starts zero, LastOwner four and grants FALSE. Reset restores that arbitration position. Disabling revokes the owner and records its identity. While owned, withdrawal or a Release edge frees it for a later invocation; no replacement is granted in the release call. While unowned, one of four literal CASE branches lists the cyclic successors of LastOwner and selects the first requesting client. A successful grant updates LastOwner. Four literal assignments derive each Grant[i] exactly from Owner=i.

## Invocation termination

All four cyclic CASE branches are finite; literal request/grant indices lie in1..4. Owner remains in0..4, so no loop or dynamic-index obligation remains.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02, P03, P04, P05.

## Explicit native types

Make the range-preserving USINT-to-INT conversion explicit for array indices in 1..4. These casts preserve the values established by the source bounds.

## Final loop-free implementation

Expand the four cyclic request orders and four grant cells explicitly. Each CASE lists the successors of LastOwner in cyclic order; its first TRUE request wins. The same LastOwner/Owner/history recurrence and release-call gap hold without dynamic array access or runtime loops. Every source path is finite.
