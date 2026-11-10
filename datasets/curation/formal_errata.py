"""Two representability corrections to the frozen release 2.0 contracts.

E001: with lo=0, hi=REAL_MAX and raw=32767, the required unipolar value
REAL_MAX*32767/27648 lies beyond every finite REAL's original tolerance.
E002: the exact mean of LREAL samples [2^54, 1] is 2^53+0.5. Its nearest
LREAL is 0.5 away, so absolute accuracy 1e-6 against that exact real is
impossible. Rounding the mathematical mean first preserves the original
absolute tolerance without an input-scale error allowance.

Original questions, statuses, histories and property IDs stay unchanged.
Targeted numerical tests keep the existing case IDs. The shared release 2.0
semantics remains byte-for-byte frozen.
"""
from copy import deepcopy


def apply_errata(specs):
    """Return release 2.0 specs with only CP-008 and CP-009 corrected."""
    corrected = deepcopy(specs)
    analog = corrected['CP-008']
    analog['version'] = '2.0.1'
    analog['conventions'] += (
        ' Numerical erratum E001 applies only to the successful numeric result in P03. '
        'Let r be the exact mathematical result of its original scaling equation. '
        'An output is accepted if either it is finite and '
        'abs(outputValue-r)<=1e-4+1e-6*abs(r), as in release 2.0, or it is the '
        'same signed infinity as RN32(r) when RN32(r) is infinite. '
        'RN32 means IEEE 754 binary32 round-to-nearest, ties-to-even, including '
        'overflow to signed infinity. Eligible infinity is permitted, not required: '
        'a finite output satisfying the original tolerance remains valid. '
        'NaN is not accepted. Intermediate overflow cannot justify infinity '
        'when the exact result does not meet this final-overflow condition.'
    )
    mean = corrected['CP-009']
    mean['version'] = '2.0.1'
    mean['conventions'] += (
        ' Numerical erratum E002: RN64 means IEEE 754 binary64 round-to-nearest, '
        'ties-to-even, applied to the exact mathematical sum(H)/len(H). '
        'The mean target in P04 is RN64(sum(H)/len(H)), or zero for empty H; '
        'retain the shared absolute LREAL tolerance 1e-6 against that target. '
        'The target and average are finite: a mean of finite samples lies '
        'within their finite convex hull. Intermediate overflow is not an '
        'acceptable result. No input-scale or relative error allowance is added.'
    )
    prop = next(p for p in mean['properties'] if p['id'] == 'P04')
    prop['definition'] = prop['definition'].replace('average=sum(H)/len(H)',
                                                 'average=RN64(sum(H)/len(H))')
    return corrected
