# CP-004: debounce, saturated runtime and independent maintenance

The native lemma retains the source run-output Boolean equation, its runtime
write guard, its exact runtime frame, and its unconditional maintenance write.
Time arithmetic is separated below: ready is the actual post-update comparison
b>=DebounceTime, updatedBit an arbitrary bit of the actual saturated runtime,
and maintenance the actual final threshold result. No numeric conclusion is
inferred from a Boolean witness. The lemma proves initialization and the
complete control/copy relation for every sequence of these abstract inputs.

## Time representation and debounce induction

For S7-1500 TIME is signed 32-bit milliseconds, LTIME is signed 64-bit
nanoseconds. TIME_TO_LTIME multiplies the exact millisecond integer by 10^6;
LTIME_TO_LINT and LINT_TO_LTIME retain the nanosecond integer. The specified
positive CycleTime C and DebounceTime D therefore satisfy
1<=C_ms,D_ms<=2^31-1 and C_ns,D_ns<=M=(2^31-1)*10^6.
Default initialization sets b=0, both Boolean outputs FALSE and runtime=0.
The invariant 0<=b<=M holds initially. If both permissives hold, candidateB
is b+C_ns<=2*M=4294967294000000<2^63-1, so this addition cannot overflow.
The following comparison/assignments give exactly min(D_ns,b+C_ns) and keep
0<=b<=M even when callers change D. If either permissive is FALSE, b becomes
exact zero. This proves P01 with no assumption that D is constant over time.
The native-proved run equation with the actual ready comparison proves P02.

## Saturation, frame and maintenance

Let R be entry runtime and L=2^63-1. Inductively 0<=R<=L. If run is FALSE,
the source never assigns runtime, and the native arbitrary-bit frame establishes
exact preservation (all 64 bits, including calls after maintenance is due).
Otherwise c=C_ns lies in 1..M. L-c is a nonnegative representable LINT. The
test R>L-c is equivalent over mathematical integers to R+c>L. In that branch
the source assigns L. In the other branch the evaluated R+c fits LINT and is
the exact sum. Thus runtime'=min(L,R+C_ns), proving P03 and preserving the
runtime invariant. No unguarded overflowing sum is evaluated.

500h is 1800000000ms, representable positive TIME. Its conversion is exactly
1800000000000000ns, representable LTIME. The final comparison therefore gives
the exact P04 maintenance threshold. Maintenance is assigned after the runtime
update and is never read by run/debounce/runtime control; it cannot affect the
permissive. All scalar inputs are read-only and the source is loop-free.

Projection onto each arbitrary runtime bit commutes with hold and assignment;
choose updatedBit to be that bit of the mathematically established saturated
value. The universally quantified native relation then lifts to all 64 bits.
Together with exact debounce arithmetic and default initialization, induction
over invocations proves P00-P04 for the complete pinned source. All operations,
branches, storage fields and output assignments are covered.
