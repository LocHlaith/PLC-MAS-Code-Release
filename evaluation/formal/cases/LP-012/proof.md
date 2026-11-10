# LP-012: complete signed-decimal parser

The native lemma contains the exact ten-way source character classifier. It
proves for all 256 CHAR encodings that acceptance is precisely ASCII 48..57,
the DINT digit is code-48, rejected characters produce zero, and the two sign
literals denote ASCII 43 and 45. No concrete string examples are used as proof.
The following source induction covers every remaining statement of the pinned
unchanged reference, including every evaluated arithmetic operation.

## Grammar and loop invariant

LEN returns n in 0..16. Empty input sets valid=FALSE. Otherwise the first
character is read in bounds and exactly one optional leading sign is consumed.
The resulting initial idx is 1 or 2. idx>n rejects a sign-only input.
At an entered iteration idx is in 1..n, valid is TRUE, and the substring from
the first digit position through idx-1 consists only of ASCII digits. mag is
its nonnegative mathematical decimal value, in 0..32768. digits is TRUE iff
that consumed substring is nonempty. Initially this holds with empty prefix,
mag=0 and digits=FALSE.

The native lemma establishes the next character's classification. A nondigit
sets valid=FALSE; subsequent arithmetic on mag is skipped. For a digit d in
0..9 the new mag is exactly 10*old_mag+d. The largest evaluated multiplication
is 327680 and largest addition is 327689, both in signed DINT range. The
separate multiplication also fits; there is no overflow before the rejection.
If the result exceeds 32768 the loop rejects immediately. Such a prefix
cannot be extended to a magnitude <=32768 by more decimal digits, so early
rejection cannot discard a valid signed INT. Otherwise the invariant extends
by one digit. idx increments from at most 16 to at most 17, fitting INT.

The rank n-idx+1 is a positive integer on loop entry and decreases by one on
every iteration, including a rejecting iteration. Thus at most 16 iterations
occur and every indexed read is in 1..n. If the loop completes with valid TRUE,
idx=n+1 and the entire digit suffix has been consumed. The explicit digits
check excludes an empty suffix. This proves the complete ASCII grammar, not
just a valid prefix. Every grammar-valid string of acceptable magnitude
maintains valid throughout; every nondigit, empty suffix or excessive
magnitude is rejected. Leading zeros and signed zero remain valid.

## Output, integer safety and repeated calls

For a negative sign the accepted magnitude is <=32768; otherwise it is
<=32767. Hence -mag lies in -32768..0 and positive mag in 0..32767. Unary
negation is evaluated in DINT and DINT_TO_INT is applied only in INT range.
All comparisons and assignments are within their declared types. The final
branch writes precisely the signed mathematical value with Error=FALSE, or
Value=0 with Error=TRUE. All temporaries influencing a read are initialized
on that call. There is no persistent private state and neither output is
read before its unconditional initialization. Therefore the argument applies
independently to every invocation and establishes P00-P02 and the shared
machine-integer safety convention. The source never
writes Text. No assumption about candidate-generated expected values is used.
