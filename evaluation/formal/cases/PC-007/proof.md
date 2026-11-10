# PC-007: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Store and Retrieve histories update on all paths. Reset clears all nine slots. Conflict changes neither occupancy nor selection beyond the required defaults. The fixed store IF/ELSIF chain examines9..1 and selects the greatest empty index; the retrieve chain examines1..9 and selects the least occupied index. Full/empty tests make each selection precondition true. Exactly one selected cell changes. The nine literal count clauses compute occupancy cardinality and Free=9-Count.

## Invocation termination

The source is loop-free. Selection chains and count clauses have nine fixed cells, all in1..9.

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

## Fixed-size implementation

Use explicit descending store selection and ascending retrieval selection for the nine fixed slots; preserve conflict and frame rules. The explicit finite clauses are the same elementwise transition; no runtime loop or dynamic array access remains. All writes are within the stated fixed bounds.
