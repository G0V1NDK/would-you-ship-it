# Would You Ship It?

**Track 01: Test Something Real** · Toggle Wars: The Flagsmith Experimentation Hackathon

**Status:** runs locally only. **0 real players.** Every stored result comes from **simulated** (scripted) visitors and is labelled so. No public repository, hosting or demo video. The question the game asks people has therefore **not been answered yet**; what is shown here is a working, tested pipeline that could answer it.

**The problem in one example (simulated visitors):** in our A/A run all three groups saw exactly the same thing, so nothing could really win. On a secondary metric (`seconds_to_decide`) Flagsmith's banner still said **"Winning" at 97.4%** chance to win. Its 95% interval crossed zero, so our reading rule calls it **inconclusive**, and our rollout rule (which decides on the primary metric) would not ship it. Here the interval is what flags it: every arm was already past the 50-identity floor. A one-sided "Winning" turns up in about 5% of no-effect comparisons by chance (finding 3); the risk is acting on it. In 3,000 simulated no-effect runs (our re-implementation of the documented formula, a look every 50 visitors per arm), a false "Winning" appeared at some look in **13.2%** of them ("peeking", finding 1). The game asks whether showing the interval, and the sample floors, stops people shipping that.

**How this differs from [Verdict](https://github.com/Aafi04/verdict), the closest entry:** Verdict compares its dashboard with its own decision memo (two arms) and has a hosted quiz with real traffic; we have none. We test a three-step ladder of one readout (banner, + interval, + counts and floors) on cards with known truth, so every call is scored right or wrong, with 3,000 simulated no-effect runs and a planted-effect positive control (floors arm +15.1%, interval +4.2% to +26.0%; interval arm inconclusive). Details under "Closest entries".

## The game in 30 seconds

Think of a growth product manager (an example persona, not a real user) whose test dashboard has just turned "Winning" for a new signup page. Ship it, or hold? Banners like that are easy to over-trust.

The game shows you five result cards from simulated A/B tests. For each one you press **Ship** or **Hold**, then see what was really true. Some are "peeking" cards: Winning at an early look, usually with an interval crossing zero, and no real effect behind it.

Behind the game runs a **Flagsmith experiment**. Flagsmith gives each player one of three ways of showing the result, and the game records whether the player called it right. The aim: find out which display leads to fewer wrong "ship" calls.

| Arm (flag `result_view`) | What the player sees on each card |
| --- | --- |
| `banner_only` (control) | the banner (Winning / Losing / Inconclusive / Collecting data) and chance to win |
| `with_interval` | the banner, plus the lift and its 95% interval |
| `with_interval_and_floors` | the banner, the interval, the raw counts, and whether Flagsmith's minimum-sample floors are met (Flagsmith's docs: 50 identities per arm, plus 5 conversions per arm for "conversion metrics"; we saw the conversion floor only on our `occurrence` metrics) |

| Intro | Card, `with_interval` | Card, `with_interval_and_floors` |
| --- | --- | --- |
| ![intro screen](docs/img/intro.png) | ![card with lift and interval](docs/img/card-interval.png) | ![card with counts and floors](docs/img/card-floors.png) |

Results page (Development environment, labelled as simulated visitors): ![results page](docs/img/results-development.png)

The 64 cards are **simulated** and bundled with the app (`src/data/cards.json`, from a seeded generator with known ground truth). There are four kinds: real winners, real losers, A/A noise, and "peeking" cards that look like winners at an early look but are not.

Terms used below. *A/B test*: two versions shown to different people. *A/A test*: both groups see the same thing, so any "winner" is noise. *Chance to win*: the dashboard's one-sided probability that the variant beats control. *95% interval*: the range the true lift probably lies in. *Peeking*: reading results before the planned sample size is reached.

## Known gaps (please read before judging)

These were raised in review. We could not fix them in the time left, so we state them here.

* **No real traffic, no finished live experiment.** The Track 01 criteria about real users and a completed live experiment are **not met**. The Production experiment runs with 0 real players. The Development (A/A) and positive-control experiments ran on simulated visitors only. The game's real question, whether a richer display helps *people*, has no human data.
* **It can read as a study, not a product.** The thing you use is a training game. The thing we report on is an experiment about that game. We think both have value, but a judge may see it as meta.
* **A same-track entry asks almost the same question.** [Aafi04/verdict](https://github.com/Aafi04/verdict) also tests whether a different display changes ship decisions, and even uses the same flag name, `result_view`. It was on our watch list from 26 Nov without a description; we read it properly only on 28 Nov and did not copy it. The differences are listed under "Closest entries" below. The novelty overlap is real.
* **The method overlaps with [CiteTrace](https://github.com/S-h-u-b-h-1/CiteTrace)** (a Flagsmith experiment on how a display changes human judgement).
* **Our own A/A acceptance criterion AC4 is NOT met as written.** In the A/A run the secondary metric `seconds_to_decide` showed a false "Winning" banner **twice** (97.4% and 96.0%). The primary metric had none. See finding 3.
* **Static content and stored snapshots.** Cards and questions are a fixed bundle. The committed results (`src/data/aa_results.json`, `poscontrol_results.json`) are snapshots from our runs. They were made with the 26 Nov code, before later fixes to card selection. Re-running the simulator on a fresh stack gives new numbers of the same kind, not the same numbers.
* **Identity is an anonymous browser id** (no accounts). Clearing storage gives a new identity and a new assignment.
* **One known bug, not fixed.** A fast double click on "Next card" can send two requests, so the card that gets scored can differ from the card on screen. Found by reading the code, not reproduced; fixing it needs a UI rebuild, which we did not risk before the freeze.
* **Not checked yet.** No public repository, so the CI workflow has never run. Our 27 to 29 Nov standalone runs checked the game over its HTTP API, not in a browser (a full game was last played in a browser on 26 Nov; on 28 Nov the UI was opened in preview mode for the screenshots), and only on macOS with images already pulled.
* **Two toolchains.** Running needs Docker and Python. Node is needed only to rebuild the TypeScript; the compiled JavaScript is committed.

## Closest entries, and how we differ

Checked against their public READMEs on 28 Nov 2026. We did not run their code.

* **[Aafi04/verdict](https://github.com/Aafi04/verdict)**: a "Ship or Hold?" quiz. One arm sees the usual dashboard, the other its own decision memo. It also has a CLI gatekeeper with typed approval, an audit log, rollback, screenshots and a live hosted quiz. **What it does better:** write-gating with typed approval and rollback, an audit trail, polished visuals, and real traffic on a hosted instance. **What we do differently:** (1) a ladder of three displays (banner, plus interval, plus counts and floors) over 64 cards in four ground-truth classes, so the result can say *which part* of a display helps; (2) an A/A run (no false Winning on the primary metric; AC4 still not met, see finding 3) and a planted-effect positive control, with power numbers; (3) a rollout rule with a planned-sample gate and a multiplicity correction, as working code. Their README mixes simulated and real exposures and says so; ours keeps them in separate environments.
* **[CiteTrace](https://github.com/S-h-u-b-h-1/CiteTrace)** tests a UI change for a citation-verification task. We test the *experiment readout itself*, on cards with known truth, so each call can be scored right or wrong.


## What we found, and what we did not

Findings 3, 4 and 6 come from runs against self-hosted Flagsmith on this machine (see versions). Findings 1 and 5 are offline simulations of the documented formula, and finding 2 is a card from the bundled set. Nothing here is claimed unless it was run.

1. **Peeking inflates decisive calls, mostly "Losing" ones.** Our simulation of the documented formula (3,000 A/A runs, 10% base rate, up to 2,000 identities per arm, a look every 50 per arm; `tools/spikes/peek.py`): the dashboard said something decisive at **some** look in **45.8%** of runs with no real effect. A false *Winning* appeared at some look in 13.2% and a false *Losing* in 33.2% (0.6% saw both). At the final look only 10.4% were decisive (4.3% Winning, 6.1% Losing). So the hazard is two-sided and most decisive runs contain no "Winning" at all. Three caveats. (0) Looks are discrete (every 50 identities per arm); a reader who checks more often would cross the cut-offs more often, so these numbers are a floor for that reader, not a ceiling. (a) This is **our re-implementation of the documented formula, not Flagsmith's code**. (b) It measures something narrower than an error rate: how often the banner's cut-offs (95% / 5%) are crossed at *some* look when there is no effect, i.e. what happens to a reader who acts on the first crossing. Flagsmith's own statistics page (Statistics Glossary, marked Beta, read 28 Nov 2026) describes chance to win as the probability that a variant is better, calls it safe to check whenever you like, and says peeking does not inflate the error rate the way repeated p-value checks do. We do not dispute that claim and do not claim the numbers above are a false-positive rate in Flagsmith's sense; a frequentist look schedule is only our yardstick for a reader's behaviour. Whether early readers of a banner ship wrongly is exactly what the game measures.
2. **A "Winning" banner can come with an interval that crosses zero.** Winning means chance to win above 95% (one-sided), while the 95% interval is two-sided. Example from the game: chance to win 95.3%, lift +106.7%, interval -18.3% to +231.6%. Our reading rule (results page and `src/rollout.py`): *if the 95% interval crosses zero the result is inconclusive, whatever the banner says.*
3. **A/A smoke run (AC4), simulated visitors, Development environment, `src/simulate.py`:** 300 scripted visitors x 5 rounds = 1,500 plays; every arm was shown the same banner and the scripted visitors behave identically in all arms (assumption: follow the banner 75% of the time, otherwise coin flip), so any "effect" is noise. Result (`src/data/aa_results.json`): arm sizes 99 / 88 / 113 against a planned 34/33/33% (our chi-square p = 0.19, no sample-ratio mismatch). On the primary metric `first_call_correct` no comparison produced a "Winning" banner (the floors arm showed a "Losing" banner at 3.4% chance to win, interval -34% to +1.2%, which crosses zero). On the secondary metric `seconds_to_decide` Flagsmith's banner said **Winning twice** (97.4% and 96.0% chance to win, intervals just crossing zero). Across all 8 A/A comparisons: banner alone = 2 false wins and 1 false loss; the interval rule = 0. (8 comparisons is far too few to generalise; see finding 5 for rates. For scale: a one-sided "Winning" banner appears in about 5% of null comparisons, so if the 8 were independent, at least one false Winning would be expected about 1 time in 3.) **AC4 is NOT MET as written**: the spec asks for no false win above 95% on any tracked metric, and the secondary metric `seconds_to_decide` showed 97.4% and 96.0%. It holds for the primary metric only.
   * **An error we found in our own design on the way:** the first A/A run (no blocking) produced a "clear harm" on one arm (interval -42% to -9%) purely because that arm happened to get more tricky opening cards. We fixed it by blocking the first card's class within each arm and reran on a fresh project.
4. **Positive control (can the pipeline see an effect when there is one?)** Environment "Positive control", 1,200 simulated visitors x 5 rounds (`src/simulate.py --env poscontrol --mode live`). Here **we planted** an effect: visitors follow a "Winning" banner whose interval crosses zero 75% of the time with `banner_only`, 40% with `with_interval`, 15% with `with_interval_and_floors`. Flagsmith's results (`src/data/poscontrol_results.json`): `first_call_correct` with_interval_and_floors **+15.1%, interval +4.2% to +26.0%, clear**; with_interval **+5.5%, interval -5.1% to +16.1%, inconclusive** (a real planted effect that this N cannot resolve); guardrail `shipped_false_winner` clearly lower in both arms (-8.3% and -18.6%); count metric `correct_calls` clearly higher in both (+8.1%, interval +4.2% to +12.0%, and +15.0%, +10.9% to +19.2%). This is a plumbing and power check on an assumed behaviour model. It is **not** evidence about how humans react.
   * `src/rollout.py --env poscontrol --apply` then picked `with_interval_and_floors` and completed the experiment in Flagsmith with `rollout_decision: variant`, `rollout_variant` = that option (verified by running).
5. **How many A/A "decisive" calls to expect, and how much power 300 players give (offline Monte Carlo, `tools/spikes/aa_mc.py`, 3,000 simulated experiments per row, assumption-based visitors).** With no effect and 300 to 1,200 visitors, the banner is decisive (Winning or Losing) in about **9 to 10.5%** of comparisons, while the 95% interval excludes zero in about **5%**. **This difference comes from the thresholds we chose to compare** (banner: two one-sided cut-offs at 95% and 5%, about 10% together; interval: one two-sided 95% test, 5%). It is a property of those rules, not evidence that one display is better for people. With the planted effect, the interval sees it in 11% (300 visitors), 24% (600) and 44% (1,200) of comparisons. **So 300 real players is underpowered for anything but a large effect; expect "inconclusive" and read it that way.**
6. **Real players: none (0).** The only non-scripted plays are the builder's own test plays on throwaway projects. The acceptance target was 300 real plays; it is not met. So the comparison between the three displays is *not* evidence of anything yet. On a fresh stack the Production experiment shows "Collecting data" until each arm has 50 identities (and 5 conversions on our occurrence metrics).

Flagsmith specifics (from our own tests against Flagsmith): refresh endpoints answer 429 within five minutes; `pause` does not stop serving variants (from a 200-identity test we did not re-run); `srm_p_value` was null in our tests so we compute our own chi-square; results show "Collecting data" below the floors (50 identities per arm; 5 conversions per arm on our occurrence metrics, not checked for count or mean metrics).

Deviation from the spec: `correct_calls` is a `count` metric (spec said occurrence, which cannot count rounds). Spec said the events API is on port 8000; with the provided compose file it is `http://localhost:8101/api/`.

## How we use Flagsmith

Flagsmith is the core of the project, not a decoration.

* **The flag decides what the player sees.** `result_view` is a multivariate flag (control value `banner_only`, variations `with_interval`, `with_interval_and_floors`). The server asks Flagsmith with `get_experiment_flag(...)`, which also records the **exposure**. The game has no other source for the display. Assignment is sticky: a visitor's arm is drawn once and never re-drawn. **Turning the `result_view` flag off in the environment is a kill switch** (picked up within about 5 seconds): new visitors get the control display, untracked; visitors who already have an arm also see the control display and send no events while it is off, and go back to their arm when it is switched on again. (New-visitor behaviour checked live on 28 Nov 2026; the already-assigned behaviour was added on 29 Nov and checked by unit tests in `tests/test_game.py` and once live on our own Development environment: a visitor on `with_interval` got `banner_only`, untracked, after the flag was switched off, and `with_interval`, tracked, after it was switched back on. The per-identity evaluation alone keeps returning a variation after the flag is off, so the game reads the environment flag.) A visitor who first arrives while the flag is off and plays a card stays untracked for good, even after it is switched on: their first call was already made on control, so counting them would mix arms. **Pausing or stopping the experiment does not** change what Flagsmith serves (per a 200-identity test we did not re-run), so it does not change the display either. If Flagsmith is unreachable the game falls back to the control display with no tracking and `/api/health` says so; a visitor whose first call failed and who starts playing before it recovers finishes on control, untracked, and is in no result.
* **Experiments, metrics, events.** `src/setup_experiment.py` creates the organisation, project, a Production and a Development environment, the warehouse connection, the flag, four metrics and one experiment per environment, then starts them:
  * `first_call_correct` (primary, occurrence, up): the player got the first card right.
  * `shipped_false_winner` (guardrail, occurrence, down): the player shipped something that should not ship.
  * `correct_calls` (count, up) and `seconds_to_decide` (mean, down).
  * Events are sent with `track_event(...)` and flushed after every decision.
* **Results come from Flagsmith.** `/results` reads the experiment results through the REST API (token stays on the server, 5-minute cooldown respected) and adds our honest reading from the interval, plus our own sample-ratio check.
* **Production vs Development.** Production is where real players would go (there are none yet). The A/A run and simulations go to Development, so simulated traffic never mixes with real counts. `?internal=1` (no exposure, no events) and `?preview=banner_only|with_interval|with_interval_and_floors` (shows one display, no exposure, no events) let you demo without polluting counts.
* **Rolling out.** `python src/rollout.py --env production` prints the decision (dry run); `--apply` completes the experiment in Flagsmith. It ships a display only if its interval on the primary metric is clear of zero and the guardrail did not clearly rise; otherwise it keeps control. Our own planned-sample gate comes first (it is our rule, not Flagsmith's): below 100 identities per arm the answer is `wait` and `--apply` refuses. Verified by a dry run against the already-completed Development A/A experiment that `aa_results.json` stores (arms of 99 / 88 / 113): the gate says `wait` (smallest arm 88 < 100, later on 26 Nov); before the gate existed (earlier on 26 Nov) the same data gave "keep control" (every interval crossed zero) and `--apply` completed that Development experiment with `rollout_decision: control`, which is why that Development experiment is completed. The `variant` branch ran on the positive-control experiment (1,200 visitors, see finding 4). If Flagsmith's results cannot be read the decision is also `wait`.

## Start in five minutes (clean machine)

Requirements: Docker, Python 3.9+, `curl`. Node 18+ only if you want to rebuild the TypeScript (the compiled JavaScript is committed). Timing: in our own fresh-copy runs (27 to 29 Nov, images already pulled) `./start.sh` reached a running app in about 45 seconds to 1.5 minutes (29 Nov standalone run: Flagsmith healthy 35 s after start, app 10 s later). A reviewer's clean run took longer, so allow a few minutes; the first pull of the images adds download time on top.

```bash
./start.sh                                  # creates .env with random secrets, starts Flagsmith (docker compose up -d), creates the experiments, serves http://localhost:8111
.venv/bin/python tools/smoke.py             # optional, second terminal: end-to-end check of Flagsmith itself
```

`./start.sh` is the only command you need; it runs `docker compose up -d` for you when Flagsmith is not up. (Running `docker compose up -d` first on a clean copy fails on purpose with "run ./start.sh or copy .env.example to .env", because the secrets live in `.env`.) If port 8101 or 8111 is busy: `FS_PORT=8201 PORT=8211 ./start.sh` (and `FS_PORT=8201 docker compose ...` for any later compose command).

Open http://localhost:8111 to play and http://localhost:8111/results for the live results. Tested with the Flagsmith image `docker.flagsmith.com/flagsmith/flagsmith` at version **2.295.2** (the compose file pins that tag directly; secrets come from `.env`, which `start.sh` creates with random values) and `flagsmith` Python SDK 5.5.0.

`tools/smoke.py` creates its **own** throwaway user and a separate `smoke-xxxxxx` project in your local Flagsmith, sends 300 scripted exposures to it, and keeps its login in `.state.smoke.json`. It does not read or change the game's `.state.json` or its experiments.

Stop: `docker compose down` (keeps the data). `docker compose down -v` also deletes the volumes, i.e. all experiment data. Pointing the project at another Flagsmith (`FLAGSMITH_URL`), as we did during development, is described in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

Other commands:

```bash
WYSI_ENV=development ./start.sh                         # Development environment (testing)
WYSI_MODE=aa WYSI_ENV=development ./start.sh            # A/A mode: everyone sees banner_only
.venv/bin/python src/simulate.py --visitors 300 --mode aa --fresh   # A/A, scripted visitors, Development only
.venv/bin/python src/setup_experiment.py --add-poscontrol            # extra environment for the planted-effect run
.venv/bin/python src/simulate.py --env poscontrol --mode live --visitors 1200 --fresh
.venv/bin/python src/setup_experiment.py --force        # brand new Flagsmith project
npm install && npm run build                            # rebuild TypeScript -> src/web/*.js
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q tests   # tests
```

Tests, 29 Nov 2026: **33 passed, 4 skipped** without Flagsmith (latest run, after three small bug fixes with three new unit tests; the 4 live tests in `tests/test_integration.py` skip when no Flagsmith answers). With Flagsmith running, the last full run was before those fixes: **34 passed, 0 skipped**, both on a Flagsmith shared by our team (our own organisation in it) and in standalone runs on our own `docker compose` from a fresh copy. Set `WYSI_IT_EXPOSE=0` if you do not want the one live test to add an exposure to your Development experiment.

Secrets: the local Flagsmith admin credentials the setup script creates live only in `.state.json` (git-ignored). Nothing personal is collected from players: an anonymous random id stored in the browser, the choice and the time taken. The server keeps plays in a local SQLite file, `src/data/plays.db` (git- and docker-ignored), holding only those anonymous ids, choices and times.

## Layout

```
src/stats.py            our re-implementation of the documented stats (matches Flagsmith's live payload to 1e-8, see tests)
src/generate_cards.py   seeded generator for the 64 simulated cards -> src/data/cards.json
src/setup_experiment.py creates the whole Flagsmith side
src/game.py             assignment through Flagsmith, scoring, events (shared by server and simulator)
src/server.py           stdlib HTTP server on 8111
src/metrics.py          one table of metrics: event name, aggregation, direction (used by setup, results, rollout)
src/results.py          reads Flagsmith results, SRM check, honest reading
src/rollout.py          decide and (optionally) complete the experiment
src/simulate.py         scripted visitors for the A/A smoke run
src/web/                index.html, results.html, style.css, ts/*.ts -> *.js
tools/fs.py, smoke.py   provided Flagsmith REST helper and smoke check (smoke uses its own project and state file)
tools/spikes/           offline simulations: peek.py (peeking), aa_mc.py (A/A rates and power)
docs/img/               screenshots used in this README
tests/                  pytest (unit tests; test_integration.py needs a running Flagsmith and skips otherwise)
```

## Limits (please read)

* Cards are simulated by us; the ground truth in them is ours.
* The statistics module is our own implementation of what Flagsmith documents. It reproduced one live Flagsmith result exactly, which is not the same as proving it matches in all cases.
* The A/A and positive-control runs use scripted visitors with an assumed behaviour model. It shows that the plumbing works and what a banner does on pure noise; it says nothing about how humans react to the three displays.
* Whatever the real N is at submission, an interval that crosses zero is reported as inconclusive.
* **Multiple comparisons:** four metrics times two comparisons per experiment, and rollout may pick the best of two variations. Flagsmith applies no correction to the intervals it displays and neither do we. `src/rollout.py` does apply a Bonferroni-corrected interval when choosing among variations and refuses to decide below a planned 100 identities per arm. Treat a single secondary-metric "Winning" as a lead, not a finding.
* **Guardrail near its ceiling:** `shipped_false_winner` is "this player shipped at least one false winner in five cards", and in our own data 77% to 97% of players did (A/A: 94% / 97% / 93%; positive control: 94% / 87% / 77%). With a rate that close to 1 an interval for an *increase* has almost no room, so the rollout's "guardrail clearly rose" check can hardly fire; `rollout.py` prints a note when this happens. Treat the guardrail as descriptive. We kept the metric because changing it now would invalidate the stored runs.
* **Identity and opt-out:** identity is an anonymous browser id. Clearing storage or switching browser gives a new identity (a new assignment and exposure), so one person can appear twice. Opting out of tracking exists only through the separate `?internal=1` / `?preview=` modes, whose ids are `pv-` prefixed and never mixed with real ids; the server ignores client-sent decision times. Anyone can pick a `pv-` id and so be untracked (there are no accounts); on a public server set `WYSI_ALLOW_INTERNAL=0` to switch these modes off. The server listens on 127.0.0.1 by default (`HOST=0.0.0.0` to open it; the Docker image does), and the compose file publishes Flagsmith on 127.0.0.1 only.

License: MIT.

## About this git history

This history was reconstructed after the work was finished, from the project's own work log. Commit dates follow that log (IST, +0530). The file contents in every commit are the final versions, not what the files looked like on that day, so an early commit may contain code that only reached this form later.
