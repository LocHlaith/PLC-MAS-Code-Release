# PC-008: arbitrary-state conveyor induction

The native lemma checks one complete call from an arbitrary related prestate.
It retains all source types, complete control flow, and full UINT delivery
counters. Only the two constant 1..3 loops are expanded and the three variable
array accesses are expanded into their three literal alternatives. For a
latched destination in 1..3 exactly one alternative denotes the original cell;
the alternatives preserve the selected read, selected saturated increment,
and all other cells. The original reference remains unchanged.

## Initial and inductive state relation

At every call boundary State is in 0..3; d is in 0..3; t<=500; u<=200.
State=1 implies d in 1..3 and t<500; State=2 implies d in 1..3 and u<200.
StartPrev equals the previous sampled Start, initially FALSE. Delivery counts
are arbitrary UINT values. Default source initialization gives State=d=t=u=0
and all outputs/counts zero/FALSE, so P00 and the relation hold initially.
The lemma seeds precisely this domain and checks the complete post-relation,
all outputs, both timers, destination and edge history. Output command values
at entry are irrelevant because every source route overwrites them; previous
Delivered values are explicitly seeded and their exact postvalues checked.

## Specification partition and integer safety

The independent observer uses a CASE on pre(State), with reset and permit
override before the case. Reset clears every field; lost permit faults and
holds destination/timers/counts. Idle accepts only a sampled rising edge with
PartPresent and destination 1..3, latching that destination with timers zero.
Travel uses only the latched arrival. Arrival succeeds even on the last allowed
call and does not charge a tick. Otherwise old t<500, so t+1<=500 fits UINT;
the independent timeout guard old t>=499 is equivalent to new t>=500. Unload
similarly gives completion priority, increments only its selected count up
to 65535, or advances old u<200 to at most 200 and faults at old u>=199.
All inactive fields retain their old values. Fault remains latched. Every
post-command is checked against the new state/destination, including overrides.
These cases establish P01-P06 and consume Start on every invocation.

No UINT addition is evaluated outside its representable range: timer guards
follow the stated relation and the delivery increment is guarded by <65535.
The exact loop expansions have three writes each and the original INT loop
index visits 1..3 with exit 4. Every original indexed feedback/count access
occurs only in State 1 or 2, whose pre-relation gives d in 1..3. All calls
terminate, all indices are in bounds, and the checked post-relation supplies
the next induction step. The proof covers arbitrary Destination USINT values,
all full-width delivery counters and every input/history sequence.
