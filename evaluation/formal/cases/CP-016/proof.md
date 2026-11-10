# CP-016: latched finite route and arbitrary related control step

The native lemma retains the complete source edge computation, phase CASE
(IF/ELSIF), sensor-selection chain, completion-selection chain, phase/index/
position updates, four unconditional edge-history writes and both command
equations. Its abstraction removes only the bounded route-capture loops and
replaces S[j] with the actual selected current/first/next route target. These
are arbitrary independent targets in2..5, not one chosen example route. It
seeds arbitrary related q,pos,j and edge histories and proves the complete
post-state and command equations in one invocation, so no long trace bound is
used to claim correctness. The observer is a separate CASE over the entry
phase and implements P01-P04 directly, including one transition per call.

## Initialization and latched-array correspondence

Default q=0, pos=1, j=0, all S cells zero and four previous inputs FALSE give
P00's idle/empty-route state and both outputs FALSE. A start is accepted only
in idle with sensor1 and the station1Start rising edge. On that call the caller
assumption gives 1<=processLength<=8. Its USINT_TO_INT conversion is exact and
the source clamps are identities. The first FOR writes zero to all eight
cells; the second copies active processSequence[1..len], each USINT in0..255
widened exactly to INT. By loop-prefix induction, S equals the complete active
input route followed by zero cells. No other branch writes S. This proves
exact capture/hold, including immunity to later caller sequence/length changes.
The capture loops have indices1..8, terminating at9, all in INT range.

The retained abstract firstTarget is chosen as that captured S[1]. In a
travel invocation currentTarget is S[j]. In a processing invocation nextTarget
is S[j+1]; after the source increments j, all later reads use that new target.
On a starting invocation every command read uses the newly captured first
target. The abstraction's mutable fv_target follows exactly those three
read contexts. Consequently it commutes with every original S lookup; no
array-dependent guard or output expression has been omitted.

## Inductive route domain and index safety

In active states 1<=j<=len<=8. The immutable valid route has processing
entries2..4 before its unique terminal5 at indexlen. In travel q=1, the target
S[j] lies in2..5; pos lies in1..5. Arrival accepts precisely that target sensor
or pos=target, updates pos to the target, and goes idle for target5 or wait for
target2..4. Thus wait q=2 implies pos=S[j] in2..4 and j<len, so j<=7. On a
matching fresh completion j+1<=len<=8 and the next lookup is safe. All index
arithmetic fits INT. The next target lies in2..5. Equal adjacent processing
stations keep wait with no motion; unequal targets enter travel. These are
exactly the native lemma's arbitrary related domain restrictions and they are
preserved by its checked post-state equations plus the unchanged route.

Idle may retain the completed j=len and pos=5, or the initial j=0,pos=1.
No idle route read is evaluated unless a valid new start first sets j=1 and
captures S. Hence the empty-route case never indexes S[0]. There is no need
for a saved len field: the terminal5 invariant prevents advancing beyondlen.

## Commands, edge history and complete source induction

P01's captured S,j=1,pos=1,travel update and idle hold follow from capture plus
the native start relation. P02's exact target-arrival transition and unchanged
j,S follow from the travel relation. P03's completion selection uses only the
matching station's edge, advances exactly one index and preserves pos,S. The
native relation checks all four post-edge histories unconditionally, so a
completion held across travel/arrival is consumed and a repeated station needs
a genuinely fresh edge. The IF/ELSIF structure cannot chain two phase changes
within one call. P04 is checked from the post-phase/selected-target/position;
strict opposing inequalities cannot both hold. Sensors at other stations do
not enter the target's arrival predicate.

All scalar/array inputs are read-only. No arithmetic except bounded index
increment and exact widening occurs. Apart from the two at-most-eight capture
loops the source is loop-free. Source field initialization, every statement,
all array reads/writes, post-state relation and finite-call termination are
covered. Induction over invocations therefore lifts the native arbitrary-step
result to P00-P04 for every valid latched route, all sensor/completion traces,
repeated stations and input-route changes during processing.
