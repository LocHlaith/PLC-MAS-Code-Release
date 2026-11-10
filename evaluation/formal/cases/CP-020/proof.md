# CP-020: workflow and latched temperature

The single native lemma retains the complete source control flow and projects
each temperature storage field onto one arbitrary bit. Its only source changes
are four REAL-to-BOOL declaration projections, two replacements of the same
100<=weight<=200 predicate by an arbitrary Boolean, the single temperature
calculation by an arbitrary result bit, and five zero assignments by FALSE.
Every other executable statement is retained. The exact source and generated
lemma are pinned in plan.json.

## Complete control and history

The independent specification observer has phases 0..9 corresponding to idle,
travel-to-wash, wash, travel-to-weight, weigh, travel-to-fire, fire,
travel-to-output, done and reject. Its CASE uses only the entry phase and
current feedback, so it allows exactly one phase transition per invocation.
The native invariant checks the entire source phase, all four commands, mode
history, first-call handling and both public/private temperature bits against
that observer. Mode transfer aborts for one call; manual opposing directions
suppress each other. Rejection persists until removal and completion persists
until output removal. The source is loop-free.

## Numeric predicate and computed value

For every finite REAL weight, comparisons with 100 and 200 correctly classify
the accepted closed interval. Subnormals are outside that interval, so a target
flush-to-zero mode cannot move an input across these boundaries. On the
accepted interval the subtraction weight-100 is exact by Sterbenz's lemma:
the operands are within a factor of two. Multiplication by the binary power
0.5 is exact and stays normal (or zero). The only possible significant rounding
is the addition to 500 and final REAL storage. A conservative absolute error
bound is one binary32 spacing on [500,550], namely 2^-14. This is smaller than
the minimum allowed REAL output tolerance, 1e-4+1e-6*500 = 0.0006. Promotion to
LREAL before final storage cannot violate that conservative bound. No
intermediate overflow or subnormal arithmetic occurs in an accepted calculation.

## All temperature bits and invocations

No guard reads temperature storage. Each temperature assignment is either a
copy, zero, or the one computed value above. Projection onto an arbitrary bit
commutes with copy and zero. For a concrete calculation choose the arbitrary
native input bit equal to that bit of its actual rounded result. Because the
native lemma holds for every such bit sequence, it proves every control route,
exact hold, reset and public/private copy equation for all 32 bits. The numeric
bound above discharges the newly calculated-value requirement separately.
The native bit invariant is stronger than a tolerance check on held outputs.

Default q/temperature/history/output initialization matches the observer.
Post-source phase/history and temperature correspondences are checked in the
native invariant, so induction over invocations lifts the bit/control result
to the complete unchanged source. All instructions and source fields have been
accounted for. This establishes P00-P04 under the original finite input domain;
no candidate implementation is used as an expected-output oracle.
