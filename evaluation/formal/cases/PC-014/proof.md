# PC-014: source composition

This argument applies to the exact `reference.scl` fingerprint in `plan.json`.
The native harness is a separate encoding of the fixed dataset predicates,
not a comparison against the reference implementation.

## State and requirement correspondence

phase starts zero and validHistory FALSE. Reset/invalid manual mode clear history and outputs. The first valid call or mode change sets phase zero; otherwise phase advances modulo 300,200 or100 for the selected program. The recorded mode includes manual ModeCode only when relevant. Lamp decoding uses the post-phase and exact half/open intervals; the assigned Error equals invalid manual selection. Mode histories update even on rejection.

## Invocation termination

Loop-free; phase<=299 and increment<=300, within its integer type.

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

Relate phase, validHistory and both sampled mode histories. The stronger phase bound 0..299 includes every reachable phase of all periods; modulo in the successor enforces the selected period without assuming a smaller preceding phase. Both histories are updated regardless of validity. Initial phase zero and invalid history satisfy the relation, and the native postcheck closes all components.

The additional harness inputs universally select a related pre-state. P00 is checked before seeding. The candidate executable body is unchanged. Under the stated domain, the native invariant checks every postcondition and the complete post-state relation. Initialization establishes this relation, and closure plus induction on invocations proves the original cyclic contract. A failed seeded obligation is not automatically a reachable source counterexample.
