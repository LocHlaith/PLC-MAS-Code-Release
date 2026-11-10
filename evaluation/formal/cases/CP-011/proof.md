# CP-011: station acknowledgment after arrival

The native invariant compares the unchanged full source with an independent
CASE observer for P00-P05 of the current fixed contract. The source/harness
fingerprints in the plan delimit this argument.

Initially q=0, all public outputs and acknowledgment histories are FALSE,
and ModeValid=FALSE. The observer's seen=FALSE excludes a first-call mode
change, so the first invocation processes its actual mode normally. Native
initialization checks include all of these source fields. Thereafter
ModeValid is TRUE and ModePrev equals the preceding input mode.

An actual mode transfer has priority over every movement/confirmation and
sets q=0 and all commands FALSE on that call, establishing P01. A stable
manual call keeps q=0 and applies the two opposing-button conjunctions,
establishing P02 and suppressing conflicting directions. Neither branch
prevents acknowledgment history from updating.

In automatic mode the single IF/ELSIF chain reads the entry q and makes at
most one transition. At phase 0, SensorA and a fresh ButtonA edge start
travel. SensorB stops that travel into phase 2. Only a subsequent ButtonB
edge can then authorize travel to C: a ButtonB edge coincident with arrival
was consumed during phase 1 and cannot complete phase 2 on a held button.
SensorC similarly stops into phase 4, whose ButtonC edge enters completion.
Completion waits for SensorC removal before returning to phase 0. These are
exactly the six CASE observer guards for P03, not another execution of the
candidate. The post-call q relation is checked natively.

Post-phase output decoding gives forward only in phases 1,3, reverse FALSE,
and completion only in phase 5, proving P04. All mode branches satisfy P05.
Mode and all three button histories update unconditionally after every
branch, including a mode transfer, manual operation, waiting and travel.
The native invariant checks each history against the current input before
the observer advances its own histories. The initial relation and checked
post-relation therefore lift to every input sequence, including stale
acknowledgments held through a mode transfer.

Every executable statement is covered by these branches, output equations
or history copies. q remains in 0..5, no numerical operation can overflow,
and the source is loop-free. Native satisfaction and the stated complete
correspondence establish P00-P05 with no restrictions on Boolean inputs.
