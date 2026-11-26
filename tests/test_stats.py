import stats


def test_matches_live_flagsmith_payload():
    # Real smoke experiment from Stage 0: control 40 of 165, variation 54 of 135.
    # Flagsmith's own results endpoint returned lift 0.65, ci 0.08754616145197225..1.212453838548028,
    # chance_to_win 0.98824467735692.
    s = stats.summarize(165, 40, 135, 54)
    assert abs(s["lift"] - 0.65) < 1e-9
    assert abs(s["ci_low"] - 0.08754616145197225) < 1e-8
    assert abs(s["ci_high"] - 1.212453838548028) < 1e-8
    assert abs(s["chance_to_win"] - 0.98824467735692) < 1e-9


def test_floors_block_inference():
    assert stats.summarize(49, 10, 100, 20)["verdict"] == "collecting"
    assert stats.summarize(100, 4, 100, 20)["verdict"] == "collecting"
    assert stats.summarize(100, 10, 100, 4)["chance_to_win"] is None


def test_equal_arms_inconclusive_and_interval_symmetric():
    s = stats.summarize(1000, 100, 1000, 100)
    assert s["verdict"] == "inconclusive"
    assert abs(s["lift"]) < 1e-12 and abs(s["ci_low"] + s["ci_high"]) < 1e-9


def test_winning_banner_can_have_interval_crossing_zero():
    # one-sided >95% chance to win with a 95% two-sided interval that still includes zero
    s = stats.summarize(500, 15, 500, 31)
    assert s["verdict"] == "win" and s["ci_low"] < 0 < s["ci_high"]


def test_srm():
    assert stats.srm_p_value([30, 30, 30], [1 / 3] * 3) is None  # under 100 identities
    assert stats.srm_p_value([100, 100, 100], [1 / 3] * 3) > 0.99
    assert stats.srm_p_value([150, 100, 50], [1 / 3] * 3) < 0.001
    # chi-square sf known value: chi2=2 with 2 df -> exp(-1)
    assert abs(stats._chi2_sf(2.0, 2) - 0.36787944117) < 1e-8
