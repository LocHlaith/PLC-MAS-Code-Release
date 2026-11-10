# CP-006: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

StartTimer starts at zero. Induction gives 0<=StartTimer<=500 and equality to the independent consecutive-valid-call observer: increment below 500, hold at 500, clear on either interlock loss. BLOWER_RUN is the post-timer equality. PrevRun records the actual last run output. A new run edge increments the UINT count only below 65535; all other branches preserve it.

## Invocation termination

Loop-free; capped timer and counter additions cannot overflow.

## Native obligation

PLCverif parses the unchanged reference together with `harness.scl`. Inputs
are sampled once; P00 observes initialization before the first invocation;
previous outputs are captured before calling the candidate. The harness checks
post-call outputs before updating its input histories. Any environmental domain
guard is accumulated over the entire prefix. The end-of-cycle invariant checks
all executable predicates; observer definitions in `plan.json` are constructed
by the stated recurrences. Native satisfaction and this source argument are
both required. A timeout or unsupported operation leaves the case open.

Covered original properties: P00, P01, P02, P03.

## One-step induction

The relation is StartTimer=observer b in 0..500, BLOWER_RUN=PrevRun=(b=500), and the native UINT count is the preceding public count. All are true initially. Seeded timer/count inputs cover every related state, including saturation. The post-relation explicitly includes the private timer and run-history assignments.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
