import os
import tempfile

import game
import rollout


class FakeFlag:
    def __init__(self, v, enabled=True):
        self.value = v
        self.enabled = enabled


class FakeSDK:
    """Stands in for the Flagsmith SDK: stable arm per identity, records events."""
    def __init__(self):
        self.events, self.exposures = [], []
        self.flag_on = True
        self._event_processor = self

    def flush(self):
        pass

    def get_environment_flags(self):
        sdk = self

        class Flags:
            def get_flag(self, name):
                return FakeFlag("banner_only", enabled=sdk.flag_on)
        return Flags()

    def get_experiment_flag(self, name, ident):
        self.exposures.append(ident)
        return FakeFlag(game.VIEWS[sum(map(ord, ident)) % 3])

    def track_event(self, name, identifier=None, value=None):
        self.events.append((name, identifier, value))


def make(mode="live"):
    d = tempfile.mkdtemp()
    sdk = FakeSDK()
    return game.Game("k", db_path=os.path.join(d, "t.db"), mode=mode, sdk=sdk, env_name="development"), sdk


def play(g, vid, choose):
    g.assign(vid)
    out = []
    while True:
        c = g.next_round(vid)
        if c is None:
            return out
        out.append(g.decide(vid, choose(c), seconds=5))


def test_same_arm_every_time_and_one_exposure():
    g, sdk = make()
    a1 = g.assign("visitor-0001")
    for _ in range(5):
        assert g.assign("visitor-0001")["arm"] == a1["arm"]
    assert sdk.exposures == ["visitor-0001"]  # AC2: assigned once, exposure recorded once


def test_five_rounds_four_classes_and_events():
    g, sdk = make()
    res = play(g, "visitor-0002", lambda c: "ship")
    assert len(res) == 5 and res[-1]["finished"]
    assert {r["truth"] for r in res} == set(game.CLASSES)
    names = [e[0] for e in sdk.events]
    assert names.count("seconds_to_decide") == 5
    assert names.count("shipped_false_winner") == sum(1 for r in res if not r["ship_correct"])
    assert names.count("first_call_correct") == (1 if res[0]["correct"] else 0)
    # replaying a finished visitor yields nothing
    assert g.next_round("visitor-0002") is None


def test_internal_and_preview_are_not_tracked():
    g, sdk = make()
    info = g.assign("pv-0001abcd", preview="with_interval")
    assert info["arm"] == "with_interval" and not info["tracked"] and info["internal"]
    play(g, "pv-0001abcd", lambda c: "ship")
    assert sdk.events == [] and sdk.exposures == []
    assert g.stats()["visitors_by_arm"] == {}


def test_aa_mode_shows_banner_to_everyone():
    g, _ = make("aa")
    for i in range(12):
        assert g.assign("visitor-aa%03d" % i)["view"] == "banner_only"


def test_first_card_blocked_within_arm():
    g, _ = make()
    firsts = {}
    for i in range(120):
        vid = "visitor-%04d" % i
        arm = g.assign(vid)["arm"]
        firsts.setdefault(arm, []).append(g.next_round(vid)["card_id"])
    cards = {c["id"]: c["truth"] for c in g.cards}
    for arm, ids in firsts.items():
        counts = [sum(1 for x in ids if cards[x] == cl) for cl in game.CLASSES]
        assert max(counts) - min(counts) <= 1, (arm, counts)


def test_bad_input():
    g, _ = make()
    for bad in ("", "short", "has space here", "x" * 80):
        try:
            g.assign(bad)
            assert False
        except ValueError:
            pass
    g.assign("visitor-0009")
    try:
        g.decide("visitor-0009", "maybe")
        assert False
    except ValueError:
        pass


def _res(lo, hi, lift, guard_lo=-0.1, collecting=False, srm=False, n=500):
    inf = {"with_interval": {"lift": lift, "ci_low": lo, "ci_high": hi, "chance_to_win": 0.97, "reading": "x"}}
    g = {"with_interval": {"lift": 0.0, "ci_low": guard_lo, "ci_high": 0.1, "chance_to_win": 0.5, "reading": "x"}}
    return {"srm_flag": srm, "metrics": [
        {"metric": "first_call_correct", "inference": inf, "collecting": collecting,
         "arms": {"banner_only": {"n": n}, "with_interval": {"n": n}}},
        {"metric": "shipped_false_winner", "inference": g, "collecting": False, "arms": {}}]}


def test_rollout_rule():
    assert rollout.decide(_res(0.05, 0.4, 0.2))[:2] == ("variant", "with_interval")
    assert rollout.decide(_res(-0.01, 0.4, 0.2))[0] == "control"  # banner may say Winning, interval crosses zero
    assert rollout.decide(_res(0.05, 0.4, 0.2, guard_lo=0.02))[0] == "control"
    assert rollout.decide(_res(0.05, 0.4, 0.2, collecting=True))[0] == "wait"
    assert rollout.decide(_res(0.05, 0.4, 0.2, srm=True))[0] == "control"


def test_titles_rarely_repeat_within_one_visitor():
    # only 12 titles exist for 64 cards; a visitor should see 5 different titles whenever the pool allows it
    g, _ = make()
    repeats = 0
    for i in range(60):
        vid = "visitor-t%04d" % i
        g.assign(vid)
        titles = []
        while True:
            c = g.next_round(vid)
            if c is None:
                break
            titles.append(c["title"])
            g.decide(vid, "hold", seconds=3)
        repeats += len(titles) - len(set(titles))
    assert repeats == 0


def test_rollout_waits_for_the_planned_sample():
    # floors met and interval clear of zero, but only 60 identities per arm: no decision yet
    d = rollout.decide(_res(0.05, 0.4, 0.2, n=60))
    assert d[0] == "wait" and "planned sample" in d[2][0]
    assert rollout.decide(_res(0.05, 0.4, 0.2, n=100))[0] == "variant"


def test_rollout_corrects_for_choosing_among_variants():
    # interval low end +1% for one of TWO variants: clear uncorrected, not clear once corrected for two comparisons
    two = _res(0.01, 0.39, 0.2)
    two["metrics"][0]["inference"]["with_interval_and_floors"] = {"lift": 0.0, "ci_low": -0.2, "ci_high": 0.2,
                                                                  "chance_to_win": 0.5, "reading": "x"}
    assert rollout.decide(two)[0] == "control"
    assert rollout.decide(_res(0.01, 0.39, 0.2))[0] == "variant"  # a single comparison needs no correction


def test_pending_card_cannot_be_rerolled():
    g, _ = make()
    g.assign("visitor-0100")
    first = g.next_round("visitor-0100")["card_id"]
    for _ in range(10):
        assert g.next_round("visitor-0100")["card_id"] == first  # same card until a decision is made
    g.decide("visitor-0100", "ship")
    assert g.next_round("visitor-0100")["round"] == 2


def test_preview_and_internal_need_their_own_id_and_never_touch_a_real_visitor():
    g, _ = make()
    for kw in ({"internal": True}, {"preview": "with_interval"}):
        try:
            g.assign("visitor-0101", **kw)  # a real-looking id may not be marked internal
            assert False
        except ValueError:
            pass
    g.assign("visitor-0101")
    assert g.assign("visitor-0101")["internal"] is False


def test_flag_flip_affects_new_visitors_not_assigned_ones():
    g, sdk = make()
    before = g.assign("visitor-0102")["arm"]
    # operator turns the experiment off: Flagsmith now serves the control value to everyone
    sdk.get_experiment_flag = lambda name, ident: FakeFlag("banner_only")
    assert g.assign("visitor-0102")["arm"] == before          # assigned visitors keep their arm (stable by design)
    assert g.assign("visitor-0103")["arm"] == "banner_only"    # new visitors get control


def test_first_contact_failure_is_retried_and_health_recovers(monkeypatch=None):
    g, sdk = make()
    ok = sdk.get_experiment_flag

    def boom(name, ident):
        raise RuntimeError("flagsmith down")
    sdk.get_experiment_flag = boom
    a = g.assign("visitor-0104")
    assert a["arm"] == "banner_only" and not a["tracked"]
    assert g.health()["flagsmith"] is False and "Flagsmith" in g.health()["fallback_reason"]
    sdk.get_experiment_flag = ok
    g._last_fail = 0  # skip the retry back-off
    b = g.assign("visitor-0104")
    assert b["tracked"] and g.health()["flagsmith"] is True and g.health()["fallback_reason"] is None


def test_flag_switched_off_gives_new_visitors_control_and_untracked():
    g, sdk = make()
    # Flagsmith keeps a multivariate value on a disabled flag: the game must still treat "off" as control
    sdk.flag_on = False              # the per-identity evaluation still returns a variation, as the real SDK does
    a = g.assign("visitor-0201")
    assert a["arm"] == "banner_only" and a["tracked"] is False
    assert g.stats()["visitors_by_arm"] == {}                  # not counted as an experiment participant


def test_flag_off_is_a_kill_switch_for_already_assigned_visitors():
    g, sdk = make()
    vid = "visitor-0301"
    while g.assign(vid)["arm"] == "banner_only":   # need a visitor on a variation to see the switch
        vid = vid[:-1] + chr(ord(vid[-1]) + 1)
    arm = g.assign(vid)["arm"]
    g.next_round(vid)
    g.decide(vid, "ship", seconds=3)
    n_events = len(sdk.events)
    sdk.flag_on = False
    g._flag_checked = None                          # skip the 5-second cache
    off = g.assign(vid)
    assert off["view"] == "banner_only" and off["tracked"] is False and off["flag_off"] is True
    assert off["arm"] == arm                        # stored arm kept
    card = g.next_round(vid)
    assert card["view"] == "banner_only" and "ci_low" not in card
    g.decide(vid, "hold", seconds=3)
    assert len(sdk.events) == n_events              # nothing sent while off
    sdk.flag_on = True
    g._flag_checked = None
    on = g.assign(vid)
    assert on["view"] == arm and on["tracked"] is True and on["flag_off"] is False


def test_flag_lookup_error_keeps_assigned_visitor_on_their_arm():
    g, sdk = make()
    vid = "visitor-0401"
    arm = g.assign(vid)["arm"]

    def boom():
        raise RuntimeError("flagsmith down")
    sdk.get_environment_flags = boom
    g._flag_checked = None
    a = g.assign(vid)
    assert a["view"] == arm and a["tracked"] is True


def test_health_reason_is_generic_and_recovers():
    g, sdk = make()
    def boom(name, ident):
        raise RuntimeError("secret-internal-detail http://10.0.0.5")
    sdk.get_experiment_flag = boom
    g.assign("visitor-0202")
    assert "secret-internal-detail" not in str(g.health())


def test_preview_can_switch_display_for_the_same_preview_id():
    g, _ = make()
    assert g.assign("pv-abcdefgh", preview="with_interval")["view"] == "with_interval"
    assert g.assign("pv-abcdefgh", preview="with_interval_and_floors")["view"] == "with_interval_and_floors"
    assert g.assign("pv-abcdefgh", preview="banner_only")["tracked"] is False


def test_rollout_does_not_crash_when_one_arm_is_still_collecting():
    # one variation has an interval, the other is still "collecting" (no interval): decide, do not raise
    mixed = _res(0.05, 0.4, 0.2)
    mixed["metrics"][0]["inference"]["with_interval_and_floors"] = {"lift": None, "ci_low": None, "ci_high": None,
                                                                    "chance_to_win": None, "reading": "collecting data"}
    d = rollout.decide(mixed)
    assert d[0] in ("variant", "control") and d[1] != "with_interval_and_floors"
    assert any("corrected lower end n/a" in r for r in d[2])


def test_our_srm_counts_a_missing_arm_as_zero():
    import results
    # all three arms on plan: no mismatch
    assert results.our_srm({"control": 102, "with_interval": 99, "with_interval_and_floors": 99}) > 0.5
    # one arm missing from the payload: the planned shares still add up to 1 and the gap is a real mismatch
    p = results.our_srm({"control": 150, "with_interval": 150})
    assert p is not None and p < 0.001
    assert results.our_srm({}) is None


def test_mistyped_preview_is_never_a_counted_player():
    g, sdk = make()
    a = g.assign("pv-typo0001", preview="with_intervall")  # typo: not a real view name
    assert a["tracked"] is False and a["internal"] is True
    play(g, "pv-typo0001", lambda c: "ship")
    assert "pv-typo0001" not in sdk.exposures
    assert not [e for e in sdk.events if e[1] == "pv-typo0001"]
