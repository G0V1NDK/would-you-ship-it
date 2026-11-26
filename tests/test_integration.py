"""Integration test against a running local Flagsmith (Development environment only).

Skipped when Flagsmith or .state.json is not available. One test creates a real exposure: it adds one tracked
visitor to the DEVELOPMENT experiment (simulated traffic only, never Production). WYSI_IT_EXPOSE=0 skips it.
"""
import json
import os
import tempfile
import urllib.request
import uuid

import pytest

import game

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env_key():
    try:
        with open(os.environ.get("WYSI_STATE") or os.path.join(ROOT, ".state.json")) as f:
            return json.load(f)["wysi"]["environments"]["development"]["env_key"]
    except Exception:
        return None


def _flagsmith_up():
    try:
        with urllib.request.urlopen(game.API_URL.replace("/api/v1/", "/health"), timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


KEY = _env_key()
pytestmark = pytest.mark.skipif(not (KEY and _flagsmith_up()), reason="local Flagsmith or .state.json not available")


def _game():
    d = tempfile.mkdtemp()
    return game.Game(KEY, db_path=os.path.join(d, "it.db"), env_name="development")


def test_health_reports_flagsmith_on_and_flag_is_served():
    g = _game()
    h = g.health()
    assert h["flagsmith"] is True and h["fallback_reason"] is None and h["env"] == "development"
    flags = g.sdk.get_environment_flags()
    assert flags.get_flag(game.FLAG).enabled in (True, False)


def test_preview_assignment_is_untracked_and_makes_no_exposure():
    g = _game()
    a = g.assign("pv-" + uuid.uuid4().hex[:12], preview="with_interval")
    assert a["arm"] == "with_interval" and a["tracked"] is False


@pytest.mark.skipif(os.environ.get("WYSI_IT_EXPOSE") == "0", reason="WYSI_IT_EXPOSE=0: no real exposure wanted")
def test_real_assignment_comes_from_flagsmith_and_is_stable():
    g = _game()
    vid = "it" + uuid.uuid4().hex[:14]
    a = g.assign(vid)
    assert a["arm"] in game.VIEWS and a["tracked"] is True
    assert g.assign(vid)["arm"] == a["arm"]


def test_results_are_read_from_flagsmith_and_rollout_decides_on_them():
    """Reads the Development experiment's results through Flagsmith's REST API (no refresh, so no 429 cooldown is
    used up) and runs the rollout rule on the live payload as a dry run (nothing is applied)."""
    import results
    import rollout
    import metrics
    res = results.read("development", refresh=False)
    assert res["errors"] == [], res["errors"]
    names = {m["metric"] for m in res["metrics"]}
    if names:  # an experiment with no computed results yet returns an empty payload
        assert metrics.PRIMARY in names
        for m in res["metrics"]:
            for inf in m["inference"].values():
                if inf["ci_low"] is not None:
                    assert inf["ci_low"] <= inf["lift"] <= inf["ci_high"]
    decision, variant, reasons = rollout.decide(res)
    assert decision in ("wait", "control", "variant") and reasons
    assert (variant is not None) == (decision == "variant")
