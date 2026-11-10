# PC-009: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

Leak has highest priority, closes the valve, latches cause 1 and clears timers. An old alarm clears only on fresh acknowledgement with LowLevel FALSE; every other alarm call preserves its cause. Otherwise loss of LowLevel clears debounce/open time, closed-valve demand counts to 20, and an already open valve times 3000 later calls before cause 2. Saved acknowledgement/valve/alarm values are assigned every invocation.

## Invocation termination

Loop-free. Debounce temporary value<=21 and open-time value<=3000, after which the alarm branch stops further increments.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02, P03, P04, P05, P06.

## One-step induction

Relate both timer counters, previous valve/alarm and acknowledgement history to their observers. The timer ranges are 0..20 and 0..3000; an open valve has elapsed<3000, and an alarm cause is 1 or 2. Initial zeros satisfy the relation. Native closure checks every component, including the alarm-cause and timeout boundary facts.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
