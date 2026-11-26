"""Decide what to do with the finished experiment and (only with --apply) tell Flagsmith.

    python src/rollout.py --env production            # dry run: prints the decision and why
    python src/rollout.py --env production --apply    # POST .../complete/ (NOT reversible)

Rule (same honesty rule as the results page): a variation is shipped only if its 95% interval on the PRIMARY metric
(first_call_correct, up is good) is clear of zero on the good side AND the guardrail (shipped_false_winner) does not show
a clear increase. Otherwise: keep control. A banner that says "Winning" with an interval crossing zero does not count.
"""
import argparse
import os
import sys
from statistics import NormalDist

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import fs  # noqa: E402
import metrics  # noqa: E402
import results  # noqa: E402

# Planned sample: do not complete (or read a result as final) before every arm has this many identities on the primary
# metric. 100 per arm = the 300 finished players in the acceptance criterion. Below it the answer is "wait", not "control".
MIN_PER_ARM = 100
Z95 = 1.959964


def corrected_low(inf, k):
    """Lower end of the interval after a Bonferroni correction for choosing among k variations: the stored interval is
    a 95% two-sided one, so se = half-width / 1.96; recompute it at alpha 0.05 / k."""
    se = (inf["ci_high"] - inf["ci_low"]) / (2 * Z95)
    return inf["lift"] - NormalDist().inv_cdf(1 - 0.025 / k) * se


def decide(res, min_per_arm=MIN_PER_ARM):
    """Return (decision, variant_name_or_None, reasons). decision is control | variant | wait.

    wait = the planned sample has not been reached; the CLI never applies it. Selecting the best of k variations is
    corrected (Bonferroni); the other three metrics are descriptive only and are NOT used to decide (8 uncorrected
    comparisons would give about 0.4 false 'clear' results by chance alone).
    """
    by = {m["metric"]: m for m in res["metrics"]}
    prim, guard = by.get(metrics.PRIMARY), by.get(metrics.GUARDRAIL)
    reasons = []
    if res.get("errors"):
        return "wait", None, ["Flagsmith results could not be read (%s): wait, do not decide on missing data"
                              % "; ".join(res["errors"])]
    if res.get("srm_flag"):
        return "control", None, ["sample ratio mismatch flagged, comparison not trustworthy: keep control"]
    if not prim or prim["collecting"]:
        return "wait", None, ["primary metric still collecting data (floors not met): wait"]
    smallest = min((a["n"] for a in prim["arms"].values()), default=0)
    if smallest < min_per_arm:
        return "wait", None, ["planned sample not reached: smallest arm has %d identities, plan is %d per arm: wait"
                              % (smallest, min_per_arm)]
    best = None
    k = len(prim["inference"])
    for arm, inf in prim["inference"].items():
        # an arm can still be "collecting" (no interval) while another has numbers: no corrected end, never chosen
        lo = corrected_low(inf, k) if inf["ci_low"] is not None and inf["ci_high"] is not None else None
        ok = lo is not None and lo > 0
        reasons.append("%s: lift %s, interval %s to %s (corrected lower end %s) -> %s" % (
            arm, _p(inf["lift"]), _p(inf["ci_low"]), _p(inf["ci_high"]), _p(lo), inf["reading"]))
        if ok and (best is None or inf["lift"] > best[1]):
            best = (arm, inf["lift"])
    if best is None:
        return "control", None, reasons + ["no variation is clear of zero on the primary metric after correcting for "
                                           "%d comparisons: keep control" % k]
    g = (guard or {}).get("inference", {}).get(best[0])
    ceiling = max((a["mean"] for a in (guard or {}).get("arms", {}).values() if a.get("mean") is not None), default=0)
    if ceiling > 0.9:
        # In our own data most players ship at least one false winner in five cards, so this per-player rate sits near 1
        # and an interval for an *increase* has almost no room: the guardrail check is weak, say so.
        reasons.append("note: guardrail shipped_false_winner is near its ceiling (up to %.0f%% of players), so its "
                       "'clear increase' check can hardly fire; read the guardrail by eye" % (100 * ceiling))
    if g and g["ci_low"] is not None and g["ci_low"] > 0:
        return "control", None, reasons + ["guardrail shipped_false_winner clearly increased for %s: keep control" % best[0]]
    return "variant", best[0], reasons + ["ship %s" % best[0]]


def _p(x):
    return "n/a" if x is None else "%+.1f%%" % (100 * x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="production", choices=["production", "development", "poscontrol"])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--min-per-arm", type=int, default=MIN_PER_ARM,
                    help="planned sample per arm; below it the decision is 'wait' and --apply refuses (default %d)" % MIN_PER_ARM)
    a = ap.parse_args()
    res = results.read(a.env, refresh=False)
    decision, variant, reasons = decide(res, a.min_per_arm)
    print("results as of:", res["as_of"])
    for r in reasons:
        print(" -", r)
    print("DECISION:", decision, variant or "")
    if decision == "wait":
        print("not ready: nothing to apply yet" if a.apply else "not ready: keep collecting")
        return
    if not a.apply:
        print("dry run, nothing changed (add --apply to complete the experiment in Flagsmith)")
        return
    cfg, token = results.env_config(a.env)
    body = {"rollout_decision": decision}
    if decision == "variant":
        opts = fs.load_state()["wysi"]["options"]
        body["rollout_variant"] = opts[variant]
    code, out = fs.call("POST", "/environments/%s/experiments/%s/complete/" % (cfg["env_key"], cfg["experiment"]),
                        body, token=token)
    print("complete ->", code, out)


if __name__ == "__main__":
    main()
