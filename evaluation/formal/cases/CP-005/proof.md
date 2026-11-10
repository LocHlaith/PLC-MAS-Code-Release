# CP-005: complete source induction

AgeTicks is in 0..500 and AccumulatedTime is a nonnegative signed-32-bit TIME.
Both start zero; Weld_Soft_Start_Active explicitly starts TRUE. The first
normal invocation still executes immediately. Every pre-age below 500 inhibits
the current invocation, clears debounce and then advances age. Thus invocation
501 is the first monitoring call. Emergency stop and a FALSE gap each clear
debounce while the independent power-up age continues advancing.

The reference compares a completed duration first, then the remaining duration
with 10 ms, and adds only when the addition is strictly below DebounceTime.
All subtractions/additions fit TIME. The independent harness computes the
mathematical min(DebounceTime, old_elapsed+10ms): if old_elapsed>TIME_MAX-10,
the minimum must be DebounceTime; otherwise its addition is representable.
It checks the actual private elapsed time, post age, inhibition and alarm for
every related pre-state and every positive TIME duration. Initialization plus
native closure proves the recurrence for all invocation sequences, including
changing DebounceTime. The source has no loops or external calls.

The exact reference, harness, specification and this argument are pinned in
plan.json. Native satisfaction is required. A failed seeded obligation alone
does not establish a reachable counterexample. Covered properties: P00-P03.
