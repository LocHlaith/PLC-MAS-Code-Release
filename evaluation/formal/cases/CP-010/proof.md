# CP-010: exact thermostat decisions and bounded scan timers

Every sensor/setpoint comparison uses FV_Decode32. The widening proof below
shows these are exact represented-value comparisons for all finite REAL
inputs, including negative subnormals in the sensor fault predicate. Display
assignments remain same-type REAL copies and preserve every bit exactly.

Use the following source/observer invariant at invocation entry. In cooling,
q0=TRUE, previous heater=FALSE, r0=0 and 1<=c0<=300. Outside cooling q0=FALSE,
c0=0, and either previous heater=FALSE,r0=0 or previous heater=TRUE,
1<=r0<=500. Fresh zero/FALSE storage satisfies its second case.

The native lemma retains the entire source FB statements, projecting its
four REAL ports to arbitrary Boolean payload bits, substituting the four
exact comparison predicates by arbitrary Booleans, and representing the
bounded DINT counters as INT. It seeds every related pre-state, not only
states encountered in a short test. The independent observer computes the
specified protection, cooling, heater and continuous-on equations, then checks
all public outputs, both exact display bits, private histories/counters, and
the full post-state invariant. For coherent comparisons belowSet and aboveSet
cannot both hold; for the stronger arbitrary-predicate lemma the observer
must retain the source's belowSet-first precedence. All bits are independent
of control and can be lifted by exact copy projection.

On entry with r0=500 and previous heater ON, trip is TRUE and forces the new
heater OFF. Otherwise any evaluated r0+1 is at most 500. A cooling increment
is evaluated only with c0<300, so its result is at most 300. All counter
operations therefore fit INT and original DINT, making the narrowing exact;
there is no wraparound or lost counter state. No remaining DINT arithmetic
exists. The verified post-invariant closes induction for unlimited calls.
The first on-command gives r=1, the 500th gives r=500, and the next call
trips with cooling count1. Cooling counts1..300 cover exactly300 off calls;
the following call can restart. Faults force off without canceling cooling.

The FB is loop-free. The widening helper's finite ranks are covered below.
Every original assignment and private field has a correspondence, proving
P00-P04 on the full finite REAL domain with the disclosed10ms timing policy.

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
