# CP-007: five-pump commands and total-order rank

The native lemma has two independent obligations. Its source control component
retains the exact rising-start calculation, enable latch, unconditional start
history update and the scalar instance of the source manual/automatic
assignment. It checks default initialization, stop priority, the latched
enable equation, post-history correspondence and the final command on every
call. Its rank component
is the exact five-iteration expansion of the source better=0 / conditional
better=better+1 loop, with each comparison result an arbitrary Boolean. It
proves 0<=better<=5 and better<3 iff no three of the five predicates are TRUE.
This universal bit relation checks the count/threshold machinery without
restricting any signed INT priority value or requiring a particular ordering.

## Lexicographic order and automatic selection

For pumps i,j in1..5 define j precedes i iff priority[j]>priority[i], or equal
priority and j<i. This is a strict total order: integer `>` orders unequal
priorities; ordinary integer `<` orders distinct equal-priority indices.
Irreflexivity, transitivity and the exactly-one-direction property follow by
splitting equal/unequal priority cases. These are comparisons only, with no
priority arithmetic or negation that could overflow at -32768.

Fix any i. Substituting each concrete comparison result into the universally
quantified native rank kernel proves that the exact source better is the
number of j preceding i. A five-element strict total order has unique ranks
0,1,2,3,4: remove the unique maximum key successively, or induct on the finite
ordered set. Hence better<3 selects exactly the first three descending-priority,
ascending-index keys, including arbitrary ties. This is exactly P03's sorted
set, not a candidate-computed expected output. The self predicate is FALSE;
allowing all five Boolean predicates freely in the lemma is a stronger domain.

## Loop correspondence, state and preservation

The manual outer FOR executes i=1..5. At each step only RunComd[i] is assigned
to enabled AND selection[i]; the scalar native control relation applies to
each of the five disjoint fields. Earlier/later fields and all priorities and
selections are untouched. In automatic mode the outer loop similarly writes
exactly one RunComd per i after the inner j=1..5 rank computation. Its temporary
better is reset for each i; after k inner iterations it is the cardinality of
preceding indices among1..k, bounded byk. The largest increment is4+1=5
(or5 in the stronger arbitrary-predicate kernel), representable INT. i,j advance
at most to6, also representable. All array reads/writes are within1..5. The
inner and outer natural loop ranks 6-j and6-i decrease; the whole call uses
at most25 comparisons and terminates.

enabled and previousStart are the persistent private state and start FALSE.
The source accepts start AND NOT previousStart, with stop winning on the same
invocation. previousStart is assigned the current start level on every call,
including stop, disabled and either mode. The native observer checks that
exact post-history correspondence. A held start during stop therefore cannot
restart a pump after stop is released; release and a new start edge are
required. This is the revised P01 rising-edge convention.

A standard
fresh caller record has all RunComd FALSE as stipulated by P00. The native
scalar projection checks this zero initialization and the complete latch/history
post-state. Copies of that same relation for every command field establish
P01 and P02 over every invocation. RunComd entry values are never read and all
five are overwritten, so no cross-pump or prior-command coupling is omitted.
Source writes only RunComd, proving P04 for every priority/selection bit.
The scalar abstraction therefore composes with the exact finite rank proof
to establish P00-P04 for the complete unchanged source, all signed INT
priorities, mode changes, starts/stops and selection changes.
