"""Offline Monte Carlo: how often does each reading rule give a wrong call when there is NO effect (A/A), and how often
does it see a PLANTED effect? Uses src/stats.py (our re-implementation) and the same behaviour model as src/simulate.py.
No Flagsmith needed. SIMULATED visitors, assumption-based: not evidence about humans.

    .venv/bin/python tools/spikes/aa_mc.py
"""
import json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))
from stats import summarize  # noqa: E402

cards = json.load(open(os.path.join(HERE, "..", "..", "src", "data", "cards.json")))["cards"]
FOLLOW = {"banner_only": 0.75, "with_interval": 0.40, "with_interval_and_floors": 0.15}


def p_correct(arm, planted):
    """P(first call right) for one visitor in this arm, averaged over the card pool."""
    tot = 0.0
    for c in cards:
        s = c["shown"]
        follow = 0.75
        if planted and s["verdict"] == "win" and s["ci_low"] <= 0 <= s["ci_high"]:
            follow = FOLLOW[arm]
        right_if_follow = (s["verdict"] == "win") == c["ship_correct"]
        tot += follow * right_if_follow + (1 - follow) * 0.5
    return tot / len(cards)


def one_experiment(rng, n_total, planted):
    arms = list(FOLLOW)
    n = {a: 0 for a in arms}
    k = {a: 0 for a in arms}
    p = {a: p_correct(a, planted) for a in arms}
    for _ in range(n_total):
        a = rng.choice(arms)
        n[a] += 1
        k[a] += rng.random() < p[a]
    return [summarize(n["banner_only"], k["banner_only"], n[a], k[a]) for a in arms[1:]]


def run(n_total, planted, reps, seed=1):
    rng = random.Random(seed)
    banner_wrong = rule_wrong = rule_sig = banner_decisive = comps = 0
    for _ in range(reps):
        for s in one_experiment(rng, n_total, planted):
            comps += 1
            if s["verdict"] == "collecting":
                continue
            decisive = s["verdict"] in ("win", "lose")
            banner_decisive += decisive
            clear = s["ci_low"] > 0 or s["ci_high"] < 0
            rule_sig += clear
    return comps, banner_decisive / comps, rule_sig / comps


if __name__ == "__main__":
    reps = 3000
    print("first_call_correct, 3 arms, %d simulated experiments per row, 2 comparisons each (vs banner_only)" % reps)
    print("columns: share of comparisons where the BANNER is decisive (Winning or Losing) | where the INTERVAL excludes zero")
    for label, planted in (("A/A (no effect)", False), ("PLANTED effect", True)):
        for n_total in (150, 300, 600, 1200):
            comps, b, r = run(n_total, planted, reps)
            print("%-16s total visitors %5d: banner %5.1f%% | interval %5.1f%%" % (label, n_total, 100 * b, 100 * r))
