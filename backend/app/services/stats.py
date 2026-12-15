"""
Before/after significance test for wrong-side riding rates.

Counts of independent events over time are modelled as Poisson. To compare two
recordings (k1 events in t1 hours vs k2 in t2 hours) we use the exact
conditional test: given n = k1 + k2, under "no change" k2 ~ Binomial(n, t2/(t1+t2)).
The rate-ratio confidence interval uses the usual log-normal approximation.
No SciPy needed.
"""
from __future__ import annotations

import math


def _binom_pmf(k: int, n: int, p: float) -> float:
    if p <= 0:
        return 1.0 if k == 0 else 0.0
    if p >= 1:
        return 1.0 if k == n else 0.0
    return math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
                    + k * math.log(p) + (n - k) * math.log(1 - p))


def binom_two_sided_p(k: int, n: int, p: float) -> float:
    """Exact two-sided p-value: sum of outcomes no more likely than the observed one."""
    if n == 0:
        return 1.0
    obs = _binom_pmf(k, n, p)
    total = sum(pr for i in range(n + 1) if (pr := _binom_pmf(i, n, p)) <= obs * (1 + 1e-9))
    return min(1.0, total)


def compare_rates(k1: int, t1_h: float, k2: int, t2_h: float) -> dict:
    """Compare 'before' (k1 in t1 hours) with 'after' (k2 in t2 hours)."""
    if t1_h <= 0 or t2_h <= 0:
        return {"ok": False, "reason": "missing duration"}
    r1, r2 = k1 / t1_h, k2 / t2_h
    n = k1 + k2
    p_val = binom_two_sided_p(k2, n, t2_h / (t1_h + t2_h)) if n else 1.0
    # rate ratio (after / before) with 0.5 continuity correction when a count is zero
    a, b = (k2 or 0.5), (k1 or 0.5)
    rr = (a / t2_h) / (b / t1_h)
    se = math.sqrt(1 / a + 1 / b)
    lo, hi = rr * math.exp(-1.96 * se), rr * math.exp(1.96 * se)
    change = (r2 - r1) / r1 * 100 if r1 > 0 else None
    significant = p_val < 0.05
    if n < 10:
        verdict = "Too few events to judge — record longer clips (aim for 20+ wrong-side riders in total)."
    elif significant and r2 < r1:
        verdict = "Statistically significant drop — the fix is very likely working."
    elif significant and r2 > r1:
        verdict = "Statistically significant increase."
    else:
        verdict = "No significant change yet — the difference could be chance. Record longer or repeat."
    return {
        "ok": True,
        "before": {"count": k1, "hours": round(t1_h, 3), "rate_per_hour": round(r1, 1)},
        "after": {"count": k2, "hours": round(t2_h, 3), "rate_per_hour": round(r2, 1)},
        "change_pct": round(change, 1) if change is not None else None,
        "rate_ratio": round(rr, 3),
        "ci95": [round(lo, 3), round(hi, 3)],
        "p_value": round(p_val, 4),
        "significant": significant,
        "verdict": verdict,
        "method": "Exact conditional Poisson test (binomial), 95% CI on the rate ratio",
    }
