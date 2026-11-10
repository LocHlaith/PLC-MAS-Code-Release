# CP-002: word edges, history and bounded population counts

The control lemma retains the complete source except the 64 count-update
clauses. It leaves their initial zero assignments in place. Counts never
influence any guard, mask, history assignment or flag, so this erasure is an
exact projection for those fields. The native invariant checks all initial
public fields and previousValue, both full 32-bit edge masks, all three flags,
and the post-call private history against an independent previous-input word.
Its observer starts at zero and updates only after checking outputs. Hence
induction gives P00, P01 and P03 for every possible word sequence, including
all 2^32 possible first-call inputs. Complement remains DWORD-wide.

For P02 the pinned source has exactly two interleaved 32-clause sequences.
For bit index j=0..31 the literal is 2^j (hex 00000001 through 80000000),
each literal occurs once for each direction, and the only assignment in that
clause increments the corresponding count iff that mask bit is nonzero.
Both counts start at zero on each invocation. The source masks remain fixed
throughout all clauses, and no rising-count assignment touches the falling
count or vice versa. Interleaving therefore preserves both individual prefix
invariants: after j clauses of a direction its count is the cardinality of
set bits at indices 0..j-1 of its fixed mask, in 0..j.

The second native lemma checks the exact conditional USINT increment at every
old count 0..31 and both selections: a selected update strictly increases the
count, remains <=32, and an unselected update holds exactly. USINT arithmetic
is modulo 256, so these constraints exclude wrap; ordinary bounded addition
then gives old_count+1 exactly. Thus each prefix extends by the indicator of
bit j and is bounded by j+1. At j=32 each count equals its required popcount
and is representable. No count arithmetic can overflow and no stale count is
read. This lifting accounts for every erased clause, not one concrete mask.

Every source statement is now covered: initial mask definitions, the two
count resets, all 64 updates, three flag equations and the final history
copy. The unused declared temporaries are never read and do not affect the
argument. The source contains no loop and always terminates. Its default
DWORD/USINT/BOOL storage values satisfy the initial observer relation.
The post-history equation is checked natively and counts have no persistent
influence, so the composition applies to every invocation. This establishes
all P00-P03 of the fixed original contract without any input restriction.
