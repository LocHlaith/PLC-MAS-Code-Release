# LP-002: Gray inversion by parallel prefix XOR

The width-validation lemma retains the exact 16-arm source CASE, false
default, Error equation and zero Position assignment. Its invariant checks
their complete truth table over all 256 Width encodings and all 65536 Gray
words. In the first 15 arms the hex limit is exactly 2^Width; Width=16 accepts
every WORD because Gray<2^16 always. Other Width values have no CASE arm and
remain invalid. This proves P01 and the zero/error part of P03 directly.

The decoding proof uses bit-vector algebra, checked by the independent native
parallel-prefix Boolean lemma. WORD_TO_DWORD zero-extends Gray, so its bits
g[i] are zero for every i>=16. Logical SHR by s maps bit i to old bit i+s and
fills with zero. For the actual constant shifts 1,2,4,8, the runtime's factor
table is respectively 2,4,16,256; unsigned division by these powers gives
exactly that logical shift, without overflow or division by zero.

Let x0[i]=g[i] for i>=0, with high bits zero. The four actual source updates
are xs[i]=xprev[i] XOR xprev[i+s] for s=1,2,4,8. By induction after stride s
the result is XOR(g[i+j],j=0..2*s-1). The inductive step XORs two adjacent,
disjoint ranges of length s, so every input bit occurs once. The native lemma
instantiates those exact per-bit equations on an arbitrary 16-bit suffix and
proves the final lowest bit equals XOR of all 16 inputs. For any output bit i,
choose its arbitrary suffix inputs as g[i]..g[i+15], with out-of-word bits
zero. The universally quantified native result therefore proves every output
bit of the actual four word updates; this is not a finite sample of Gray words.

Consequently decoded[i]=XOR(g[j],j=i..15). Under the validated width w, all
bits j>=w are zero. Thus decoded[w-1]=g[w-1] and decoded[i]=decoded[i+1]
XOR g[i] for i<w-1, exactly the required recurrence P02. Bits i>=w are zero,
so decoded<2^w<=65536. The intermediate XOR/right-shift results also retain
zero bits >=16, hence all DWORD_TO_DINT and DINT_TO_UINT conversions used by
the source are exact and in range. Position is that decoded nonnegative word.

Invalid input skips all decoding and leaves Position=0, completing P03.
All referenced temporaries are assigned first, the block has no persistent
private state and does not read old outputs; P00 therefore holds. The source
is loop-free and performs only fixed, bounded word operations. The projection
accounts for every executable source statement and applies independently to
every invocation, establishing the complete unchanged P00-P03 contract.
