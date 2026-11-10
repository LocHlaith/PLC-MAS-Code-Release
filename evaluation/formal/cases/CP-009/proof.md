# CP-009: exact accepted-window mean with one binary64 rounding

This argument covers the pinned complete reference, every finite LREAL input
and every window size in 1..100 under erratum E002. The numerical target is
RN_binary64(sum(H)/len(H)), with mathematical sum/division, not a relative
error allowance. The reference returns that target exactly, including
cancellation, subnormals and nearest-even ties. Its mean helper performs no
floating arithmetic. Python probes are supplementary, not a runtime oracle.

## Complete invocation and chronological-history correspondence

At a call boundary count is the length of chronological observer H, in
0..100. The live history prefix is H exactly, fill=count, lastTrigger is the
previous trigger input and lastWindowSize the previous valid window (zero
after reset/error). Default zero storage establishes P00. Reset wins over
window errors, clears count/fill/average/full/error/status and invalidates
the window history. Invalid window similarly clears history and average,
sets error/status8200 and clears full. Old physical history cells then have
no meaning and are never read by the helper.

For a valid changed window, count/fill clear before optional acquisition.
Acquisition is cyclicExecution OR (trigger AND NOT lastTrigger). A growing
window writes at old count in 0..N-1 then increments count/fill; those exact
integers never exceed100. For a full window N>1, after k ascending shift
assignments cells0..k-1 equal their old successors and the remaining cells
are untouched. In particular the next successor has not been overwritten.
The last write places value at N-1. N=1 skips the shift and replaces cell0.
Thus the resulting prefix is exactly suffixN(H++[value]); without acquisition
it holds. All reads/writes lie in0..99 and the shift performs at most99
iterations, with INT exit/index arithmetic bounded by100. fill's original
LREAL increments are exact integer values0..100 and cannot flush or overflow.

The native control lemma retains every reset/window/count/fill/trigger/status
transition and all public decisions. It erases only the separately proved
history writes and helper computation, projecting average onto one arbitrary
actual-result bit. Its exact INT fill projection is justified by fill=count.
The independent observer checks initialization, complete post-count/window/
trigger relation, status priority and full-window flag for unlimited calls.
Trigger history updates even during cyclic execution, reset and errors.
Instantiating each arbitrary mean bit with the actual helper result lifts
the native result to all64 bits. No control decision reads the mean.

## Exact finite binary64 decoding in integer units

Let U=2^-1074 and B=2^32. All finite LREALs are signed integer multiples ofU.
The standard-access FC copies one sample into stored and reads its equal-width
LWORD AT view. Same-type copies and AT views preserve all bits; there is no
numeric floating conversion, including for subnormals. The exponent extracted
by unsigned division by2^52 and MOD2048 is e in0..2046. The masked fraction f
lies in0..2^52-1. For e=0 the integer magnitude is f, shift0. Otherwise the
53-bit integer mantissa M=2^52+f and shift=e-1 give exact magnitude M*2^shift
in unitsU. This is the IEEE binary64 value formula. The sign bit determines
which nonnegative accumulator receives the contribution; signed zeros have
M=0 and contribute nothing.

ULINT conversions preserve unsigned integer values, including the raw sign
bit. Exponent conversion fits INT, the mantissa addition is <2^53, shift is
in0..2045, and every raw decode operation fits ULINT without wraparound.
All arithmetic throughout this helper is integer arithmetic.

## Exact 66-limb accumulation, carries and bounds

Arrays positive and negative start with66 zero UDINT limbs. Their represented
values are sum(limb[i]*B^i,i=0..65). One finite sample magnitude is <2^2098
in unitsU; at most100 samples give each accumulator <100*2^2098<2^2105.
The66 limbs provide2112 bits, strictly more than required for every prefix,
including the all-maximum-value window. No floating intermediate sum exists.

For sample bit j=0..52 the loop invariant is: remaining mantissa=floor(M/2^j),
limbIndex=floor((shift+j)/32), offset=(shift+j) MOD32, factor=2^offset. The
initial factor loop has at most31 doublings. If the current mantissa is odd,
the source adds factor at limbIndex, precisely2^(shift+j) units. The carry
loop writes total MODB and propagates total DIVB to the next limb, preserving
the complete bigint value plus pending carry. Its first carry<=2^31 and
later carries<=1, so total<(B-1)+2^31<2^33, within ULINT. Each stored remainder
is <B and converts to UDINT exactly.

No active carry can access limb66: that would require the partial accumulated
value to reach B^66=2^2112, contradicting the strict2^2105 prefix bound. The
carry index advances once per iteration and the rank66-index decreases;
there are at most66 iterations. An exit index66 is allowed only after carry
becomes zero and is never dereferenced. Bit progression has maximum position
2045+53=2098 and fits the INT index calculations. After53 iterations every
mantissa bit has been consumed. Induction over bits and samples proves that
positive and negative are the exact sums of their sign classes.

## Signed magnitude subtraction and exact division

The descending comparison finds the highest unequal limb. Its sign is the
sign of the bigint difference: all lower limbs together have magnitude less
than one unit at that limb. Equal arrays give exact sum zero and directly
pack positive zero; no uninitialized magnitude digit is read on that path.

Otherwise the source subtracts the smaller unsigned bigint from the larger.
After i processed limbs the written low prefix equals the low difference
with borrow propagated into limb i. borrow is0 or1. subtrahend is at mostB,
total<B; choosing total-subtrahend or total+B-subtrahend gives a remainder
in0..B-1 and the correct next borrow. Every evaluated expression is between0
and2B-1 in ULINT. The final borrow is zero because the selected minuend is
larger. Thus magnitude becomes A=abs(exact sum(H)/U), positive and <2^2105.

With n=size in1..100, the descending base-B division maintains processed
prefix = quotient_prefix*n+remainder, with0<=remainder<n. Each temporary
t=remainder*B+old_limb is <n*B<=100*2^32<2^39. Therefore its quotient digit
is <B and remainder<n; both conversions and arithmetic fit. Processing in
place is valid because only already-consumed higher limbs are overwritten.
At exit A=Q*n+R, 0<=R<n, exactly. The rational magnitude of the mathematical
mean in unitsU is Q+R/n. Positive and negative cancellation is fully resolved
before this division, not estimated by an error bound.

## Normal/subnormal nearest-even rounding

The high-limb scan and at most31 successive halvings identify b=floor(log2Q),
or b=-1 if Q=0. The mean is bounded by the largest input magnitude by convexity,
so Q<=Umax=(2^53-1)*2^2045 and b<=2097. Set k=max(0,b-52). The descending
bit-copy loop extracts Q DIV2^k into significand, with at most53 iterations.
Its invariant is the already-consumed binary prefix; factor and limb index
track the current bit exactly. The significand never exceeds2^53-1. An
index-1 after consuming bit0 is never read. Every factor is a power2^0..2^31.

If k=0, the representable spacing is one unitU (all subnormals and the first
normal bin). The discarded fraction is exactlyR/n. The source rounds upward
iff2R>n, or2R=n and the retained significand is odd. Here2R<=198, so no
machine arithmetic can overflow. This includes Q=0 and halfway-to-zero ties.

For k>0, guard is exactly Q's bit k-1; sticky is the disjunction of all
lower quotient bits and R>0. The current-limb MODfactor selects the lower
bits in that limb; the following scan covers every still-lower complete
limb and no higher bits. Guard zero means strictly below half an output ULP.
Guard one with sticky false means exactly half; with sticky true it is
strictly above half. Thus guard AND (sticky OR significand_odd) implements
nearest-even exactly. The second native lemma checks these two decision
forms against independent halfway comparisons for every valid n,R and all
Boolean tie/guard/sticky cases. Narrowing n,R to USINT for that lemma is
exact, because n<=100 and R<=99; every evaluated2R remains in range.

An increment gives significand<=2^53. If it equals2^53, dividing by2 and
incrementing b renormalizes exactly. For b<52 the raw significand is the
subnormal encoding; a carry to2^52 automatically becomes the first normal
encoding. For b>=52, exponent=b-51 and fraction=significand-2^52 follow from
value=significand*2^k*U, whose normal unbiased exponent is b-1074. These are
precisely the IEEE packing equations, including carries at every bin boundary.

The rounded result cannot overflow: the exact magnitude of the mean is
<=the largest finite input. In the top bin, significand all-ones with any
positive tail would already exceed Umax; hence its round-up cannot carry
into exponent2047. All other carries stay below that exponent. The magnitude
encoding is <2^63. Adding the negative sign bit stays within ULINT; zero
rounded from a negative nonzero sum becomes negative zero, as nearest-even
requires. Exact sum zero returns positive zero. The final LWORD AT store and
same-type LREAL return transfer the rounded bits without arithmetic, so
DAZ/FTZ cannot destroy a nonzero subnormal result.

## Coverage, initialization and total correctness

The helper is deterministic and returns exactly RN_binary64(sum(H)/len(H));
thus the erratum's existing absolute1e-6 comparison has error zero. It is
finite for every finite window. Reset/invalid/empty history return exact
zero. Recomputing an unchanged history returns the same encoding, including
signed zero. No approximate normalized sum or magnitude-scaled allowance
is involved.

All helper arrays read are initialized or completely written before use:
P/N clear first; magnitude is written by subtraction before division; every
decoded scalar, bit factor, remainder, guard and packing temporary is assigned
before its active read. Arrays are indexed only0..65; input/history accesses
only0..99. INT counters reach at most2112 (with harmless loop exits -1/100),
far below their range. Factors, carries, subtraction, division, extraction
and packing have explicit bounds above for every intermediate operation.
All fixed loops have at most100,66,53 or31 iterations; the only WHILE loops
strictly advance the carry index or halve a positive32-bit top limb. They
terminate by the stated finite ranks. There is no recursive or external work.

Combining the checked invocation/control-bit relation, complete chronological
history induction and exact integer mean theorem establishes all original
P00-P04 under E002. Native lemmas remain component obligations; the complete
source-to-specification proof includes every helper and FB statement above.
