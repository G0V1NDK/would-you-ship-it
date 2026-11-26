"""Our own re-implementation of the statistics Flagsmith documents for an occurrence metric.

NOT Flagsmith's code. Written from the documented formula (Flagsmith statistics glossary):
lift = (pt - pc) / pc, delta-method standard error with sample variance, chance_to_win = Phi(lift / SE),
95% interval = lift +/- 1.96 SE, floors of 50 identities and 5 conversions per arm,
Winning above 95%, Losing below 5%.
"""
import math
from statistics import NormalDist

PHI = NormalDist().cdf
MIN_IDENTITIES = 50
MIN_CONVERSIONS = 5
Z95 = 1.959964


def summarize(nc, cc, nt, ct):
    """Return a dict describing the comparison of treatment (nt, ct) against control (nc, cc).

    verdict is one of: 'collecting' (below floors), 'win', 'lose', 'inconclusive'.
    """
    out = {"n_control": nc, "conv_control": cc, "n_treatment": nt, "conv_treatment": ct,
           "lift": None, "ci_low": None, "ci_high": None, "chance_to_win": None, "verdict": "collecting"}
    if nc < MIN_IDENTITIES or nt < MIN_IDENTITIES or cc < MIN_CONVERSIONS or ct < MIN_CONVERSIONS:
        return out
    pc, pt = cc / nc, ct / nt
    lift = (pt - pc) / pc
    # sample variance (n - 1): this reproduces the live endpoint to ~5 decimals (see tests/test_stats.py)
    vc, vt = pc * (1 - pc) / (nc - 1), pt * (1 - pt) / (nt - 1)
    se = math.sqrt(vt / pc ** 2 + (pt ** 2) * vc / pc ** 4)
    if se == 0:
        return out
    c = PHI(lift / se)
    out.update(lift=lift, ci_low=lift - Z95 * se, ci_high=lift + Z95 * se, chance_to_win=c,
               verdict="win" if c > 0.95 else "lose" if c < 0.05 else "inconclusive")
    return out


def srm_p_value(counts, shares):
    """Chi-square goodness-of-fit p-value for observed arm counts against planned shares.

    counts, shares: lists of the same length; shares sum to 1. Returns None below 100 identities.
    Flagsmith flags SRM at p < 0.001 once there are at least 100 identities.
    """
    total = sum(counts)
    if total < 100 or len(counts) < 2:
        return None
    chi2 = sum((o - total * s) ** 2 / (total * s) for o, s in zip(counts, shares))
    return _chi2_sf(chi2, len(counts) - 1)


def _chi2_sf(x, k):
    """Survival function of chi-square with k degrees of freedom (regularised upper gamma)."""
    return _gamma_q(k / 2.0, x / 2.0)


def _gamma_q(a, x):
    if x <= 0:
        return 1.0
    if x < a + 1:  # series for P, then Q = 1 - P
        term = total = 1.0 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-12:
                break
        return 1.0 - total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    # continued fraction for Q (modified Lentz)
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
