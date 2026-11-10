# PC-003: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Pattern starts at zero. Reset wins; otherwise an Advance edge cycles the reachable values 0,1,2,3,4 back to zero. Lamp decoding uses the updated Pattern and exactly matches the two membership conditions for each lamp. PrevAdvance updates before arbitration, so blocked edges are consumed.

## Invocation termination

Loop-free; phase transitions are constants in 0..4.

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
