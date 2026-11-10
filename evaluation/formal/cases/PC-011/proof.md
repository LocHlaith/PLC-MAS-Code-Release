# PC-011: full-domain pallet-bay induction

The native lemma seeds an arbitrary related pre-state and checks one complete
call against the fixed task rules. It checks every slot, TakenId, Count,
Status, and both updated edge histories. Its independent observer chooses
the highest empty cell or lowest occupied cell by explicit ordered guards;
it does not execute the reference loops as an output oracle.

## Exact expansion and finite equality quotient

The unchanged reference uses six fixed two-by-three loop nests. In the lemma
each nest is expanded into its exact six iterations. Increasing nests visit
(1,1),(1,2),(1,3),(2,1),(2,2),(2,3); the decreasing put nest visits their
reverse. Bounds/steps are constants; neither body changes an index or bound.
There is no RETURN or loop-dependent side effect beyond the body, and row/col
are not read outside those loops. Thus the expansion preserves every field.
All input/output ID fields are projected UINT->USINT with a domain 0..7;
the original type of the occupancy Count remains USINT and Status stays WORD.

This quotient covers the complete UINT domain, not a small sample of IDs.
At any call there are at most seven distinct nonzero IDs in the six slots
and the incoming PalletId. Choose an injective map from these values into
1..7 and map zero to zero. Every source ID guard is equality, inequality,
or comparison with zero; every ID update is exact copy or zero. These
operations commute with that injection. There is no arithmetic/order test
on IDs. The native lemma proves the projected relation for every such map,
including an incoming duplicate, zero, or a fresh ID in a full bay. Injectivity
then lifts every slot/TakenId equation back to its exact original UINT value.
Count/status/control/history are unchanged by the projection. Mapping may be
chosen afresh for the next one-step obligation; no across-call ID ordering or
fixed numerical class is assumed.

## Initialization, invariant and every property

Initially all slots and previous edge histories are zero/FALSE, matching P00.
The induction invariant is that live slot IDs are pairwise distinct and Count
equals the number of nonzero slots. On reset all six slots and outputs clear,
and the native checked histories consume both inputs. Otherwise both edges
conflict before either operation; put rejects zero before duplicate before
capacity; a successful put fills the greatest empty row-major cell. A take
returns and clears the least occupied cell, or returns empty status. Idle
and all rejected operations retain all six slots. TakenId and Status are
cleared each normal call. These are the complete P01-P05 case partition.

The native checks every post-slot and exact count for arbitrary related
unique pre-slots. A successful put introduces only a fresh nonzero ID; take
only deletes one; reset empties; other branches preserve. Thus uniqueness
is preserved and the checked poststate supplies the induction relation for
the next call. A six-term occupancy sum lies in 0..6: every cnt+1 is <=6 and
fits USINT. All indices in the exact original loops stay within their declared
bounds; signed INT increment/decrement reaches only 0..4. Every call terminates
after a finite number of six-iteration scans. The source's only persistent
private fields are the two histories, checked after every override and branch.
No source statement, ID value, invocation or original property is omitted.
