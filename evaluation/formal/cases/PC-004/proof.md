# PC-004: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

prevSample updates on every call. Reset clears statistics. A sampled invalid observation increments only ErrorCount below 65535 and preserves extrema/validity. A first valid sample installs both extrema and HaveValid; later samples compute min and max and preserve ErrorCount. Nonsampling calls contain no output assignments. These cases partition the contract guards.

## Invocation termination

Loop-free; ErrorCount increments only below UINT_MAX and valid latency is 1..60000.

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

## One-step induction

The contract transition is proved for every typed preceding public statistic, including all UINT count values. The only additional retained state is prevSample, equal to the observer input history. Both histories start FALSE and the native post-relation checks their unconditional update. The stronger arbitrary-statistic step avoids enumerating all possible extrema and count histories.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
