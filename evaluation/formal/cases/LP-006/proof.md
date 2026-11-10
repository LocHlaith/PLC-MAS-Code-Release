# LP-006: rolling history and total-correctness median proof

This proof applies to the pinned complete reference and specification 2.0.
The two native lemmas are components of the source proof below, not standalone
claims about the full median. The original finite input domain is unchanged.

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

## Chronological history and exact hold

At each call boundary let n=WindowCount. The invariant is 0<=n<=5,
Count=n, and Window[0..n-1] equals the observer's chronological list H, with
each value in [-1e6,1e6]. SamplePrev is the previous sampled Sample. Median
is zero for an empty history and otherwise the last computed statistical
median with the rounding bound below and exact min/max bound.
Default initialization gives n=Count=0, Window and Median zero and
SamplePrev=FALSE, establishing P00 and the relation.

The first native lemma seeds arbitrary n in 0..5, five arbitrary history
bits, the old median bit and the previous input. It retains the entire source
edge, reset and window-update control. The variable append is expanded into
five equality-guarded literal writes; because n<5 exactly one denotes the
original indexed cell. Its only other projection is replacement of the pure
temporary-copy/sort/median computation by an arbitrary resulting median bit.
The Count conversion and all persistent updates remain. Its independent
observer uses the six explicit suffix/append cases and checks every post
history bit, n, Count, Median, and SamplePrev, including exact no-edge holds.

Projection onto any one of the 64 bits commutes with all history copies,
zero and median hold. Choose the arbitrary calculated bit equal to that bit
of the actual median computed by the source; the lemma quantifies all bit
sequences. Therefore its result lifts to exact whole-LREAL history/hold
equations and the concrete computed median value, without assuming a reduced
numeric sample set. Reset clears all fields and consumes Sample. For a new
edge with n<5, the source appends at n and increments to n+1<=5. For n=5,
ascending assignments give Window'[i]=old Window[i+1] for i=0..3 and the new
value at 4; their reads are from cells not yet overwritten. This is exactly
suffix5(H++[Value]) in P01. Other calls assign neither Median nor Count nor
WindowCount/Window; this also gives an exact encoding hold, strengthening
the unchanged-history and median equations in P01/P02. The unconditional
history update consumes edges on reset as well as ordinary calls.

## Copy, compare-swap and complete sorting

Only an accepted non-reset edge enters the median computation; after its
window update 1<=n<=5. The first FOR copies exactly the active chronological
prefix to the private Sorted array. Its invariant after k iterations is
Sorted[0..k-1]=Window[0..k-1], while every Window cell is unchanged. Thus
sorting operates on a copy, never the persistent acquisition order.

For each adjacent comparison the exact IEEE helper establishes whether
Sorted[j]>Sorted[j+1] mathematically. The second native lemma retains the
three copy statements and Swapped assignment, with the two addressed cells
renamed 0,1 and their comparison replaced by its actual Boolean outcome.
It proves both exact copied bits and the swap flag for arbitrary input bits
and either outcome. Lifting over all 64 bits proves a true exchange if
strictly out of order and exact preservation otherwise. Therefore each
iteration preserves the complete multiset, including duplicate values and
signed-zero encodings, and touches no other element or persistent field.

Let I be the number of strict inversions among the n active sorted cells:
I=cardinality({(p,q):0<=p<q<n AND Sorted[p]>Sorted[q]}). It lies in 0..10.
Exchanging a strictly inverted adjacent pair removes exactly its one inversion.
For every other cell the total inversions involving that cell and this pair
are unchanged. Therefore each swap strictly decreases I by one. A pass
marked Swapped contains at least one such decrease. At most ten marked
passes can occur, followed by an unmarked terminating pass: at most eleven
passes total. On an unmarked pass every adjacent pair is ordered; none of
its comparisons changes the array, so all adjacent inequalities hold at exit.
Transitivity of exact finite real order gives a nondecreasing active prefix.
For n=1 the pass is skipped and this conclusion already holds.

## Central selection, rounding and exact output bounds

For odd n=1,3,5 the index (n-1)/2 is respectively 0,1,2; the source copies
that sorted value exactly. For even n=2,4 the two indices n/2-1 and n/2
are respectively (0,1) and (1,2). Let these represented values be a<=b.
Their exact statistical median is z=(a+b)/2 in [a,b]. All values have
magnitude <=1e6, so the computed sum is bounded by 2e6 and cannot overflow.

For ordinary round-to-nearest binary64 arithmetic, the sum's absolute
rounding error is at most 2e6*2^-53. Division by the exact power two adds
no normal rounding error. Allowing the target's DAZ/FTZ profile, replacing
each subnormal input/output by signed zero adds only a few times the least
normal magnitude eta=2^-1022. A conservative total absolute bound on the
computed average is 2e6*2^-53+4*eta < 1e-9, well inside the shared 1e-6
arithmetic tolerance. Every operation remains finite.

The source then uses exact IEEE order to clamp the computed average into
the exact interval [a,b]. This also handles positive/negative subnormal pairs
whose arithmetic average might flush outside their interval. Since z lies
inside [a,b], this interval projection cannot increase absolute error to z.
The final median is within tolerance and exactly between a and b, hence
between min(H) and max(H). The odd copy case has the same exact bound with
zero numeric error. No-sample holds reuse this proved value exactly.
These facts establish P02 and P03, including warm-up, empty reset and all
finite subnormal inputs; no input narrowing or candidate-output oracle is used.

## Index, arithmetic and invocation closure

Appending uses n in 0..4; the full-window shift addresses only 0..4. Copy i
is in 0..n-1 with exit n<=5. Each sort j is in 0..n-2 with j+1<=n-1<=4;
the loop exit is n-1<=4. All INT arithmetic, MOD/division indices and the
n+1 increment fit their types; INT_TO_USINT is applied only in 0..5. Every
temporary is assigned before use on each active path; inactive Sorted cells
are never read. Each FOR has at most five iterations and the REPEAT rank
argument above proves termination. The helper is loop-free. All original
source state and statements have now been accounted for. The checked history,
count and edge post-relation plus the sorting/numeric conclusions establish
the induction relation for the next call, completing P00-P03 for all calls.
