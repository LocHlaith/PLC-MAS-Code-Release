# PC-012: stable priority queue, all IDs and priorities

The native lemma checks one complete source call from an arbitrary related
prestate. It checks exact queue length, every live ID/priority cell, both edge
histories, initialization flag and all public outputs. Its independent
observer specifies the selected index by a simultaneous minimum condition:
priority strictly smaller than every earlier live entry and no larger than
every later live entry. Remaining cells use direct old-state removal equations,
not the candidate's mutating selection/shift loops.

## Exact bounded-loop expansion

The unchanged source's initialization/reset loops have four literal writes in
the lemma. The duplicate scan is expanded to i=0,1,2,3 guarded by QLen>i;
the minimum scan to i=1,2,3 with the same guard. A nonempty scan begins with
minIndex=0; strict < updates preserve the earliest index attaining the minimum
of the scanned prefix. Its final minIndex is in 0..QLen-1. Enqueue's indexed
writes and dispatch's indexed read are expanded into four equality-guarded
literal alternatives. Under 0<=QLen<4 or 0<=minIndex<QLen<=4 exactly one
alternative denotes the original cell.

The shift loop is expanded for i=0,1,2 guarded by minIndex<=i and QLen>=i+2,
in the original increasing order. This is precisely minIndex..QLen-2. For
each visited i, the read of cell i+1 sees its old value because earlier writes
only touched lower cells. Cells below minIndex remain unchanged. After
decrementing QLen, the new live prefix is exactly the old list with only the
selected entry removed; the stale suffix is intentionally unobserved.
All INT index/bound arithmetic stays in -2..4. The original loops terminate
in at most four iterations and all reads/writes are in 0..3.

## Full-domain equality and weak-order quotient

The lemma projects UINT IDs to USINT labels 0..5 and leaves priorities USINT
with labels 0..4. This is a complete per-invocation abstraction. There are
at most five distinct nonzero IDs among four stored cells and incoming JobId.
Map those injectively into 1..5, mapping zero to zero. Equality, zero tests,
copy and clear commute with this map; these are all source ID operations.
The full input ID range, duplicates and zero are therefore represented.

There are at most five distinct priority values among four stored cells and
incoming Priority. Map them to increasing ranks 0..4, preserving equality
and strict order. Source priority operations are only copy and comparison <;
there is no priority arithmetic. Thus minimum choice, equal-priority stable
ties, stored values and live-prefix equations commute with this order embedding.
Inactive cells may be included in the maps; they cannot increase either bound.
The native lemma quantifies every labeled related prestate and current input;
injectivity/order preservation lift its exact post-equations back to original
UINT IDs and all 256 USINT priorities. Each next step may choose new maps;
no restricted across-call class history is assumed.

## Initialization, induction and original properties

Source default initialization gives QLen=0, all cells/output/history zero and
InitDone=FALSE. The initialization prologue sets the eight cells and QLen to
zero, clears outputs and sets InitDone=TRUE without changing edge histories.
It therefore establishes exactly the empty seeded prestate before the first
normal call. No subsequent call reexecutes that prologue.

The induction relation is 0<=QLen<=4, live prefix equal to observer list Q in
acceptance order, live IDs nonzero and distinct, and histories equal to the
last sampled request inputs. Reset gives Q=[] and zero outputs; conflicts
retain Q and return 8003; enqueue rejects zero/duplicate before capacity, or
appends the exact ID/priority; dispatch returns 8002 on empty, otherwise removes
the earliest minimum-priority entry; idle clears outputs and retains Q.
These are all branches P01-P05, checked natively with the post-relation and
histories. Successful append accepts only a fresh nonzero ID, deletion preserves
uniqueness, and other branches clear/preserve it. Count=QLen is exact because
0..4 fits USINT; +1 and -1 are executed only at n<4 and n>0 respectively.
Queue inputs are copied at acceptance and later input changes cannot alter
stored entries. P00 follows from default initialization and the prologue.
All original properties, persistent fields, source loops, call histories and
full numeric input domains are covered by this induction.
