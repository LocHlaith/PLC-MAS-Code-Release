# CP-018: typed parametric queue

The original VARIANT task is retained. The approved binding substitutes the
caller's concrete scalar type T for the two payload declarations, preserving
every executable statement. The default source uses BOOL. The actual fixed
array association supplies inclusive bounds l..u and N=u-l+1, with
1<=N<=DINT_MAX. No external buffer writes or simultaneous operation requests
are allowed. These capacity and ownership rules are already in the original
2.0 task. For the physical typed binding, item storage must not overlap buffer
storage: otherwise a returned item write could overwrite a live queue cell
and violate the two interface frame clauses. This is a binding qualification
premise, not a change to P00-P04. T values are opaque: the program only copies them.

## Ring invariant

Let c=elementCount and Q be the logical queue. Relate concrete storage by
0<=c<=N, 0<=head,tail<N, tail=(head+c) mod N, and, for every 0<=j<c,
Q[j]=buffer[l+((head+j) mod N)]. All arithmetic in this relation is mathematical.
Initially c=head=tail=0, Q is empty, and caller storage/item are untouched.
Reset restores the same relation without changing any stored value or item.

For enqueue with c<N, tail is outside the c live positions: two offsets less
than N cannot be congruent modulo N unless equal. Writing item there therefore
preserves all old Q entries and appends exactly item. Increment c and advance
tail modulo N; the ring equation and all bounds follow. The c=N branch changes
neither storage, item nor pointers and returns 8002.

For dequeue with c>0, the read at l+head equals Q[0]. Advancing head modulo N
and decrementing c maps each new logical index j to old index j+1; the tail
equation is preserved. Buffer storage is unchanged and item becomes Q[0]. The
empty branch changes no queue state/item and returns 8001. Idle holds the
entire queue and item with status zero. Reset and enqueue/dequeue priority
match the legal request domain.

## Machine ranges, payload and invocation history

The bound subtraction is widened to LINT before computing N, whose documented
positive DINT bound makes narrowing exact. For any offset x in 0..N-1,
l+x is in l..u and fits DINT. An offset equal to N-1 wraps directly to zero;
otherwise x+1<=N-1, so no pointer addition overflows. A successful enqueue has
c<N and hence c+1<=N; a successful dequeue has c>0 and hence c-1>=0.
No other arithmetic or loop occurs. Thus every legal invocation terminates.

The native Boolean lemma checks reset/arbitration, every status, item/tail
copy/frame route and count/pointer operation selection for all combinations
of its control predicates. Each concrete storage bit projects to this copy
transition; copying a T value commutes with projecting any of its bits. The
ring argument above identifies the selected cells for arbitrary N. It also
proves the frame of every unselected cell. This lifts the native lemma to
the complete scalar type and all capacities, rather than inferring a generic
positive result from capacity one.

Both request histories start FALSE and are assigned on every invocation before
arbitration. They therefore equal the preceding sampled requests, including
reset/blocked requests. Induction on invocations combines this history fact,
the ring invariant, native control/copy lemma and initialized outputs to prove
P00-P04. Native satisfaction and this complete pinned source argument are both
required. Changing candidate code requires a new source argument; changing only
the approved two type declarations is covered by the parametric proof.
