# LP-014: exact calibration decisions and bounded interpolation

This proof covers every finite input and coordinate of magnitude <=10^6,
including signed zeros and all binary64 subnormals. X and Y are read-only.
The self-contained reference adds an exact finite IEEE-order FC at all input/
endpoint/knot/interval decisions; the existing residual gap validation is
unchanged. No caller interface parameter is added.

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

## Exact decimal gap predicate

Write a=X[i+1], b=-X[i], d=a+b as a mathematical real, and let
c=binary64(0.001)=0x1.0624dd2f1a9fcp-10. The exact threshold q=1/1000 lies
strictly between the midpoint of prev(c),c and c. In particular
delta=q-c=-3/144115188075855872000 is about -2.0816681711721685e-20.
The source cut is the smallest binary64 value >=delta:
-0x1.89374bc6a7ef9p-66 = binary64(-2.0816681711721684e-20).
The immediately preceding binary64 value is <delta; these exact rational
inequalities characterize the cut independently of decimal print rounding.
For a represented binary64 residual e, e<delta iff e<cut.

First suppose both |a|,|b|>=2^-80. They are normal and each is an integer
multiple of 2^-132; all source TwoSum intermediates, if nonzero, are also
integer multiples of at least that fine quantum. Their magnitudes are far
below binary64 overflow (inputs <=10^6 and these sums/differences <=8*10^6)
and far above subnormal underflow. Therefore DAZ/FTZ changes no operation.
The source is the general TwoSum identity: s=RN(a+b), z=RN(s-a),
e=RN((a-RN(s-z))+RN(b-z)). Error-free addition gives d=s+e exactly and e is
itself representable. Its proof uses the standard rounding/overlap identity
for two finite round-to-nearest operands; no fast-TwoSum magnitude ordering
is assumed. If s<c, then d is below the prev(c)/c midpoint and hence belowq.
If s>c, d is above the c/next(c) midpoint and hence aboveq. If s=c, d<q iff
e<delta iff e<cut. These are exactly the source's three comparisons.

If either |a| or |b|<2^-80, its magnitude is <8.28e-25. If both are that
small the gap is far belowq and the source rejects, even if arithmetic is
flushed to zero. Otherwise let B be the other signed operand. A value within
2^-80 of B cannot crossq: aroundq the closest represented number is c, and
|c-q|>2e-20>2^-80, while all other binary64 values are farther away. Around
that threshold the tiny operand is also much less than half a binary64 ULP,
so the computed gap is B, whether the tiny operand is preserved or treated
as zero. For B<c the source rejects; for B>c it accepts. For B=c, inspect
the TwoSum statements in either operand order: z is0 orc, and residual is
the tiny operand or zero. Unary negation and any DAZ/FTZ effect can only
erase that tiny term. Its magnitude remains <2^-80 and cannot be <cut,
whose magnitude exceeds2e-20. Thus the source accepts, matching d>q.
Farther from the threshold no lost tiny term changes the first comparison.
This covers the remaining subnormal/intermediate cases without assuming
gradual underflow. Negative, zero and reversed gaps always reject.

Consequently each loop's Error contribution is exactly d<1/1000. Error is
cleared before all four intervals are inspected and never cleared inside
the loop. Its final value is their disjunction, proving P01 even if the
present reading would otherwise use an endpoint. The invalid branch sets
Value to positive zero and Clamped=FALSE, proving P02 exactly.

## Complete control and exact copies

For a valid table, every mathematical gap is at least1/1000, so X is strictly
increasing. Every finite input belongs to exactly one of eleven order types:
below X[0], equal X[0], between X[0]/X[1], equal X[1], ..., equal X[4], above
X[4]. Encode these as -1,0,1,...,8,9. The exact-order helper makes every
endpoint, knot and inclusive interval comparison equivalent to the associated
integer comparison with0,2,4,6,8. Both signed zeros denote the same knot.

The native lemma is the complete source control under this order-type map
and arbitrary single-bit Y/calculated values. Its loops are expanded over
their literal four/five bounds. The pure numeric gap computations become
four arbitrary invalid-interval predicates. It checks all errors, clamp flags
and output bits against an independent eleven-way piecewise equation. Every
knot bypasses interpolation and copies exactly the corresponding Y bit;
out-of-range values copy the nearest endpoint and only strictly outside
sets Clamped. All four validation predicates remain independent, so even an
unused interval invalidates the whole table. The final output is assigned
on every abstract input with position in-1..9.

For concrete source inputs choose invalid predicates equal to the exact
gap decisions just proved; when valid choose the unique order type. A Y copy
or zero commutes with projection onto each arbitrary bit. Choose calculated
bits equal to the actual arithmetic results in their intervals. The universal
native relation then proves the complete 64-bit copy/selection equations,
including signed-zero Y knots/endpoints, and exact flags. This establishes
P03 and the knot cases of P04, and isolates only the newly calculated-value
obligation below. Exact knot copies strengthen the shared numeric tolerance.
X/Y guards are never influenced by any Y/output bit.

## Interpolation accuracy, safety and all source statements

For the unique interior interval write d=X[i+1]-X[i]>=10^-3,
h=InputValue-X[i] with0<h<d, and v=Y[i+1]-Y[i]. Then d,h<=2*10^6,
|v|<=2*10^6, |v*h|<=4*10^12 and |v*h/d|<=2*10^6. All arithmetic is
binary64 and none can overflow. The denominator's rounded value is normal,
positive and at least d*(1-u)-3*eta, where u=2^-53 and eta=2^-1022.
There is no division by zero. With DAZ/FTZ allowed, one addition/subtraction
of represented inputs has error <=u*|exact result|+3*eta. The ordinary
relative-u rounding bound applies to normal multiplication/division, with an
additional eta for a flushed result. A flushed subnormal product operand
contributes at most its eta magnitude times the other operand (bounded here
by just over2*10^6); a flushed quotient numerator contributes at most eta
divided by the denominator (less than1001*eta). The denominator itself is
normal. Thus these erasures are propagated explicitly rather than incorrectly
assuming a universal relative bound for subnormal arithmetic.

In the product/division chain, the h<=d relation is essential: product
rounding after division contributes at most approximately u*|v|*h/d,
not u*(4*10^12)/(10^-3). Combining the three subtraction errors, product
rounding, denominator relative error, division rounding and final addition
gives the conservative absolute bound 32*u*10^6 + 10^20*eta <4*10^-9.
For clarity, numerator's principal relative error is at most4u against
|v|h; the denominator relative error is <2u, so division adds at most3u
against2*10^6. The final addition has magnitude at most3*10^6 before
rounding and contributes at most3*u*10^6; all higher-order terms are
absorbed by32*u*10^6. The product's additive underflow/DAZ terms are less
than10^8*eta and division increases those by less than1001; denominator
erasure/subtraction terms contribute less than10^11*eta after division.
Any erased tiny Y/input operand contributes at most its magnitude times
the bounded slope2*10^9. All such terms are covered by10^20*eta. This
bound is strictly less than the required absolute1e-6. If v or h is tiny,
the same additive eta bound covers a flushed product; no relative-only
assumption is made about subnormal arithmetic.

At exact knots the mathematical interpolation value on either adjacent
closed interval is Y[j], so the exact-copy branch also meets P04. Interior
intervals are unique; the source may not overwrite an interior result with
another interval. Thus all P04 cases are covered. The source never assigns
X or Y, proving exact componentwise P05 for all active/inactive cells.

The validation and interpolation loops use i=0..3 with i+1 in1..4; the knot
loop uses i=0..4. Every index and i increment (at most5) fits INT, all reads
are inbounds and all three loops terminate after4,5,4 iterations respectively.
Temporary gap,z,residual are assigned before use; atKnot is initialized on
its only read path. The helper is loop-free. No persistent private state
exists and the three outputs are completely assigned on every call, so P00
holds and this proof applies independently to every invocation. The exact
source hash pins every helper and block statement used by the composition.
