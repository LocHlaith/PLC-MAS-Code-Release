# PC-010: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

prePump and preStarts capture preceding outputs. e advances the active on/off counter with caps 200/100. Permit loss immediately stops; an old running pump persists with a request or until minimum on-time, and an old stopped pump starts only with a request and sufficient off-time. A transition resets the newly active elapsed counter to zero. Starts increments only on a rising pump output and saturates at 65535.

## Invocation termination

Loop-free; elapsed counters remain within their caps and Starts increments only below its type maximum.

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
