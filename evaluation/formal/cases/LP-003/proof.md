# LP-003: exact deadband decisions and bounded arithmetic

The source uses the finite IEEE order helper for all three guards, including
comparison against exact -Band without floating-point negation. The helper
proof below establishes the three precise mathematical predicates for the
entire finite input domain. The source block is otherwise unchanged.

The native lemma retains every control statement of the block. It replaces
the three proved comparisons by arbitrary Boolean predicates and each of
the two computed results by one arbitrary actual-result bit; zero becomes
FALSE. Its independent Boolean equation proves Error is the invalid-band
predicate and Correction selects zero or the positive/negative calculation
with exactly the required precedence. This holds for every bit sequence.
For a concrete invocation instantiate predicates with the exact comparisons
and calculated bits with the corresponding result bits, lifting the native
control conclusion to all 64 output bits, including exact invalid zero.

On a valid positive branch the exact result is Command-Band; on the negative
branch it is Command+Band. Both operands have absolute value <=1e6 and every
exact intermediate has absolute value <=2e6, so no overflow occurs. Binary64
rounding contributes at most 2^-52*2e6 <4.5e-10. If a target treats a subnormal
input/result as zero, at most three smallest-normal magnitudes 2^-1022 are
added to this bound. Thus the absolute error is below 1e-6, the LREAL absolute
tolerance alone. The guarded branch, Error flag and zero result remain exact.
All outputs are written on every invocation; no state or loops exist. These
facts prove P00-P03, independently on every call. The native lemma is a control
proof, and this separate full-domain arithmetic bound discharges its numeric
obligations; it is not presented as an IEEE arithmetic solver result.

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
