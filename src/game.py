"""Game logic: assign a result view through Flagsmith, serve cards, score calls, send events.

No HTTP in here, so server.py (real players) and simulate.py (scripted visitors) share exactly the same code path.

Flagsmith is the core:
  * the arm (`banner_only`, `with_interval`, `with_interval_and_floors`) comes ONLY from the Flagsmith flag
    `result_view`, read with get_experiment_flag(), which also records the exposure;
  * every outcome is sent as a Flagsmith event, and the results page reads Flagsmith's own results.
If Flagsmith cannot be reached the visitor gets the control view and nothing is tracked (fallback is visible in /api/health).
"""
import json
import os
import random
import re
import sqlite3
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FLAG = "result_view"
CONTROL_VIEW = "banner_only"
VIEWS = ["banner_only", "with_interval", "with_interval_and_floors"]
ROUNDS = 5
CLASSES = ["true_winner", "true_loser", "aa_null", "peeking_null"]
VISITOR_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PV_PREFIX = "pv-"          # preview/internal visitors live in their own id namespace, so a real visitor id is never marked internal
FLAG_TTL = 5               # seconds a "flag is on/off" lookup is reused, so a switch-off reaches new visitors within seconds
RETRY_AFTER = 15           # seconds between attempts to reach Flagsmith for a visitor whose first attempt failed
ALLOW_INTERNAL = os.environ.get("WYSI_ALLOW_INTERNAL", "1") != "0"  # ?internal=1 / ?preview= lower N only; 0 disables them
# One definition of "a real, counted play": not internal, and the visitor was exposed to Flagsmith (tracked).
# The same two conditions as plain column filters, used wherever the visitors table is queried directly.
V_NOT_INTERNAL = "internal=0"
V_TRACKED = V_NOT_INTERNAL + " and tracked=1"
REAL_VISITOR = ("exists(select 1 from visitors v where v.visitor_id=p.visitor_id and v.env=p.env and "
                + V_TRACKED.replace("internal", "v.internal").replace("tracked", "v.tracked") + ")")
# One variable drives everything: FLAGSMITH_URL=http://localhost:8500/api/v1 (shared) or http://localhost:8101/api/v1 (own stack).
_BASE = os.environ.get("FLAGSMITH_URL", "http://localhost:%s/api/v1" % os.environ.get("FS_PORT", "8101")).rstrip("/")
API_URL = os.environ.get("FLAGSMITH_API_URL", _BASE + "/")
EVENTS_URL = os.environ.get("FLAGSMITH_EVENTS_URL", _BASE.rsplit("/v1", 1)[0] + "/")

BANNER = {"win": "Winning", "lose": "Losing", "inconclusive": "Inconclusive", "collecting": "Collecting data"}


def load_cards(path=None):
    path = path or os.path.join(HERE, "data", "cards.json")
    with open(path) as f:
        return json.load(f)["cards"]


def card_for_view(card, view):
    """The part of a card a visitor may see in this view. Ground truth is never included."""
    s = card["shown"]
    pct = lambda x: None if x is None else round(100 * x, 1)
    out = {"card_id": card["id"], "title": card["title"], "metric": card["metric"],
           "banner": BANNER[s["verdict"]], "verdict": s["verdict"],
           "chance_to_win": pct(s["chance_to_win"]), "view": view}
    if view in ("with_interval", "with_interval_and_floors"):
        out.update(lift=pct(s["lift"]), ci_low=pct(s["ci_low"]), ci_high=pct(s["ci_high"]))
    if view == "with_interval_and_floors":
        out.update(n_control=s["n_control"], n_treatment=s["n_treatment"],
                   conv_control=s["conv_control"], conv_treatment=s["conv_treatment"],
                   floors_ok=s["verdict"] != "collecting", min_identities=50, min_conversions=5)
    return out


class Game:
    def __init__(self, env_key, db_path=None, mode="live", cards=None, sdk=None, env_name="production",
                 rng=None):
        """mode 'live' shows the assigned view; mode 'aa' shows banner_only to everyone (A/A smoke run)."""
        self.env_key = env_key
        self.env_name = env_name
        self.mode = mode
        self.cards = cards or load_cards()
        self.rng = rng or random.Random()
        self.by_class = {c: [x for x in self.cards if x["truth"] == c] for c in CLASSES}
        self.lock = threading.Lock()
        self.db = sqlite3.connect(db_path or os.path.join(HERE, "data", "plays.db"), check_same_thread=False)
        self._init_db()
        self.fallback_reason = None
        self._last_fail = 0.0
        self._flag_checked = None
        self.sdk = sdk if sdk is not None else self._make_sdk()
        if not self.sdk and not self.fallback_reason:
            self.fallback_reason = "no Flagsmith environment key"

    # ---------- Flagsmith ----------
    def _make_sdk(self):
        if not self.env_key:
            return None
        try:
            import flagsmith
            from flagsmith.analytics import EventProcessorConfig
            return flagsmith.Flagsmith(
                environment_key=self.env_key, api_url=API_URL, enable_events=True,
                request_timeout_seconds=3,
                event_processor_config=EventProcessorConfig(events_api_url=EVENTS_URL, max_buffer_items=1,
                                                            flush_interval_seconds=2))
        except Exception as e:  # SDK missing or not reachable at start-up
            self._fail(e)
            return None

    def _flush(self):
        # The SDK exposes no public flush on Flagsmith(); the event processor has one. A failure is logged and shown
        # in /api/health instead of being swallowed.
        # (Checked in flagsmith 5.5.0: no public flush method.) If a later SDK drops the attribute, the processor's own
        # 2-second interval flush still sends the events, so a missing attribute is not an error.
        ep = getattr(self.sdk, "_event_processor", None)
        if ep is None or not hasattr(ep, "flush"):
            return
        try:
            ep.flush()
        except Exception as e:
            self._fail("event flush failed: %s" % e)

    def _fail(self, reason):
        """Full detail goes to the server log; /api/health only gets a short, generic label."""
        detail = str(reason)[:200]
        self.fallback_reason = "Flagsmith unreachable or erroring (details in the server log)"
        self._last_fail = time.time()
        print("warning: %s" % detail, file=sys.stderr)

    def _ok(self):
        """A Flagsmith call worked: clear an earlier outage message so /api/health recovers."""
        if self.sdk:
            self.fallback_reason = None

    def _flag_on(self):
        """Is `result_view` switched on in this environment? Looked up at most every FLAG_TTL seconds."""
        now = time.time()
        if self._flag_checked is None or now - self._flag_checked[0] > FLAG_TTL:
            fl = self.sdk.get_environment_flags().get_flag(FLAG)
            self._flag_checked = (now, bool(fl.enabled))
        return self._flag_checked[1]

    def _assign_from_flagsmith(self, visitor_id, internal):
        """Return (view, tracked). internal visitors read the flag WITHOUT recording an exposure."""
        if not self.sdk:
            return CONTROL_VIEW, False
        try:
            if internal:
                value = self.sdk.get_identity_flags(visitor_id).get_feature_value(FLAG)
                self._ok()
                return (value if value in VIEWS else CONTROL_VIEW), False
            if not self._flag_on():
                # Switched off in this environment: new visitors get control and are not part of the experiment.
                # Checked on the ENVIRONMENT flag: Flagsmith's per-identity evaluation of this experiment flag keeps
                # reporting enabled=true and a variation after the flag is turned off (seen live, 28 Nov 2026).
                self._ok()
                return CONTROL_VIEW, False
            flag = self.sdk.get_experiment_flag(FLAG, visitor_id)
            self._ok()
            value = flag.value
            return (value if value in VIEWS else CONTROL_VIEW), True
        except Exception as e:
            self._fail(e)
            return CONTROL_VIEW, False

    # ---------- storage ----------
    def _init_db(self):
        with self.lock:
            self.db.executescript("""
            create table if not exists visitors(
              visitor_id text, env text, arm text, tracked integer, internal integer, first_seen real,
              primary key (visitor_id, env));
            create table if not exists plays(
              visitor_id text, env text, round integer, card_id text, truth text, choice text, correct integer,
              seconds real, arm text, shown_view text, ts real, primary key (visitor_id, env, round));
            create table if not exists pending(
              visitor_id text, env text, round integer, card_id text, served_at real,
              primary key (visitor_id, env));
            """)
            self.db.commit()

    # ---------- public API ----------
    def assign(self, visitor_id, internal=False, preview=None):
        """One assignment per visitor for the whole session (FR4, AC2). Returns a dict for the client.

        Stable on purpose: a visitor who already has a row keeps that arm (it is never re-drawn). Switching the
        `result_view` flag OFF is a kill switch for everyone: new visitors get control, untracked; visitors who
        already have an arm see control and send no events while it is off, and return to their arm when it is
        switched on again. Pausing or stopping the experiment does not change what Flagsmith serves, so it changes
        nothing here.
        Two exceptions. (1) A visitor whose very first Flagsmith call failed (stored as control, untracked) is retried,
        after RETRY_AFTER seconds, until a play has been recorded; if Flagsmith only recovers after that, the visitor
        finishes the five cards on the control display, untracked, and is not counted in any result (known limit).
        (2) With the flag switched off in Flagsmith, new visitors get control and are untracked (see _assign_from_flagsmith).
        """
        if not VISITOR_RE.match(visitor_id or ""):
            raise ValueError("bad visitor id")
        wants_internal = bool(internal) or preview in VIEWS or (visitor_id or "").startswith(PV_PREFIX)
        if wants_internal:
            internal = True  # a pv- id is never a counted player, even with a mistyped ?preview= value
            if not ALLOW_INTERNAL:
                raise ValueError("internal and preview modes are disabled on this server")
            if not visitor_id.startswith(PV_PREFIX):
                raise ValueError("internal/preview visitors must use a %s id" % PV_PREFIX)
        with self.lock:
            row = self.db.execute("select arm, tracked, internal from visitors where visitor_id=? and env=?",
                                  (visitor_id, self.env_name)).fetchone()
        if row is None:
            if preview in VIEWS:
                arm, tracked = preview, False
                internal = True
            else:
                arm, tracked = self._assign_from_flagsmith(visitor_id, internal)
            with self.lock:
                self.db.execute("insert or ignore into visitors values (?,?,?,?,?,?)",
                                (visitor_id, self.env_name, arm, int(tracked), int(bool(internal)), time.time()))
                self.db.commit()
        else:
            arm, tracked, internal = row[0], bool(row[1]), bool(row[2]) or visitor_id.startswith(PV_PREFIX)
            if preview in VIEWS and internal and arm != preview:
                # a preview visitor asked for another display: show it (previews are never sticky, never tracked)
                arm = preview
                with self.lock:
                    self.db.execute("update visitors set arm=? where visitor_id=? and env=?",
                                    (arm, visitor_id, self.env_name))
                    self.db.commit()
            if (not tracked and not internal and self.sdk and time.time() - self._last_fail > RETRY_AFTER
                    and not self._played(visitor_id)):
                arm2, tracked2 = self._assign_from_flagsmith(visitor_id, False)
                if tracked2:
                    arm, tracked = arm2, True
                    with self.lock:
                        self.db.execute("update visitors set arm=?, tracked=1 where visitor_id=? and env=?",
                                        (arm, visitor_id, self.env_name))
                        self.db.commit()
        paused = False
        if tracked and not internal and self.sdk and not self._flag_on_safe():
            # Kill switch: with `result_view` switched off, a visitor who already has an arm also sees the control
            # display and sends no events until it is switched on again. The stored arm is kept, so their earlier
            # plays still belong to it; plays made while off are untracked (shown_view records what they saw).
            paused, tracked = True, False
        shown = CONTROL_VIEW if (self.mode == "aa" or paused) else arm
        return {"arm": arm, "view": shown, "tracked": tracked, "internal": internal, "rounds": ROUNDS,
                "mode": self.mode, "flag_off": paused}

    def _flag_on_safe(self):
        """_flag_on() for already-assigned visitors: a Flagsmith error keeps their arm instead of changing display."""
        try:
            return self._flag_on()
        except Exception as e:
            self._fail(e)
            return True

    def _played(self, visitor_id):
        with self.lock:
            return [r[0] for r in self.db.execute(
                "select card_id from plays where visitor_id=? and env=? order by round",
                (visitor_id, self.env_name))]

    def _class_order(self, visitor_id, arm):
        """Per-visitor card order. The FIRST card's class is blocked within each arm (visitor k of an arm starts with
        class k mod 4) so the arms cannot differ by chance in how many easy or tricky openers they got. The first
        A/A run without blocking showed a false 'clear harm' from exactly that."""
        with self.lock:
            idx = self.db.execute(
                "select count(*) from visitors where env=? and arm=? and " + V_NOT_INTERNAL + " and rowid <= "
                "(select rowid from visitors where visitor_id=? and env=?)",
                (self.env_name, arm, visitor_id, self.env_name)).fetchone()[0] - 1
        order = CLASSES[:]
        random.Random(visitor_id).shuffle(order)
        first = CLASSES[max(idx, 0) % 4]
        order.remove(first)
        return [first] + order

    def next_round(self, visitor_id):
        """Serve one card, balanced across truth classes. Returns None when the visitor finished all rounds."""
        info = self.assign(visitor_id)
        done = self._played(visitor_id)
        if len(done) >= ROUNDS:
            return None
        # balanced: round number picks the class in a per-visitor shuffled order so each visitor sees all four
        with self.lock:
            pend = self.db.execute("select round, card_id from pending where visitor_id=? and env=?",
                                   (visitor_id, self.env_name)).fetchone()
        if pend and pend[0] == len(done) + 1:
            # one pending card per visitor: asking again (reload, retry, a script) returns the SAME card, never a new draw
            card = next(c for c in self.cards if c["id"] == pend[1])
            out = card_for_view(card, info["view"])
            out.update(round=len(done) + 1, rounds=ROUNDS)
            return out
        order = self._class_order(visitor_id, info["arm"])
        cls = order[len(done) % 4]
        # prefer a card whose title this visitor has not seen yet (only 12 titles exist, repeats read as a bug)
        seen_titles = {c["title"] for c in self.cards if c["id"] in done}
        base = [c for c in self.by_class[cls] if c["id"] not in done] or self.by_class[cls]
        pool = [c for c in base if c["title"] not in seen_titles] or base
        card = self.rng.choice(pool)
        with self.lock:
            self.db.execute("delete from pending where visitor_id=? and env=?", (visitor_id, self.env_name))  # stale only
            self.db.execute("insert into pending values (?,?,?,?,?)",
                            (visitor_id, self.env_name, len(done) + 1, card["id"], time.time()))
            self.db.commit()
        out = card_for_view(card, info["view"])
        out.update(round=len(done) + 1, rounds=ROUNDS)
        return out

    def decide(self, visitor_id, choice, seconds=None):
        """Score the call, store it, send the Flagsmith events. Returns the reveal."""
        if choice not in ("ship", "hold"):
            raise ValueError("choice must be ship or hold")
        info = self.assign(visitor_id)
        with self.lock:
            p = self.db.execute("select round, card_id, served_at from pending where visitor_id=? and env=?",
                                (visitor_id, self.env_name)).fetchone()
        if not p:
            raise LookupError("no card is waiting for a decision")
        rnd, card_id, served_at = p
        card = next(c for c in self.cards if c["id"] == card_id)
        if seconds is None:
            seconds = time.time() - served_at
        seconds = round(max(0.1, min(float(seconds), 300.0)), 2)
        ship = choice == "ship"
        correct = ship == card["ship_correct"]
        shipped_false = ship and not card["ship_correct"]
        with self.lock:
            cur = self.db.execute("insert or ignore into plays values (?,?,?,?,?,?,?,?,?,?,?)",
                                  (visitor_id, self.env_name, rnd, card_id, card["truth"], choice, int(correct),
                                   seconds, info["arm"], info["view"], time.time()))
            self.db.execute("delete from pending where visitor_id=? and env=?", (visitor_id, self.env_name))
            self.db.commit()
            fresh = cur.rowcount == 1
        if fresh and info["tracked"]:
            self._send_events(visitor_id, rnd, correct, shipped_false, seconds)
        return {"correct": correct, "truth": card["truth"], "ship_correct": card["ship_correct"],
                "reveal": card["reveal"], "round": rnd, "rounds": ROUNDS, "finished": rnd >= ROUNDS,
                "seconds": seconds, "correct_so_far": self._correct_so_far(visitor_id)}

    def _correct_so_far(self, visitor_id):
        with self.lock:
            return self.db.execute("select coalesce(sum(correct),0) from plays where visitor_id=? and env=?",
                                   (visitor_id, self.env_name)).fetchone()[0]

    def _send_events(self, visitor_id, rnd, correct, shipped_false, seconds):
        try:
            if rnd == 1 and correct:
                self.sdk.track_event("first_call_correct", identifier=visitor_id)
            if correct:
                self.sdk.track_event("correct_calls", identifier=visitor_id)
            if shipped_false:
                self.sdk.track_event("shipped_false_winner", identifier=visitor_id)
            self.sdk.track_event("seconds_to_decide", identifier=visitor_id, value=seconds)
            self._flush()
            self._ok()
        except Exception as e:
            self._fail(e)

    def stats(self):
        """Local play counts per arm (real = REAL_VISITOR: not internal, exposed to Flagsmith). Honest N for the README."""
        q = lambda sql, args: self.db.execute(sql, args).fetchall()
        with self.lock:
            visitors = q("select arm, count(*) from visitors where env=? and " + V_TRACKED + " group by arm",
                         (self.env_name,))
            plays = q("select arm, count(*), sum(correct) from plays p where env=? and %s group by arm" % REAL_VISITOR,
                      (self.env_name,))
            completed = q("select count(*) from (select visitor_id from plays p where env=? and %s group by visitor_id "
                          "having count(*) >= ?)" % REAL_VISITOR, (self.env_name, ROUNDS))[0][0]
            by_class = q("select arm, truth, count(*), sum(correct), "
                         "sum(case when choice='ship' and truth!='true_winner' then 1 else 0 end) "
                         "from plays p where env=? and %s group by arm, truth" % REAL_VISITOR, (self.env_name,))
        breakdown = {}
        for arm, truth, n, c, sf in by_class:
            breakdown.setdefault(arm, {})[truth] = {"plays": n, "correct": c or 0, "shipped_false": sf or 0}
        return {"by_class": breakdown, "visitors_by_arm": {a: n for a, n in visitors},
                "plays_by_arm": {a: {"plays": n, "correct": c or 0} for a, n, c in plays},
                "visitors_completed_all_rounds": completed}

    def health(self):
        return {"ok": True, "flagsmith": bool(self.sdk) and self.fallback_reason is None,
                "fallback_reason": self.fallback_reason,
                "env": self.env_name, "mode": self.mode, "cards": len(self.cards)}
