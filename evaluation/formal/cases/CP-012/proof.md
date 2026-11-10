# CP-012: alarm hold, event history, counters and normal runtime

The native control lemma retains every source control branch except the pure
numeric HoldAge and saturated-runtime calculation blocks. DINT history fields,
UINT counter and LTIME runtime are projected onto an arbitrary bit. Zero is
projected to FALSE. The counter's `<65535` predicate and successful increment
value become independent abstract inputs; the runtime update becomes an
arbitrary actual result bit. The post-age `<500ms` predicate becomes below500.
Every retained history copy, fault edge, first-scan initialization and output
write is checked against the independent event/hold equations. The numeric
blocks and abstraction-to-source relation are discharged below.

## Initialization and hold-age arithmetic

The source initializes FirstScan=TRUE, HoldActive=FALSE, HoldAge=0 and
PrevFault=FALSE. Default outputs/history are zero. Its first-scan prologue
sets all these values explicitly, then performs the ordinary first call.
Thus P00 is the actual pre-invocation initial state, without suppressing the
first fault event. The native lemma checks this and all first-call branches.

Write f=valid AND fault. The source updates PrevFault=f on all paths, including
invalid calls; the native observer checks that exact post-state relation.
An invalid signal resets age=0 and hold/alarm=FALSE. A rising f resets age=0,
sets hold/alarm=TRUE and records the event. Otherwise, for positive signed
32-bit millisecond CycleTime c, induction gives 0<=old_age<=500. If old_age
is already >=500, age becomes500. Otherwise 500-old_age lies in1..500 and is
safe TIME subtraction. If c is at least that remainder, age becomes500; only
when c<500-old_age does the source evaluate old_age+c, whose result is <500.
Thus the exact update is min(500,old_age+c), with no TIME overflow even when
c=2147483647ms. The post-age predicate is exactly the lemma's below500 input.

The native observer applies hold'=FALSE on invalid; otherwise
hold'=f OR (old_hold AND age'<500). On a new fault this equals TRUE regardless
of below500, matching the explicit edge branch. Source alarm equals hold'.
This establishes P01 and the inductive hold/history relation.

## Fault counter and history

Counter starts0 and remains0..65535. On a rising valid fault its guard admits
an increment only from0..65534, so the evaluated UINT sum is <=65535 and exact.
At65535 it holds. No other path writes it after initialization, establishing
the specified min(65535,old+1) equation without wraparound. In the projected
lemma choose counterMax=(old_counter=65535) and incrementBit to equal the bit
of that exact increment. This gives the actual source branch for every bit.

The native lemma checks all five history equations: on an edge the descending
assignments4<-3,3<-2,2<-1,1<-0,0<-timestamp retain old entries correctly; on
every other call all five cells hold. These values never affect any guard.
Projection commutes with copy/zero for each of32bits, proving exact complete
DINT history, including negative timestamps and inactive initial zeros. This
establishes P02, including revalidation while fault remains asserted.

## Runtime, noninterference and complete source correspondence

Normal-runtime guard is exactly cutting AND valid AND NOT fault, and the
native lemma checks it separately from the alarm/fault-counting guards. Let
L=2^63-1 and R in0..L. TIME_TO_DINT returns exact positive c<=2^31-1; widening
to LINT and multiplying by1000000 gives d<=2147483647000000<L, without overflow.
L-d is nonnegative. If R>L-d the source writes L; otherwise R+d<=L and the
evaluated sum fits LINT. LINT_TO_LTIME is the exact nanosecond representation.
Hence runtime'=min(L,R+d) on the guard and holds otherwise, proving P03.
Choose runtimeBit to be the corresponding bit of that established result;
the universally quantified native hold/write relation then lifts to all64bits.

Only outputs/private storage are assigned; no input signal is written and no
cutting-permissive output exists. Statistics never enter the operating guard,
establishing P04. Every source field, branch and assignment has been covered
by the native control relation or exact arithmetic arguments above. The source
is loop-free; all temporaries are assigned before their guarded reads. Induction
over calls lifts the checked history/control relation to the full unchanged
source and establishes P00-P04 under the stated positive CycleTime domain.
