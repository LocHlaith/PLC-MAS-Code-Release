# LP-013: fixed-bin histogram prefix induction

The native lemma retains the complete source IF/ELSIF update body, replacing
only the indexed read Values[i] with one arbitrary signed INT sample. With
zero initial counters it proves the exact five disjoint interval indicators
and that exactly one counter increments. This exhausts every INT input and
all boundary values. The selected branch depends only on the sample, never
on a counter, Count, or any other array element.

On each invocation n=USINT_TO_INT(Count) is exactly in 0..255. Before any
validation the source sets all four bins and Outside to zero and Error=FALSE.
If n>16, it sets Error=TRUE and returns with all counters zero. Otherwise
Error remains FALSE and n is in 0..16. This establishes P01, including Count=0.

For the bounded FOR loop, after k iterations, 0<=k<=n, each counter equals
the cardinality of its associated native-proved interval among Values[0..k-1].
Their sum is k and each is in 0..k. This holds initially with k=0. At iteration
i=k<n the read index lies in 0..15. The lemma supplies the unique selected
interval for arbitrary Values[k]. Exactly its source counter increases by
one, the other four are untouched. Before the update every counter is <=k<=15,
so the USINT addition is exact and <=16; lifting the native zero/one update
to arbitrary old counters uses ordinary bounded integer addition, not modular
wraparound. The cardinality equations and conservation extend to k+1.

The loop index is signed INT and advances at most to 16; n-1 lies in -1..15,
so n=0 performs zero iterations. The rank n-k decreases to zero, giving
termination in at most 16 iterations. At exit k=n proves every bin equation
P02 and sum(Bins)+Outside=Count in P03. Values is never assigned, so all
active and inactive input cells are preserved. All used temporaries/counters
are initialized on every invocation; there is no persistent private state.
This proves P00 and lifts the same complete argument to every call.
