# CP-019: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

running initially FALSE and j=0. Under the mutually exclusive mode assumption, abort/manual/automatic branches partition legal inputs. Mode transfer always resets running and index. Automatic completion is chosen from the entry index j0; waiting consumes only a fresh Start, and running advances at most once to (j0+1) mod 8. Single-step stops after every completion, single-cycle stops at wrap, continuous mode repeats. Command decoding uses the committed running/index and suppresses the matching active limit. Every mode and Start history updates on all paths.

## Invocation termination

Loop-free; j stays in 0..7 and j+1<=8.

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
