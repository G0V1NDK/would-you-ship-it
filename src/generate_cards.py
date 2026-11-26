"""Generate the bank of simulated result cards with known ground truth.

Run:  python src/generate_cards.py        (writes src/data/cards.json, deterministic)

Every card is a snapshot of a SIMULATED experiment (our own random numbers, not real products).
Truth classes:
  true_winner   the variant really is better; the shown snapshot is decisive (Winning)
  true_loser    the variant really is worse; the snapshot is decisive (Losing)
  aa_null       no real difference; the snapshot is inconclusive, or (a few) a false Winning at the final look
  peeking_null  no real difference; an EARLY look showed Winning, the end of the run is not a win
Ship is the correct call only for true_winner. Everything else should be Hold.
"""
import json
import os
import random

import stats

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "cards.json")
PER_CLASS = 16
STEP = 50       # identities added per arm between looks
MAX_N = 2000    # per arm, last look

SCENARIOS = [
    ("Shorter signup form", "signup completed"),
    ("Annual plan shown first", "plan purchased"),
    ("New onboarding checklist", "first project created"),
    ("Bigger trial button", "trial started"),
    ("Sample data on first screen", "first query run"),
    ("Dark mode default", "second session started"),
    ("Single-page checkout", "order placed"),
    ("Social proof banner", "newsletter signup"),
    ("Guided setup quiz", "setup finished"),
    ("Pricing page FAQ", "contact sales clicked"),
    ("Autoplay product tour", "tour completed"),
    ("Referral prompt after purchase", "invite sent"),
]


def _run(rnd, p_c, lift, steps=MAX_N // STEP):
    """Simulate one experiment; return a list of snapshots (one per look)."""
    p_t = max(0.001, p_c * (1 + lift))
    nc = nt = cc = ct = 0
    looks = []
    for k in range(steps):
        for _ in range(STEP):
            nc += 1
            cc += rnd.random() < p_c
            nt += 1
            ct += rnd.random() < p_t
        looks.append(stats.summarize(nc, cc, nt, ct))
    return looks


def _card(idx, cls, scenario, base, true_lift, shown, final, look_no):
    title, metric = scenario
    ship_correct = cls == "true_winner"
    n = shown["n_control"]
    if cls == "true_winner":
        reveal = ("The variant really is better (true lift about %+d%%). Shipping was right." % round(100 * true_lift))
    elif cls == "true_loser":
        reveal = ("The variant really is worse (true lift about %+d%%). Hold was right." % round(100 * true_lift))
    elif cls == "peeking_null":
        reveal = ("There was no real difference (A/A). This early look (%d per arm) showed Winning by chance; "
                  "at the end of the run (%d per arm) the verdict was %s. Peeking fooled the banner."
                  % (n, final["n_control"], final["verdict"]))
    elif shown["verdict"] == "win":
        reveal = ("There was no real difference (A/A). Even at a fixed, late look (%d per arm) about 1 in 20 "
                  "such runs shows a false Winning. Hold was right." % n)
    else:
        reveal = "There was no real difference (A/A). Nothing to ship. Hold was right."
    return {
        "id": "c%03d" % idx, "truth": cls, "ship_correct": ship_correct,
        "title": title, "metric": metric, "base_rate": round(base, 3), "true_lift": round(true_lift, 3),
        "look": look_no, "shown": shown, "final": final, "reveal": reveal,
    }


def _first_look(looks, verdict):
    for i, s in enumerate(looks):
        if s["verdict"] == verdict:
            return i
    return None


def build():
    rnd = random.Random(20261126)
    cards = []
    counters = {c: 0 for c in ("true_winner", "true_loser", "aa_null", "peeking_null")}
    aa_false_win = 0
    tries = 0
    idx = 0
    while min(counters.values()) < PER_CLASS and tries < 200000:
        tries += 1
        scen = rnd.choice(SCENARIOS)
        base = rnd.choice([0.05, 0.08, 0.10, 0.12, 0.15, 0.20])
        # --- true winner / loser: decisive at a mid-to-late look
        if counters["true_winner"] < PER_CLASS and tries % 4 == 0:
            lift = rnd.uniform(0.25, 0.6)
            looks = _run(rnd, base, lift)
            k = rnd.randrange(14, len(looks))
            if looks[k]["verdict"] == "win":
                idx += 1
                cards.append(_card(idx, "true_winner", scen, base, lift, looks[k], looks[-1], k + 1))
                counters["true_winner"] += 1
            continue
        if counters["true_loser"] < PER_CLASS and tries % 4 == 1:
            lift = -rnd.uniform(0.25, 0.5)
            looks = _run(rnd, base, lift)
            k = rnd.randrange(14, len(looks))
            if looks[k]["verdict"] == "lose":
                idx += 1
                cards.append(_card(idx, "true_loser", scen, base, lift, looks[k], looks[-1], k + 1))
                counters["true_loser"] += 1
            continue
        looks = _run(rnd, base, 0.0)
        # --- peeking null: first Winning at an early look, but the end is not a win
        if counters["peeking_null"] < PER_CLASS and tries % 4 == 2:
            k = _first_look(looks, "win")
            if k is not None and 2 <= k <= 12 and looks[-1]["verdict"] != "win":
                idx += 1
                cards.append(_card(idx, "peeking_null", scen, base, 0.0, looks[k], looks[-1], k + 1))
                counters["peeking_null"] += 1
            continue
        # --- A/A null: mostly inconclusive late looks, a few (4) false Winning at a late look
        if counters["aa_null"] < PER_CLASS and tries % 4 == 3:
            k = rnd.randrange(14, len(looks))
            v = looks[k]["verdict"]
            if v == "inconclusive" and (counters["aa_null"] - aa_false_win) < PER_CLASS - 4:
                idx += 1
                cards.append(_card(idx, "aa_null", scen, base, 0.0, looks[k], looks[-1], k + 1))
                counters["aa_null"] += 1
            elif v == "win" and aa_false_win < 4:
                idx += 1
                cards.append(_card(idx, "aa_null", scen, base, 0.0, looks[k], looks[-1], k + 1))
                counters["aa_null"] += 1
                aa_false_win += 1
    assert min(counters.values()) >= PER_CLASS, counters
    rnd.shuffle(cards)
    return cards


def main():
    cards = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump({"generator": "src/generate_cards.py", "simulated": True, "cards": cards}, f, indent=1)
    by = {}
    for c in cards:
        by.setdefault(c["truth"], []).append(c)
    print("wrote %d cards to %s" % (len(cards), OUT))
    for k, v in sorted(by.items()):
        verdicts = {}
        for c in v:
            verdicts[c["shown"]["verdict"]] = verdicts.get(c["shown"]["verdict"], 0) + 1
        print("  %-13s %d  banner verdicts: %s" % (k, len(v), verdicts))


if __name__ == "__main__":
    main()
