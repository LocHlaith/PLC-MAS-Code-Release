# CP-008: parametric channel loop and finite-domain scaling

This proof uses specification 2.0.1, erratum E001. Finite outputs retain the
original absolute-plus-relative tolerance. E001 additionally permits the
correctly signed infinity when RN32 of the exact ideal result overflows;
it does not require infinity when a finite output still meets that tolerance.

The native lemma retains one exact source channel-control body, with the
indexed channel replaced by arbitrary local fields and outputValue by one
arbitrary bit. It replaces the validated limit comparison by its actual
Boolean result and the three computations by arbitrary actual result bits.
It quantifies over every INT mode, arbitrary old WORD status/payload bit,
selection and enable. The independent CASE specification proves exact
8001-before-8002 precedence, success zero, and exact status/data frame on
disabled, unselected and error cases. No numeric arithmetic claim is inferred
from the opaque-result projection.

## Full input range and all three numeric modes

The widening lemma below gives exact lo,hi including subnormals; their
comparison therefore implements hi<=lo exactly. raw is any INT in
-32768..32767. For unipolar scaling use weights 27648-r,r and D=27648;
for bipolar use weights 27648-r,27648+r and D=55296. Algebraically
(lo*w0+hi*w1)/D is exactly the required affine equation, including
extrapolation. Every weight is an integer with magnitude <2^16. A decoded
REAL has at most 24 significant bits, so each product has <=40 significant
bits and magnitude <2^144: both products are exact normal binary64 or zero.
Their nonzero values are multiples of 2^-149. TwoSum recovers the exact
numerator as s+e; all its intermediates remain normal or zero and below
2^145, so its error-free identity has no overflow/underflow exception.

Let C=2^128-2^103, the binary32 round-to-nearest overflow midpoint. The source
decimal constant represents C exactly (25 significant binary bits). D*C also
fits within 41 significant bits and is exact binary64. Comparing s to +/-D*C,
then e at equality, exactly classifies the rational result against +/-C:
distinct represented s and D*C cannot be crossed by the rounding residual.
At either midpoint the ties-to-even binary32 overflow result is infinity.
The corresponding DWORD AT encodings 7F800000 and FF800000 construct precisely
that signed infinity, without invoking an out-of-range numeric conversion.
The source chooses this permitted result on every overflow path. Below the
cuts it retains the original finite-output obligation proved next.

Below these cuts the required binary32 result is finite. The source quotient
uses s rather than s+e; nearest summation and division contribute at most
3*2^-53 relative error (zero/cancellation are exact or have the same bound
relative to the exact nonzero numerator). Nonzero exact numerators are at
least 2^-149; dividing by D stays normal binary64. Clamping to +/-REAL_MAX
keeps the result finite and cannot increase distance to the correctly rounded
finite binary32 result. Final binary32 rounding adds at most 2^-24 relative
error plus a subnormal absolute error <=2^-126 under flushing. Comparing to
the ideal affine value gives <1e-6 relative +1e-4 absolute, including the
small interval above REAL_MAX but below the overflow midpoint. Intermediate
overflow cannot occur. In temperature modes raw converts exactly, division
by 10 or 100 has error <=2^-53 relative, and final REAL rounding is within
the same tolerance. The zero raw case is exact zero.

## Arbitrary associated array bounds, safety and termination

For any count obeying 0<=count<=both array lengths, at loop index k<count,
each address is its own array lower bound plus k. Since that address is
between the corresponding declared bounds, each DINT addition is in range.
count-1 is in -1..DINT_MAX-1; the loop increment reaches at most count,
so it also fits. count=0 runs no iterations. The natural rank count-k
decreases, proving termination for every permitted capacity/count.

After k iterations exactly the first k ordinal channels satisfy the native
per-channel relation and the rest equal their entry values. Each iteration
touches only the unique next channel's retVal/outputValue, leaving all
configuration and every raw array cell unchanged. Thus the per-channel
invariant extends to k+1 and the native arbitrary-bit result lifts to all
32 bits by copy/identity projection. At exit the invariant is P01-P04 for
all selected and unselected cells, including unequal/nonzero lower bounds.
There is no persistent state and caller-owned initial values are the initial
storage, establishing P00. The source's three helpers and every FB statement
are covered by these loop, arithmetic and control arguments.

## Exact binary32 widening without DAZ

FV_Decode32 reads the REAL encoding through an equal-width DWORD AT view in
a standard-access FC, using [Siemens AT overlay semantics](https://docs.tia.siemens.cloud/r/en-us/v20/programming-basics/using-and-addressing-operands/addressing-operands/addressing-variables-in-data-blocks/overlaying-tags-with-at).
For finite inputs the extracted exponent e is in 0..254 and fraction f in
0..2^23-1. If e=0 the significand is f and power=-149. Otherwise the
significand is 2^23+f and power=e-150, in -149..104. These are the IEEE exact
value equations. Both integer extraction/conversion results fit INT/DINT;
the significand addition is at most 2^24-1. Repeated scaling of factor=1 by
0.5 or 2 is exact and remains normal binary64 in [2^-149,2^104]. Each loop
decreases abs(power) by one and performs at most 149 or 104 iterations.
The significand converts exactly to binary64 and its product has at most
24 significant bits with magnitude below 2^128, so that product is exact
and normal, or zero. Sign negation is exact. Consequently even the smallest
binary32 subnormal becomes its exact normal binary64 value; no floating
conversion or subnormal binary64 arithmetic can discard it. All arithmetic
and loops in this helper have been covered.
