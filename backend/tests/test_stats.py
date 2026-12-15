from app.services.stats import binom_two_sided_p, compare_rates


def test_binomial_symmetry():
    assert abs(binom_two_sided_p(5, 10, 0.5) - 1.0) < 1e-9
    assert binom_two_sided_p(0, 10, 0.5) < 0.01


def test_clear_drop_is_significant():
    r = compare_rates(60, 1.0, 20, 1.0)
    assert r["significant"] and r["change_pct"] == -66.7 and r["ci95"][1] < 1


def test_small_counts_not_significant():
    r = compare_rates(4, 0.25, 2, 0.25)
    assert not r["significant"] and "Too few" in r["verdict"]


def test_unequal_durations():
    # same underlying rate (60/h) over 0.5 h and 2 h -> no change
    r = compare_rates(30, 0.5, 120, 2.0)
    assert not r["significant"] and abs(r["change_pct"]) < 1e-9
