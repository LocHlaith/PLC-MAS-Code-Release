# CP-017: recipe management

This is the retained complete source argument; all three native lemmas must pass in the new execution.

The three native lemmas, checked source-decomposition premises and the explicit
mathematical lifting below establish P00..P05 for the pinned candidate. The
proof uses native checking and a source-specific mathematical argument.

Method: source-specific decomposition, native PLCverif lemmas and induction over
invocations. The exact source, contract, argument and three lemma inputs are pinned in plan.json.
The program and its interface are unchanged. No replacement-candidate claim is made.

## Search

At the start of loop iteration i, matchFound is true exactly when a nonzero
matching ID occurs in slots 1..i-1. If true, matchIndex is its smallest index;
otherwise matchIndex=0. The analogous statement holds for emptyFound/emptyIndex
and ID zero. Initialization at lines 65..68 establishes the invariant. Lines
71..78 record a match/empty slot only when no earlier one was found, preserving
it. The fixed FOR loop visits 1..10 and terminates at 11, without INT overflow.

find-minimum-ctl (`lemmas/find-minimum-ctl.scl`) checks the actual extracted loop
body, unrolled exactly ten times, for every independent combination of match and
empty predicates. The independent reverse traversal overwrites its answer and
thus specifies the minimum. No uniqueness or input restriction is used by this
lemma. Under the question's unique nonzero-ID invariant, the minimum matching
slot is the unique matching slot required by P01.

## Operations and complete records

The branch proof takes arbitrary indices m,e in 0..10 and four arbitrary edge
flags. It checks query/add/delete/modify priority, every status code, success
flags, error, the query-result frame, and the frame of every database slot.
The actual operation branch is extracted from source lines 81..128. Dynamic
access is replaced by ten guarded constant accesses; the search lemma proves
that every executed access selects exactly one of those ten valid slots.

For ID data, operations-id-bit (`lemmas/operations-id-bit.scl`) proves all copies
and the deletion-to-zero operation for one arbitrary bit. For opaque data,
operations-payload-bit (`lemmas/operations-payload-bit.scl`) proves the same
property for an arbitrary payload bit. Ingredient type, ratio and temperature
have identical copy routes in the retained source. No arithmetic or comparison
uses those payload fields. Bit projection therefore commutes with every executed
assignment, and lifting the Boolean result over all 16/32 bits proves complete
INT/REAL preservation. ID matching and the input-zero test are separate control
predicates; making them independent of the projected data bit overapproximates
the concrete inputs. The proof never samples or restricts REAL values.

Precisely, for each field bit b let pi_b project a storage value to that bit.
For every source copy x:=y, pi_b(after(x))=pi_b(before(y)); for the ID-zero
assignment, pi_b(after(x))=FALSE. All operation guards depend on edges, the
proved lookup indices and the separate ID-zero predicate, rather than on an
opaque payload bit. Thus projecting either before or after the operation yields
the same Boolean transition. Each native bit/frame equation consequently holds
for every bit b, giving componentwise equality of the complete records. The
three opaque fields' generated programs are checked to be identical under field
renaming, so one native payload lemma proves all three field-copy cases.

The retained complete-source review checked the exact record widths and four history variables,
all seventeen prefix assignments, the sole ten-slot loop, absence of statements
between phases, every field's complete copy/zero contexts, the opaque-field
renamings, and absence of additional loop/return transfers. The regenerated
native inputs must match the retained checked inputs. This accounts for the
whole original body, rather than merely attaching a verdict to a source hash.

## All invocations

Default initialization gives zero query result/status and false histories and
flags, as required by P00. Lines 49..57 compute the four edges and unconditionally
consume all current requests; induction gives lastRequest=previous sampled
request on every call, including lower-priority requests. Query and idle preserve
the database. Successful add writes a nonzero ID absent from the entry database
to an empty slot. Delete removes one ID. Modify writes the same matched ID.
These cases preserve unique nonzero IDs, so the search premise holds on the next
invocation. Every source loop is the fixed ten-iteration search. Consequently
every invocation completes and P00..P05 hold for every legal input sequence.

## Rebuild correspondence

The new reference is character-for-character identical to the prior source
after decoding its UTF-8 BOM and normalizing platform newlines. Its executable
body, declarations and interface are unchanged. The original complete source
review in commit e67331a8 checked the record widths, all seventeen prefix
assignments, the complete search and operation phases, field copy/zero contexts
and payload alpha-equivalence described above. The retained exact lemma inputs
are rerun with PLCverif; the new runner requires complete native outcomes,
preserves both typed source models in gzip form, and pins this argument and
the current source. No current positive result is imported from an old status.

The bitwise frame equations proved here establish the copy and hold equations
of specification 2.0, with zero numerical error. Request histories and unique nonzero IDs are preserved
by the invocation induction above. The parameter and observer definitions of
P00-P05 are unchanged. A replacement source must provide a new composition
argument and matching lemma inputs through --proof-package.
