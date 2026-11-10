## Verdict

The candidate `FB_alarm_handling` correctly implements the fixed CP-003 contract, and the verification discharges every relevant source and proof obligation. I find the result complete.

## Source-to-SCL-to-model relation

`candidate_scl` is textually identical to `candidate.st`. The program uses only SCL-compatible constructs (IF/ELSIF/RETURN, REAL/BOOL/WORD types, and the literals 16#8001/16#8002/16#0000), so the CODESYS-to-Siemens-SCL binding is faithful rather than a repair or rename. The binding maps the five executable regions one-to-one into `FB_alarm_abstract`, preserving control structure and RETURN semantics: R1 (`loLevel>=hiLevel` -> error/8001/RETURN), R2 (`hystWindow>=hiLevel-loLevel` -> error/8002/RETURN), R3 (error:=FALSE, status:=0), R4 (high-alarm hysteresis), R5 (low-alarm hysteresis). There are no arrays, IN_OUT parameters, loops, recursion, or calls, so no array-bound, call-closure, or ranking-function obligations arise.

## Abstraction soundness

The six REAL comparisons are exactly the six booleans e1=`loLevel>=hiLevel`, e2=`hystWindow>=hiLevel-loLevel`, hs=`Value>hiLevel`, hc=`Value<hiLevel-hystWindow`, ls=`Value<loLevel`, lc=`Value>loLevel+hystWindow`. Because the contract uses ideal REAL arithmetic with tolerance-free strict Boolean thresholds, each comparison is an exact Boolean function of the input tuple and no rounding intervenes. The correspondence theorem in proof.md is a complete case analysis over R1..R5 and establishes per-scan equality of outputs and of the retained hiAlarm/loAlarm state from equal initial states; scan-by-scan correspondence follows by induction. The over-approximation direction is sound: alpha(D) is a subset of {0,1}^6 and the lemma proves the invariant over all 64 abstract inputs, hence in particular over every concrete image. This is a sound, complete abstraction, not an unproved one.

## Property coverage and non-tautology

P00 is checked against instance storage before the first call (hiAlarm/loAlarm FALSE, error FALSE, status 0). P01 checks the 8001-then-8002-then-0000 priority and error<->status<>0. P02 checks error -> hold(hiAlarm,loAlarm). P03 and P04 check the high/low hysteresis recurrences against pre_hi/pre_lo captured immediately before the call. The monitor derives expected values from the fixed predicate definitions rather than copying candidate decisions, so it is a genuine independent observer and not a tautological fv_ok. Every branch is realized by a legal input in the stated non-vacuity argument, including the e1/e2 overlap case (which the ELSIF priority correctly resolves to 8001).

## Native evidence and termination

The lemma ran NuSMV Classic BDD CTL model checking of `AG(EoC -> instance.fv_ok)` over the finite six-boolean-input abstract system; the report shows result Satisfied with cex_exists=false (583 ms, backend 99 ms). This is unbounded reachability, not bounded BMC. The earlier whole-source REAL monitor's backend timeout and its bounded `check_invar_bmc -k 20` attempt were correctly discarded, so no bounded pass is being misrepresented as a proof. Termination is trivial (no loops), memory frames are accounted (error/status are recomputed every scan on R1/R2/R3; hiAlarm/loAlarm hold otherwise), and the numeric domain is finite REAL with hystWindow>=0 as the stated environmental assumption.

## Hash identifiers

candidate_sha256 `a00b3dfe...` and native_result_sha256 `4f600521...` are reported as supplied. The internal result.json records candidate_sha256 `675254fb...` for the pinned SCL bytes; the two supplied source texts are identical, so this difference is a line-ending/serialization artifact and does not affect the established source-to-model relation.

No unresolved obligations remain.