# LP-008: CRC byte/bit recurrence and bounded frame induction

The native lemma retains the exact source byte-injection statements and the
entire conditional bit-update body, substituting one arbitrary BYTE for the
indexed read and zero-extending an arbitrary 16-bit initial CRC. It includes
the unchanged SHL definition from the common native runtime, including its
full factor table and the native conversion declarations. The invariant
checks the byte injection and all 16 bit equations independently, including
the absence of high result bits. Since XOR with one fixed byte mask is a
bijection, the CRC before the bit update ranges over every 16-bit value even
for each fixed byte. This covers every possible bit update, not merely CRCs
seen on short example messages.

## Correspondence of the native step to the specification

BYTE_TO_INT maps 0..255 exactly, INT_TO_DWORD zero-extends, and logical shift
by 8 multiplies that value by 256. Its maximum is 65280, so no shift overflow
or truncation changes injection. The runtime's UDINT modular multiplication
implements DWORD logical shift for every amount in 0..31; in this source the
only amounts are 8 and 1. The table supplies exactly 256 and 2. For a 16-bit
CRC, shifting by one is <=131070, so even that multiplication fits UDINT.

The tested high-bit predicate equals old bit 15. Masking the shifted value
with FFFF drops exactly old bit 15 and preserves bits 0..14 at new positions
1..15. XOR 1021 conditionally toggles exactly positions 12,5,0. The native
lemma proves all those result-bit equations and that the result is again
16-bit. They are precisely c'=((c<<1) AND FFFF) XOR (1021 if old bit15 else 0).
The update guard reads the old CRC before the shift, as required.

## Loop invariants, indexes and outputs

USINT Length is 0..255. The first guard rejects Length>32, writes Error=TRUE
and Checksum=0, and reads no Data element. Otherwise Error=FALSE,
limit=USINT_TO_INT(Length) is exact in 0..32 and crc starts at FFFF.
After k outer iterations, 0<=k<=limit, crc is the specified recurrence after
exactly Data[0..k-1] and remains in 0..65535. Initially this is the empty-frame
recurrence. On iteration i=k<limit, 0<=i<=31 gives an in-bounds byte. The
native injection result is exactly the required c XOR (byte<<8), still
16-bit. After j inner iterations, 0<=j<=8, the 16-bit CRC equals j applications
of the specified bit recurrence to that injected value. The native total
step theorem extends this invariant through j=8. This proves the outer
invariant at k+1 for arbitrary bytes and frames.

The outer rank limit-k and inner rank 8-j are nonnegative integers decreasing
at each iteration. Their INT indexes reach at most 32 and 9, and limit-1 is
in -1..31; all loop arithmetic fits INT. Length=0 executes no byte iteration
and leaves FFFF. Final DWORD_TO_WORD is exact because crc<=65535. This proves
P02 for every allowed length and all 256^Length byte sequences. All Data
references are reads, proving P03 for the entire input array. All used local
storage and outputs are initialized each call; no private state persists,
establishing P00. Together with the rejection branch this establishes P01
and completes all original properties on every invocation.
