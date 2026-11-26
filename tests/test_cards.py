import game


def test_bank_is_balanced_and_complete():
    cards = game.load_cards()
    for c in game.CLASSES:
        assert len([x for x in cards if x["truth"] == c]) == 16
    assert len({c["id"] for c in cards}) == len(cards)


def test_ground_truth_consistent():
    for c in game.load_cards():
        assert c["ship_correct"] == (c["truth"] == "true_winner")


def test_views_never_leak_truth_and_grow():
    for c in game.load_cards():
        b = game.card_for_view(c, "banner_only")
        i = game.card_for_view(c, "with_interval")
        f = game.card_for_view(c, "with_interval_and_floors")
        for out in (b, i, f):
            assert "truth" not in out and "ship_correct" not in out and "reveal" not in out
        assert "ci_low" not in b and "ci_low" in i and "n_control" not in i and "n_control" in f
