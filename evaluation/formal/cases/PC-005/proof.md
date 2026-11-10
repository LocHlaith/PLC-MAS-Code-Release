# PC-005: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Frames starts at zero and remains in 0..4. Reset clears exactly 20 cells and count/finished. A fresh Tick with Frames<4 writes the five cells numbered 5*entryFrames+1..5*entryFrames+5, preserves all others, then increments count. Finished becomes TRUE exactly at count four and persists until reset. lastTick always updates, including reset.

## Invocation termination

The source is loop-free:20 literal reset cells and four branches with five literal capture cells. All accesses lie in1..20 and the frame increment is at most4.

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

Expand the fixed twenty-cell reset and four five-signal capture destinations into literal array accesses. The explicit finite clauses are the same elementwise transition; no runtime loop or dynamic array access remains. All writes are within the stated fixed bounds.
