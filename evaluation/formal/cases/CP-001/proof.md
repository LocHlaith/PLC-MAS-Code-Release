# CP-001: phase-owned confirmation edges

This proof applies to the exact reference and independent harness fingerprints
in the plan, under the current dataset contract. Each confirmation is a fresh
rising edge, including the finished acknowledgment. A button pressed before
its phase is consumed rather than replayed after phase entry.

The source starts with q=0, all outputs FALSE and all five confirmation
histories FALSE. The harness checks these initial source fields before the
first call. Its own phase and input histories have the same zero relation.
On every call the source evaluates a single IF/ELSIF chain against the entry
phase. The bottle sensor is a level only in phase 0. In phases 1..5 the guard
is current_confirmation AND NOT previous_confirmation, with the previous bit
still holding the preceding invocation's input. Each branch performs at most
one transition, so even simultaneous edges cannot skip a stage. A missing
phase-owned edge holds q. Reachable q values remain 0..5 and require no
machine arithmetic.

The independent observer expresses P01 as a CASE over its entry phase and
fresh edges from its own input histories. The invariant checks source q
against that observer after every call. It also checks each source command
against the post-phase equations P02 and all ten pairwise exclusions P03.
Initial source phase/outputs establish P00. Histories update unconditionally
at the source tail, and the invariant checks all five equal their current
inputs before updating the observer histories. Thus the post-call relation
is strong enough for induction over arbitrary future input sequences,
including held, simultaneous and out-of-phase confirmations.

All source statements are either the bounded phase selection, five output
decodes, or five unconditional history copies; all are covered above. There
are no loops, array indexes or arithmetic operations, so every invocation
terminates. PLCverif checks the unchanged full reference, not an abstraction
or a comparison with another candidate. Native satisfaction plus this state
correspondence establishes P00-P03 for every possible Boolean input sequence.
