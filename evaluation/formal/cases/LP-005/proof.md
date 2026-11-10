# LP-005: sample-gated exact extrema and history

The finite IEEE order helper below proves the two replacement comparisons
Value<Minimum and Value>Maximum for the full finite LREAL domain. Every
extremum assignment is a same-type copy of Value or an exact reset zero.
No output arithmetic occurs and extreme magnitudes cannot overflow.

The native lemma keeps the entire source block control/edge-history code,
projects each of its three LREAL ports onto an arbitrary bit, replaces the
two proved comparison expressions by arbitrary Boolean predicates and reset
zeros by FALSE. An independent observer checks reset priority, first sample,
both subsequent extrema selections, exact no-sample hold, Valid, initial
zeros/invalid state, and the unconditional previous-Sample update, including
during reset. Predicates are allowed to vary arbitrarily between invocations.

For any concrete call, choose each predicate equal to its exact comparison
and the Value bit equal to the current input bit. Projection commutes with
every source copy and zero assignment; no guard reads projected payload bits.
The native invariant therefore holds separately for all 64 bits and every
invocation. On a further sample it copies exactly the lower Value or keeps
Minimum, and copies exactly the higher Value or keeps Maximum, giving the
mathematical min/max equations. Equal values, including signed zeros, retain
the old extremum, which is numerically the same exact minimum/maximum.
The no-sample and reset equations are exact bit equations. Related output
and edge history are checked after every native call, giving the induction
step as well as the initial case. There are no loops, and all helper branches
terminate. This proves P00-P04 without a bounded numeric sample restriction.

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
