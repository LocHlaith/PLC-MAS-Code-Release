# LP-004: resettable hysteresis with exact thresholds

All source comparisons use the finite IEEE ordering helper proved below.
Thus invalid means OnLimit<=OffLimit, above means Temperature>OnLimit, and
below means Temperature<OffLimit, with exact represented-value comparisons
even for subnormals. No configuration or temperature domain is narrowed.

The native lemma preserves the entire block except replacing these three
comparison expressions by arbitrary Boolean inputs and unused numeric ports
by BOOL. An independent one-bit observer applies reset/error priority, then
set, then clear, otherwise retains its previous demand. It also checks the
source's initial FALSE demand. The invariant proves both Error and Demand
against that observer for every input sequence, including changed thresholds.
All source commands and fields have been retained. For any concrete finite
numeric input sequence, substitute its three exact predicates in the native
result; source and observer steps then coincide by induction. No arithmetic
results or numeric data projection need approximating here. Demand holds
exactly at either threshold and inside the closed hysteresis interval.
The loop-free source/helper terminate on each call. Initialization and this
unbounded invocation invariant establish P00-P03.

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
