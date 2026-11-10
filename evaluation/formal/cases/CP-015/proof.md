# CP-015: terminal draining and a fresh batch start

The current contract retains terminal drain state q=5 until an abort or a
fresh automatic-start edge. There is no inferred zero-level shutdown. The
plan pins the complete source, independent specification observer and this
argument to the current dataset contract.

The native invariant checks initial q=0, modeLatch=FALSE, all five commands
FALSE, notFirst=FALSE and every input history FALSE. The observer starts at
the same phase/recipe/commands, with no mode history established. The first
call therefore treats its supplied mode normally, matching the definition
of changed(mode).

On each call the source derives all six request edges from the preceding
inputs before selecting a branch. Emergency-stop loss or a real mode change
has first priority, clears q and modeLatch and deenergizes all five commands;
the CASE observer independently implements that P01 behavior. In stable
manual mode, q=0, the recipe latch holds, and each command is its preceding
value XOR its own button edge. The observer stores separate command bits,
not copies of candidate outputs, so its native comparison proves every
toggle/frame equation in P02 for all combinations of simultaneous buttons.

For stable automatic operation, qNext begins as entry q. Only a fresh start
in entry q=0 or q=5 changes it to 1 and captures the current processMode.
Otherwise the inclusive 50/80/100 integer threshold guards, the captured
recipe choice and the mixing completion move through the stated fill/mix
phases. A single IF/ELSIF chain commits qNext once, preventing stage skipping.
The observer instead uses a CASE on its entry phase, checking the identical
P03 recurrence plus the complete post-call recipe-latch relation natively.
levelSensor is signed INT; comparisons to 50,80,100 are exact and evaluate
no floating-point or integer arithmetic.

In q=5 every level, including zero and negative readings, holds q=5 when no
fresh autoStart edge occurs. The resulting output decode keeps D open. A
fresh start in q=5 closes D, opens A and latches the new recipe on that same
call; held starts and starts consumed during filling/mixing cannot restart
draining. Output equations for every automatic post-phase are checked as P04.

All input histories, prevOpeMode and notFirst update at the common source
tail after every branch, including a stop, mode change and manual toggle.
The native invariant checks them against the actual current inputs before
advancing its own histories. This supplies the induction relation for every
future call and prevents stale requests from reappearing on recovery.

Every executable source statement is covered by initialization, edge
definitions, the three control branches, finite phase/output equations or
unconditional history assignments. The source is loop-free, q stays in
0..5, no arithmetic can overflow and every invocation terminates. PLCverif
checks this full unchanged source, not a reduced input domain or an expected
output algorithm copied from a candidate. Native satisfaction plus the
stated correspondence establishes all P00-P04 for every declared input.
