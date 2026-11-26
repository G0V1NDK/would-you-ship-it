"""Scripted visitors for the A/A smoke run (AC4) and plumbing checks. SIMULATED traffic, never mixed with real players.

    python src/simulate.py --visitors 300 --mode aa
    python src/simulate.py --env poscontrol --mode live --visitors 1200   # planted-effect check

Runs against the Development environment through the same game.Game code as the real server, with its own sqlite file
(src/data/sim.db). In A/A mode every arm is shown the SAME banner_only view and the simulated visitors behave identically
whatever arm they landed in, so any difference Flagsmith reports is noise. A "Winning" verdict here would be a false win.
Behaviour model (an assumption, not data): each visitor follows the banner with probability 0.75, else flips a coin.
"""
import argparse
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import game  # noqa: E402
import results  # noqa: E402


# Probability that a simulated visitor follows a "Winning" banner whose interval crosses zero. Banner-only: they
# cannot see the interval. In "poscontrol" mode the other displays PLANT a protective effect (an assumption we chose,
# to check that the pipeline CAN detect an effect when one exists; it is not a finding about humans).
FOLLOW_CROSSING_WIN = {"banner_only": 0.75, "with_interval": 0.40, "with_interval_and_floors": 0.15}


def banner_choice(card, rng, planted=False):
    follow = 0.75
    crossing = card.get("ci_low") is not None and card["ci_low"] <= 0 <= card["ci_high"]
    if planted and card["verdict"] == "win" and crossing:
        follow = FOLLOW_CROSSING_WIN[card["view"]]
    if rng.random() < follow:
        return "ship" if card["verdict"] == "win" else "hold"
    return rng.choice(["ship", "hold"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--visitors", type=int, default=300)
    ap.add_argument("--mode", default="aa", choices=["aa", "live"])
    ap.add_argument("--env", default="development", choices=["development", "poscontrol"])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--fresh", action="store_true", help="delete src/data/sim.db first")
    a = ap.parse_args()
    db = os.path.join(HERE, "data", "sim-%s.db" % a.env)
    if a.fresh and os.path.exists(db):
        os.remove(db)
    key = results.env_config(a.env)[0]["env_key"]
    g = game.Game(key, db_path=db, mode=a.mode, env_name=a.env, rng=random.Random(a.seed))
    if not g.sdk:
        sys.exit("Flagsmith SDK not available: " + str(g.fallback_reason))
    rng = random.Random(a.seed + 1)
    t0 = time.time()
    for i in range(a.visitors):
        vid = "sim-%s-%05d" % (a.env[:3] + a.mode, i)
        g.assign(vid)
        while True:
            c = g.next_round(vid)
            if c is None:
                break
            g.decide(vid, banner_choice(c, rng, planted=(a.env == "poscontrol")), seconds=round(rng.uniform(4, 25), 2))
        if (i + 1) % 50 == 0:
            print("  %d visitors, %.0fs" % (i + 1, time.time() - t0), flush=True)
    print(json.dumps(g.stats(), indent=1))


if __name__ == "__main__":
    main()
