# CP-003: exact strict REAL hysteresis

FV_Decode32, proved below, widens each finite REAL exactly into a normal
binary64 value. Thus direct comparisons of decoded lo/hi/value are exact,
including subnormal REAL inputs. Unary subtraction is performed after this
widening, so negating a tiny REAL cannot silently discard it.

FV_CompareRealSum compares x to the exact real sum a+b (or a-b). Decoded
operands have at most 24 significant bits, magnitude below 2^128 and are
integer multiples of 2^-149. The sum has magnitude below 2^129. Every nonzero
TwoSum intermediate and residual is a multiple of 2^-149 and is a normal
binary64 number; overflow and subnormal flushing are impossible. The six
round-to-nearest TwoSum operations give s+e=a+b exactly: z=fl(s-a) and
e=fl(fl(a-fl(s-z))+fl(b-z)) recover the rounding residual. This is the
error-free addition identity, with neither underflow nor overflow here.
If x<s or x>s, x is a distinct binary64 number and the nearest-rounding
residual cannot cross that neighboring represented x. If x=s, the sign of e
decides the exact relation; e=0 gives equality. Therefore every returned sign
matches the mathematical predicate, including exact-threshold equalities.

The native lemma retains the complete FB statements and replaces precisely
these six exact numeric predicates by arbitrary Booleans. The independent
observer checks status 8001 before 8002, error equivalence, invalid alarm hold,
and separate high/low set-clear-hold equations. Initial alarm/error/status
storage is checked. The lemma quantifies over every predicate input sequence;
instantiate it with the six actual exact predicates to obtain the original
unbounded invocation invariant. No output arithmetic is approximated.
The FB and sum helper are loop-free; the widening helper has the finite
ranks proved below. All fields and statements are covered, establishing
P00-P04 on the original finite REAL domain with hystWindow>=0.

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
