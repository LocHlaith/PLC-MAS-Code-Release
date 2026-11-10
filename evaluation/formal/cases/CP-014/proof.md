# CP-014: complete IPv4 parser and packed value

The native lemma retains the source digit predicate and exact character-to-
integer expression. For every CHAR encoding it establishes precisely ASCII
48..57 and digit=code-48; the dot literal is exactly ASCII 46. Source and lemma
hashes are fixed in the plan. The unchanged reference is proved below for all
STRING[254] inputs, including inputs longer than the accepted 15 characters.

## Decimal prefix and packed-prefix invariant

Let n=LEN(ipText), so 0<=n<=254. On every entered loop iteration 1<=i<=n.
For the consumed prefix while valid is TRUE, groups g is in 0..3; exactly g
nonempty digit segments have been closed by dots; each has 1..3 digits and
value 0..255. ipValue is their left-to-right base-256 encoding, so
0<=ipValue<=256^g-1. The open segment has digits d in 0..3 and decimal value
octet in 0..255, with octet=0 if d=0. Initially g=d=octet=ipValue=0.

A dot with d=0 rejects an empty segment. A dot with g>=3 rejects a fourth
separator before any packing arithmetic. Otherwise it packs the completed
segment, increments g and clears octet,d. Before that packing g<=2, hence
ipValue*256<=256^3-256 and adding octet is <=256^3-1; both fit UDINT. g+1<=3
fits INT. The invariant is preserved.

For a digit, the source checks d>=3 before multiplying. When d<=2, the old
octet has at most two decimal digits and is <=99. Thus octet*10<=990 and
adding digit<=999, both within UDINT. d+1<=3 fits INT. A result >255 rejects
immediately; decimal extension cannot reduce that value. Otherwise the open
segment invariant is preserved. All nondigit/nondot characters reject.
These guards enforce every length/range constraint before the next active
iteration; no invalid prefix can be repaired by later input.

## Completion, encoding and total correctness

Each iteration increments i from at most 254 to at most 255, fitting INT.
The natural rank n-i+1 decreases at each loop entry, so there are at most 254
iterations and every indexed read is in bounds. On normal completion i=n+1.
The final acceptance branch requires valid, g=3 and d>0. Together with the
invariant this is exactly four nonempty 1..3-digit segments in 0..255. Such
a string has length at most 4*3+3=15. Conversely every string satisfying that
grammar preserves valid and meets the final guard; all others return zero.

Before final packing g=3, so ipValue<=2^24-1. The product by 256 is <=2^32-256
and the sum with octet is <=2^32-1, both representable UDINT. The base-256
induction gives sum(a[j]*256^(3-j),j=0..3). The invalid branch sets ipValue=0.
For 0.0.0.0 this same zero is the correct valid encoding; there is no public
validity flag to distinguish it, as required by the interface.

All temporaries are assigned before use on each invocation; ipValue is
unconditionally initialized and no private state persists. The source only
reads ipText. Thus this total-correctness argument establishes P00-P02 on
every invocation, independently of prior outputs. Intermediate arithmetic,
indices and loop termination have all been accounted for.
