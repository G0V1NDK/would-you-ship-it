"""Peeking simulation on Flagsmith's documented formula (our re-implementation in src/stats.py, NOT Flagsmith code).
It uses src/stats.summarize, the SAME function that reproduces the live Flagsmith payload (sample variance), so the
numbers below and the validated formula cannot drift apart.

Run: .venv/bin/python tools/spikes/peek.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from stats import summarize  # noqa: E402


def run(seed, p=0.10, steps=40, step=50):
    """One A/A experiment (same true rate in both arms), looked at every `step` identities per arm."""
    r = random.Random(seed)
    nc = nt = cc = ct = 0
    seen = set()
    last = None
    for _ in range(steps):
        for _ in range(step):
            nc += 1; cc += r.random() < p
            nt += 1; ct += r.random() < p
        v = summarize(nc, cc, nt, ct)["verdict"]
        last = v
        if v in ("win", "lose"):
            seen.add(v)
    return seen, last


if __name__ == "__main__":
    S = 3000
    res = [run(i) for i in range(S)]
    pct = lambda f: 100 * sum(1 for r in res if f(r)) / S
    print("A/A runs", S, "(10% base rate), max 2000 per arm, a look every 50 per arm")
    print("any decisive banner (Winning or Losing) at SOME look:   %.1f%%" % pct(lambda r: bool(r[0])))
    print("  Winning at some look:                                %.1f%%" % pct(lambda r: "win" in r[0]))
    print("  Losing at some look:                                 %.1f%%" % pct(lambda r: "lose" in r[0]))
    print("  both Winning and Losing at different looks:          %.1f%%" % pct(lambda r: len(r[0]) == 2))
    print("decisive at the FINAL look only:                       %.1f%%" % pct(lambda r: r[1] in ("win", "lose")))
    print("  Winning at the final look:                           %.1f%%" % pct(lambda r: r[1] == "win"))
    print("  Losing at the final look:                            %.1f%%" % pct(lambda r: r[1] == "lose"))
