# LP-009: exact capacity decision and pause-aware integration

Maintain Volume V in[0,1e9]. If h0 is TRUE, v0 is the previous accepted
finite Flow in[0,1000]. The exact finite-order helper below validates every
Flow, including a negative subnormal. Reset initializes V,v0,h0 to zero,
zero,FALSE; disabled/invalid calls invalidate h0 without changing V; a valid
unprimed call stores Flow and adds nothing. The native control/bit lemma
checks these relations and their exact hold/reset behavior for every call.

## Exact strict overflow predicate

For an integrating call, both flow terms are nonnegative and <=1000, so the
exact increment a=(v0+Flow)/200 lies in[0,10]. If V<999999990, V+a<1e9 and
rejectAddition correctly stays FALSE. In the remaining range V is a binary64
multiple of2^-23. Sterbenz subtraction gives1e9-V exactly. Multiplying by200
is also exact: its scaled integer has at most35bits. Hence L=(1e9-V)*200
is the exact remaining capacity expressed in flow-sum units. It is zero or
at least200*2^-23, and at most2000; all nonzero values are normal.

Exact ordering selects big=max(v0,Flow), small=min(v0,Flow). If big>L the
sum exceeds L. If big=L it exceeds L exactly when small>0, including tiny
subnormal small at capacity. If big<L and big<L/2, then big+small<=2*big<L.
The remaining case L/2<=big<L has normal positive big,L, so L-big is exact
by Sterbenz and is normal (the smallest nonzero spacing in this range is
many orders above binary64 underflow). The source's exact comparison
small>L-big is therefore equivalent to big+small>L. Multiplication L*0.5
is exact and normal for L>0; L=0 never reaches this branch because big>=0.
These cases exhaust the complete finite input domain and prove precisely
V+a>1e9, including equality, without rounding a tiny positive addend away.

## Numeric output and inductive bounds

On an accepted interval the source computes fl(fl(v0+Flow)/200), then adds
it to V and clamps only above1e9. With u=2^-53, flow summation/division
contribute <3*u*10 absolute error; the V addition contributes at most u*1e9
plus subnormal losses bounded by5*2^-1022. The total is <1.2e-7, below the
LREAL1e-6 tolerance. Nonnegative arithmetic cannot produce a negative result.
Since the exact accepted answer V+a<=1e9, clamping a rounded overshoot to
the upper bound cannot increase this error, and enforces V<=1e9 exactly.
Rejected intervals do not assign V, set Error and invalidate history. The
current input is stored only after priming or successful integration, so
the history invariant closes and no disabled/rejected gap is integrated.

The native lemma retains the full reset/disable/invalid/prime/reject/success
control and all history assignments. It replaces the proved overflow
calculation by its actual Boolean, the proved accepted arithmetic by its
actual result bit, and all LREAL storage by an arbitrary bit. No guard reads
payload bits. Source copies, zero and holds commute with projection; its
independent observer checks Volume,v0,h0 and Error after every call and their
initial values. For each concrete sequence instantiate predicates and result
bits with their actual values, giving all64bits and unlimited invocations.
The separate exact-overflow and numeric arguments above discharge every
erased arithmetic expression/guard. All source/helper paths are loop-free.
Together these prove P00-P06, including exact rejected/disabled holds and
the original capacity boundary, without narrowing valid flows or totals.

## Exact finite IEEE order, including subnormals

The helper FV_Order64 uses equal-width AT views in a standard-access FC.
These views share storage; they are not numeric REAL-to-integer conversions.
See Siemens [AT overlays](https://docs.tia.siemens.cloud/r/en-us/v20/programming-basics/using-and-addressing-operands/addressing-operands/addressing-variables-in-data-blocks/overlaying-tags-with-at)
and [LREAL layout](https://docs.tia.siemens.cloud/r/en-us/v21/data-types/floating-point-numbers/lreal-s7-1200-s7-1500-s7-1200-g2).
The local same-type assignments preserve the argument encodings. The optional
right-sign XOR implements exact negation, including signed zero. Masking
produces the unsigned 63-bit magnitude and each sign bit. Both zero
magnitudes compare equal; equal encodings compare equal. For unequal signs,
the negative operand is smaller. For equal signs, increasing nonnegative
IEEE exponent/fraction encoding strictly increases magnitude: within each
exponent the fraction increases, adjacent exponent ranges meet monotonically,
and exponent zero continues monotonically from zero through subnormals into
the smallest normal. Negative order reverses this magnitude order. These
are exactly the four source branches. LWORD operations have fixed unsigned
bit-string meaning and cannot flush a tiny floating-point operand to zero.
Thus the return value is precisely -1,0,1 according to the exact mathematical
order of every pair of represented finite operands, including both signed
zeros and all subnormals. The helper has no loops or persistent state.
