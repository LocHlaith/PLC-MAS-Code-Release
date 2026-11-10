# LP-010: latched curve, exact holds and completion

The native model retains the complete source arbitration, segment, busy/done/
error and request-history logic. It projects points/output onto an arbitrary
bit, replaces the pure configuration predicate by an arbitrary Boolean,
replaces the one interpolation expression by its actual result bit, and
replaces uTick<latchedDuration by an arbitrary end-of-segment flag. The three
endpoint accesses expand into an equivalent CASE for segments 1..3. Duration
values and every latched point/configuration copy/frame remain in the native
model. The independent observer checks all outputs and latched fields, segment
and unconditional Start history, including pause, idle and invalid-start holds.

## Configuration and exact integer clock

The original validation is precisely all four finite points in [-1000,1000]
and three UINT durations in 1..60000. Its comparisons are at normal nonzero
boundaries, so subnormal inputs cannot change validity. Valid start latches
the entire configuration and sets segment=1,tick=0. No later input change can
modify these stored fields while busy. Reset clears them. Native bit/value
copy equations lift to the full four LREAL and three UINT entries.

While busy, 1<=segment<=3 and 0<=tick<acceptedDuration[segment]<=60000.
An unpaused advance evaluates u=tick+1<=duration, hence UINT arithmetic fits.
The actual abstract end flag is exactly u=duration. Before the end, tick=u
preserves the invariant. A nonfinal end increments segment and sets tick=0;
the next latched duration is positive. A final end stores tick=duration and
clears Busy. Reset and accepted start establish the same bounds; pause/idle/
invalid-start paths contain no tick update. These are all five source Tick
assignments and all three source Segment assignments. Every invocation is
loop-free. The remaining sum of segment durations minus completed active
ticks decreases by one per unpaused busy invocation, establishing completion
after exactly the three latched durations, independent of pause length.

## Arithmetic and all output bits

For an intermediate point, |p|,|q|<=1000, 1<=u<=d<=60000. UINT-to-LREAL
conversion is exact. The source evaluates p+(q-p)*u/d. Its difference is
bounded by 2000, product by 1.2e8 and quotient by 2000; no overflow or zero
division is possible. Standard binary64 per-operation rounding yields a
conservative absolute error below 1e-10. Input/result subnormal flushing can
add at most a constant multiple of 60000*2^-1022, still far below 1e-6.
Thus every computed value meets the released absolute tolerance, including
cancellation. Endpoint assignments and all pause/idle/error holds are exact
copies, independently checked by the native bit equations.

For a concrete invocation supply the model's configuration flag, end flag
and calculated bit from these exact predicates and the actual interpolation
result. Guards do not inspect a point/output bit, so bit projection commutes
with every remaining copy/zero operation. Native satisfaction for all bit
sequences, together with the clock and arithmetic arguments above, lifts to
all 64 bits and every original property P00-P05. Initialization and the checked
post-state/history relation complete invocation induction. No original input
domain or strict hold has been weakened.
