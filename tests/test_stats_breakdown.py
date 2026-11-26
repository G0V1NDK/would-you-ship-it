import os
import tempfile

import game
from test_game import FakeSDK


def test_stats_by_class_counts_only_real_tracked_players():
    d = tempfile.mkdtemp()
    g = game.Game("k", db_path=os.path.join(d, "t.db"), sdk=FakeSDK(), env_name="development")
    for i in range(8):
        vid = "visitor-%04d" % i
        g.assign(vid)
        while g.next_round(vid):
            g.decide(vid, "ship", seconds=3)
    g.assign("pv-xyz1abcd", preview="banner_only")
    while g.next_round("pv-xyz1abcd"):
        g.decide("pv-xyz1abcd", "ship", seconds=3)
    s = g.stats()
    total = sum(v["plays"] for arm in s["by_class"].values() for v in arm.values())
    assert total == 8 * 5
    for arm in s["by_class"].values():
        assert arm.get("true_winner", {"shipped_false": 0})["shipped_false"] == 0  # shipping a winner is never a false win
