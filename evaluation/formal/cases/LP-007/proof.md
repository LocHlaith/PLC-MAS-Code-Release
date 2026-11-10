# LP-007: nominal ramp accuracy with directed rounding

This proof covers the pinned complete source under specification 2.0 and
the disclosed binary64 round-to-nearest/DAZ/FTZ profile. The finite IEEE-order
helper below establishes every validation, target and monotonicity guard.
The original input domain, public interface and fixed contract are unchanged.

Both rates are valid precisely in (0,10000], even during reset/disable.
The exact target clamp is c=min(100,max(0,Target)). The source starts at x=0,
reset writes zero, and disabled/error calls do not assign OutputValue. For
the remaining path assume inductively 0<=x<=100 and let r be the rate selected
by c>=x. Rates below the existing 1e-280 cutoff hold; the nominal one-call
error is below 1e-282 and therefore within the shared absolute 1e-6 tolerance.
P04 requires the nominal full-step equation within that tolerance. The exact
movement cap proved below is an additional implementation guarantee.

## Exact downward rounding of the rate cap

For r>=binary64(1e-280), k=r/100 is normal, k>2^-938 and k<=100. The source
first computes t=RN(k). Normal division gives either the exact value or one
of its two adjacent binary64 neighbors. To decide whether t exceeds k, it
compares the exact product 100*t to r rather than a rounded product.

The splitter is exactly 2^27+1. The three source split statements yield
t=hi+lo exactly, with hi at most 26 significant bits and lo at most 27.
This is the binary64 Dekker split: rounding (2^27+1)*t separates the high
26-bit part, and the two subtractions recover the low part. Its usual
rounding identity applies without exceptions here: the product is below
2^35, t>2^-938, and every nonzero low term is at least 2^-990, so none can
overflow, underflow or be flushed. Multiplying hi and lo by the exact
seven-bit integer 100 requires at most 33 and 34 significant bits, hence
both products are exact normal binary64 or zero.

The six-operation general TwoSum sequence on these products returns sum and
residual with sum+residual=100*t exactly. All nonzero intermediates are
multiples of at least 2^-990 and below 2^17, excluding DAZ/FTZ and overflow.
If sum and r differ, nearest rounding means its residual cannot cross the
distinct represented r; at equality the residual sign decides the relation.
Thus the overshoot guard is exactly 100*t>r. Only then the positive normal
t encoding is decremented by one, giving its immediate predecessor. The
result is therefore precisely s=floor_binary64(r/100), positive, normal,
in (2^-938,100], and s<=r/100 as an exact mathematical inequality.

The equal-width standard-access AT views preserve bits. Siemens documents
[LWORD to ULINT](https://docs.tia.siemens.cloud/r/en-us/v20/data-types/data-type-conversion-for-s7-1500-s7-1500/explicit-conversions-s7-1500/binary-numbers-s7-1500/bit-strings-s7-1500/explicit-conversion-of-lword-s7-1500)
as unsigned integer interpretation, and
[ULINT to LWORD](https://docs.tia.siemens.cloud/r/en-us/v20/data-types/data-type-conversion-for-s7-1500-s7-1500/explicit-conversions-s7-1500/integers-s7-1500/explicit-conversion-of-ulint-s7-1500)
preserves the bit pattern. In the positive normal finite range, decrementing
or incrementing that unsigned encoding gives the adjacent binary64 value.
No integer adjustment approaches zero encoding or the infinity encoding.

## Directed output rounding without subnormal loss

Let eta=2^-1022. For x<eta, x is zero or positive subnormal. Since s>2^-938,
upward assignment proposed=s is the floor of x+s: x is smaller than the
spacing above s. Its movement s-x is nonnegative and <=s. In the downward
case the clamped target is in [0,x] and s>x, so assigning c is the exact
nominal endpoint and moves by at most x<s. These same-type copies cannot
flush an output bit through arithmetic.

For normal x the scaling constant is exactly S=2^512, whose correctly
rounded decimal spelling is 1.3407807929942597E154. Multiplications x*S
and (+/-s)*S are exact power-of-two exponent changes, finite and normal.
x*S is an integer multiple of 2^-562 because the finest original normal
binary64 quantum is 2^-1074. The scaled step has a coarser quantum. Every
nonzero TwoSum intermediate is therefore >=2^-562 and below 2^522, so its
error-free identity is unaffected by DAZ/FTZ. With X=x*S and T=(+/-s)*S,
the actual sequence gives sum+residual=X+T exactly.

Dividing sum by S is exact here. In the upward case its nonzero result is
at least s. In the downward case, operands outside a factor of two give a
normal difference of magnitude at least half the larger operand. Within a
factor of two, x and s are both at least 2^-939; their finest quantum is
2^-991, so every nonzero cancellation result remains normal. Thus the
unscaled proposal is either zero or normal, not a flushed subnormal. It is
RN(x+s) or RN(x-s), and the scaled residual retains the sign of the exact
rounding error without requiring a tiny unscaled residual.

Upward, a negative residual means RN(x+s) lies strictly above x+s, so one
encoding decrement produces floor_binary64(x+s). Otherwise the rounded
proposal is already that floor. Downward, a positive residual means the
rounded proposal is strictly below x-s. If it is nonnegative, one encoding
increment produces ceil_binary64(x-s). If negative, the following exact
target clamp replaces it by c>=0>x-s, so no negative encoding increment is
needed. Exact cancellation gives positive zero and residual zero. All
adjusted proposals are finite; upward values are <=200 and nonnegative
downward proposals <=100, so all ULINT increments/decrements are in range.

The final target clamp only reduces movement: upward output is
min(c,floor_binary64(x+s)); downward output is
max(c,ceil_binary64(x-s)). The negative intermediate case has the same
final result. Monotonicity guards enforce the same interval. Consequently
upward x<=output<=min(c,x+r/100), downward
max(c,x-r/100)<=output<=x, establishing that additional exact movement cap.
Both results remain
in [0,100], closing P05 and the induction invariant.

## Progress and nominal accuracy

The former absolute 1e-12 reserve is removed. For the active-rate range,
whenever the adjacent representable output toward c is within the exact
cap r/100, its gap is a represented power of two and is <=s. Directed
addition/subtraction therefore advances at least to that neighbor, or
reaches the closer target. If no such neighbor fits, no strict-cap
implementation using one binary64 output can move that call. This proves
absence of artificial small-rate stalls in the active range without
claiming the globally largest possible jump or unconditional liveness.

The floor of a normal cap <=100 differs from the exact cap by less than
2^-46. A directed output rounded into [0,100] differs by less than 2^-46;
an out-of-range intermediate is instead clamped exactly to c. Hence the
final output differs from the nominal full-step result by less than
2^-45 <3e-14. For the x<eta branch the additional x is <eta and still within
that bound. Cutoff-rate holds differ from a nominal call by <1e-282. These
bounds establish the original nominal full-step P04 within the shared 1e-6
tolerance and preserve all stated
one-call/ten-call examples. In particular r=1e-11,x=0 now produces a
positive increment approximately 1e-13 rather than permanent zero.

## Native control projection and complete source correspondence

The native lemma retains reset/enable/error priority, exact target-copy
selection, rate direction, the positive-step gate, the endpoint clamps and
the final monotonic assignment guards. The entire pure rate-cap block is
replaced by its actual positive-step Boolean. Each pure proposed-value
construction (including scaling, TwoSum, bit adjustment and its subnormal-x
branch) is replaced by the corresponding actual result bit. These erased
regions assign no persistent field and have been discharged completely
above. Their internal branches are not claimed as machine-checked numerics.
Unused numeric ports/temporaries disappear from the control projection.

All remaining comparisons are replaced by their actual Boolean outcomes,
the constant 100 by its chosen bit and zero by FALSE. The native independent
observer checks initialization, Error, exact reset/hold and every final
assignment choice for arbitrary predicate and result-bit sequences. For a
concrete execution choose those inputs from its actual calculations and
comparisons. Copy and zero commute with bit projection, so the universal
native relation lifts to all 64 output bits on every call. Arithmetic
P04/P05 is supplied by the directed-rounding argument, not inferred from
an arbitrary numerical witness or a reference-output oracle.

Every source/helper field and statement is accounted for; all temporary
reads have prior assignments on their active path. The block and helper
are loop-free, all floating operations proved finite, and every integer
encoding adjustment in range. Initial zero and the exact state holds give
P00/P02/P03, exact input-order validation gives P01, and the checked
copy/control relation plus numerical invariant completes P00-P05.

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
