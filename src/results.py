"""Read the experiment results from Flagsmith's REST API, respecting the 5-minute refresh cooldown.

The token never leaves this process: the server returns only the trimmed numbers to the browser.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import fs  # noqa: E402

import metrics  # noqa: E402
import stats  # noqa: E402

COOLDOWN = 300
PLANNED_SHARES = {"control": 0.34, "with_interval": 0.33, "with_interval_and_floors": 0.33}
ARM_LABEL = {"control": "banner_only"}
_lock = threading.Lock()
_STAMP = os.path.join(HERE, "data", "refresh.json")  # survives a server restart (Flagsmith's cooldown is server side)


def _load_stamps():
    try:
        with open(_STAMP) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_stamp(env_name, t):
    d = _load_stamps()
    d[env_name] = t
    try:
        with open(_STAMP, "w") as f:
            json.dump(d, f)
    except OSError:
        pass


def env_config(env_name):
    st = fs.load_state()
    w = st.get("wysi")
    if not w:
        raise RuntimeError("run python src/setup_experiment.py first")
    return w["environments"][env_name], st.get("token")


def refresh_if_due(env_name, force=False):
    """Ask Flagsmith to recompute at most once per cooldown. Returns a short status string."""
    cfg, token = env_config(env_name)
    with _lock:
        last = _load_stamps().get(env_name, 0)
        if not force and time.time() - last < COOLDOWN:
            return "cached (next refresh in %ds)" % int(COOLDOWN - (time.time() - last))
        _save_stamp(env_name, time.time())
    ek, eid = cfg["env_key"], cfg["experiment"]
    r1 = fs.call("POST", "/environments/%s/experiments/%s/exposures/refresh/" % (ek, eid), token=token)
    r2 = fs.call("POST", "/environments/%s/experiments/%s/results/refresh/" % (ek, eid), token=token)
    if 429 in (r1[0], r2[0]):  # Flagsmith says it refreshed recently: respect it and show the last numbers
        return "Flagsmith asked us to wait (HTTP 429): showing the last computed numbers"
    return "refresh %s/%s" % (r1[0], r2[0])


def read(env_name, local_stats=None, refresh=True):
    cfg, token = env_config(env_name)
    note = refresh_if_due(env_name) if refresh else "not requested"
    ek, eid = cfg["env_key"], cfg["experiment"]
    errors = []
    rc, res = fs.call("GET", "/environments/%s/experiments/%s/results/" % (ek, eid), token=token)
    ec, exp = fs.call("GET", "/environments/%s/experiments/%s/exposures/" % (ek, eid), token=token)
    if rc != 200:
        errors.append("results request failed (HTTP %s)" % rc)
    if ec != 200:
        errors.append("exposures request failed (HTTP %s)" % ec)
    res, exp = res or {}, exp or {}
    payload = ((res.get("results") or {}).get("payload")) or {}
    names = {mid: name for name, mid in cfg["metrics"].items()}
    out_metrics = []
    arm_counts = {}
    for m in payload.get("metrics", []):
        name = names.get(m.get("metric_id"), str(m.get("metric_id")))
        variants = m.get("variants", {})
        for arm, v in variants.items():
            arm_counts[arm] = max(arm_counts.get(arm, 0), v["n"])
        arms = {}
        for arm, v in variants.items():
            arms[ARM_LABEL.get(arm, arm)] = {"n": v["n"], "sum": v["sum"], "mean": (v["sum"] / v["n"]) if v["n"] else None}
        infer = {}
        for arm, inf in (m.get("inference") or {}).items():
            if inf is None:  # below the floors: Flagsmith shows "Collecting data"
                infer[arm] = {"lift": None, "ci_low": None, "ci_high": None, "chance_to_win": None,
                              "reading": "collecting data"}
                continue
            infer[arm] = {"lift": inf["lift"], "ci_low": inf["ci_low"], "ci_high": inf["ci_high"],
                          "chance_to_win": inf["chance_to_win"], "reading": reading(inf, name)}
        out_metrics.append({"metric": name, "arms": arms, "inference": infer,
                            "collecting": not infer or all(v["lift"] is None for v in infer.values())})
    srm = our_srm(arm_counts)
    return {"env": env_name, "refresh": note, "as_of": (res.get("results") or {}).get("as_of"),
            "flagsmith_srm_p_value": payload.get("srm_p_value"), "our_srm_p_value": srm,
            "srm_flag": srm is not None and srm < 0.001,
            "excluded_identities": ((exp.get("exposures") or {}).get("payload") or {}).get("excluded_identities"),
            "errors": errors,
            "metrics": out_metrics, "local": local_stats,
            "note": ("Plain reading rule: if the 95% interval crosses zero the result is inconclusive, "
                     "whatever the banner says. chance_to_win is already direction-aware for 'down' metrics.")}


def our_srm(arm_counts):
    """Our sample-ratio check over ALL planned arms. An arm missing from Flagsmith's payload counts as 0 identities
    (a real mismatch), so the planned shares always add up to 1."""
    if not arm_counts:
        return None
    return stats.srm_p_value([arm_counts.get(a, 0) for a in PLANNED_SHARES], list(PLANNED_SHARES.values()))


def reading(inf, metric_name):
    """Honest one-word reading from the interval, not from the banner."""
    lo, hi = inf["ci_low"], inf["ci_high"]
    if lo is None or hi is None:
        return "collecting data"
    if lo <= 0 <= hi:
        return "inconclusive (interval crosses zero)"
    down_is_good = metrics.down_is_good(metric_name)
    gain = (hi < 0) if down_is_good else (lo > 0)
    return "clear improvement (interval clear of zero)" if gain else "clear harm (interval clear of zero)"
