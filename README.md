# Would You Ship It?

A small game that shows people A/B test results and asks "ship or hold?".

It runs as a Flagsmith experiment, to find out which way of showing a result leads to fewer wrong "ship" calls.

Built for Toggle Wars: The Flagsmith Experimentation Hackathon, Track 01 (Test Something Real). It is meant for product managers and engineers who act on a "Winning" banner.

<br>

<p align="center">
  <img src="docs/img/results-development.png" alt="results page, Development environment, simulated visitors" width="800">
</p>

<br>

## Quick start

```bash
./start.sh                       # creates .env, starts Flagsmith, creates the experiments, serves the game
.venv/bin/python tools/smoke.py  # optional, second terminal: end-to-end check of Flagsmith itself
# then open http://localhost:8111 (game) and http://localhost:8111/results (results)
```

You need Docker, Python 3.9+ and `curl`.

The app was up in about 45 seconds to 1.5 minutes in our fresh-copy runs (27 to 29 Nov, images already pulled). A reviewer's clean run took longer, so allow a few minutes, plus download time for the first image pull.

More commands are in [Run it](#run-it).

## Status, stated up front

* It runs locally only.
* There are **0 real players**.
* Every stored result comes from **simulated** (scripted) visitors, and is labelled so.
* There is no public repository, hosting or demo video.

So the question the game asks people has **not been answered yet**. What is here is a working, tested pipeline that could answer it.

## Why it matters

Experiment dashboards say "Winning" in one word. Acting on that word is easy. Knowing when to doubt it is harder.

Here is an example from our own simulated A/A run.

All three groups saw exactly the same thing, so nothing could win. Still, on a secondary metric (`seconds_to_decide`) Flagsmith's banner said **"Winning" at 97.4%** chance to win.

Its 95% interval crossed zero. So our reading rule calls it **inconclusive**, and our rollout rule (which decides on the primary metric) would not ship it.

Every arm was already past the 50-identity floor, so here the interval is what flags it.

A one-sided "Winning" turns up in about 5% of no-effect comparisons by chance (finding 3).

The risk is acting on it. In 3,000 simulated no-effect runs, a false "Winning" appeared at some look in **13.2%** of them (finding 1). That used our re-implementation of the documented formula, with a look every 50 visitors per arm.

The game asks whether showing the interval, and the sample floors, stops people shipping that.

## What you will see

Picture a growth product manager (an example persona, not a real user). Their test dashboard has just turned "Winning" for a new signup page. Ship it, or hold?

The game shows you five result cards from simulated A/B tests. For each one you press **Ship** or **Hold**, then see what was really true.

Flagsmith gives each player one of three displays, and the game records whether the player called it right.

The three displays (arms of the flag `result_view`):

* `banner_only` (control): the banner (Winning / Losing / Inconclusive / Collecting data) and the chance to win.
* `with_interval`: the banner, plus the lift and its 95% interval.
* `with_interval_and_floors`: the banner, the interval, the raw counts, and whether the minimum-sample floors are met.

About the floors: Flagsmith's docs say 50 identities per arm, plus 5 conversions per arm for "conversion metrics". We saw the conversion floor only on our `occurrence` metrics.

| Intro | Card, `with_interval` | Card, `with_interval_and_floors` |
| --- | --- | --- |
| ![intro screen](docs/img/intro.png) | ![card with lift and interval](docs/img/card-interval.png) | ![card with counts and floors](docs/img/card-floors.png) |

The 64 cards are **simulated** and bundled with the app (`src/data/cards.json`), from a seeded generator with known ground truth.

There are four kinds: real winners, real losers, A/A noise, and "peeking" cards that look like winners at an early look but are not.

<details>
<summary>Terms used in this README</summary>

<br>

* *A/B test*: two versions shown to different people.
* *A/A test*: both groups see the same thing, so any "winner" is noise.
* *Chance to win*: the dashboard's one-sided probability that the variant beats control.
* *95% interval*: the range the true lift probably lies in.
* *Peeking*: reading results before the planned sample size is reached.

</details>

## How it works

Players use the browser. The server asks Flagsmith which display to show, scores each call, and sends events back to Flagsmith.

```
 browser --> src/server.py --> src/game.py --get_experiment_flag--> Flagsmith (flag result_view)
 (cards)     (stdlib HTTP)     assign arm,   --track_event--------> events -> warehouse -> experiment results
                               score calls                                        |
 /results <-- src/results.py <------ REST: refresh + read results ---------------+
              + our reading rule (interval crossing zero = inconclusive) and our sample-ratio check
 src/rollout.py: decide, and optionally complete the experiment in Flagsmith
```

## How Flagsmith is used

The game has no other source for which display a player sees. Flagsmith decides it.

* **Multivariate flag `result_view`**: control `banner_only`; variations `with_interval`, `with_interval_and_floors`. Code: `src/setup_experiment.py`, `src/game.py`.
* **Experiment flag read, `get_experiment_flag(...)`**: returns the variation and records the **exposure**. Assignment is sticky: a visitor's arm is drawn once and never re-drawn. Code: `src/game.py`.
* **Events, `track_event(...)`**: sends `first_call_correct`, `correct_calls`, `shipped_false_winner` and `seconds_to_decide`, flushed after every decision. Code: `src/game.py`.
* **Environment flags, `get_environment_flags()`**: reads the flag at environment level, so switching it off acts as a kill switch. Code: `src/game.py`.
* **Experiments, metrics and warehouse connection, via REST**: setup creates the organisation, project, Production and Development environments, a warehouse connection per environment, the flag, four metrics and one experiment per environment, then starts them. Code: `src/setup_experiment.py`, `tools/fs.py`.
* **Experiment results and exposures, via REST**: `/results` refreshes (`.../exposures/refresh/`, `.../results/refresh/`) and reads (`.../results/`, `.../exposures/`). The token stays on the server and the 5-minute cooldown is respected. Code: `src/results.py`.
* **Complete experiment, via REST**: `src/rollout.py --apply` completes the experiment with a rollout decision. Code: `src/rollout.py`.

The four metrics live in `src/metrics.py`:

* `first_call_correct`: primary, occurrence, up.
* `shipped_false_winner`: guardrail, occurrence, down.
* `correct_calls`: count, up.
* `seconds_to_decide`: mean, down.

### Behaviour worth knowing

* **Kill switch.** Turning the `result_view` flag off in the environment is picked up within about 5 seconds. New visitors get the control display, untracked. Visitors who already have an arm also see the control display and send no events while it is off. They go back to their arm when it is switched on again.
* **Visitor who arrives while the flag is off.** If they play a card, they stay untracked for good, even after the flag is switched on. Their first call was already made on control, so counting them would mix arms.
* **Pausing or stopping the experiment does not** change what Flagsmith serves (per a 200-identity test we did not re-run), so it does not change the display either.
* **If Flagsmith is unreachable**, the game falls back to the control display with no tracking, and `/api/health` says so. A visitor whose first call failed and who starts playing before it recovers finishes on control, untracked, and is in no result.
* **Production vs Development.** Production is where real players would go (there are none yet). The A/A run and simulations go to Development, so simulated traffic never mixes with real counts.
* **Demo modes.** `?internal=1` (no exposure, no events) and `?preview=banner_only|with_interval|with_interval_and_floors` (shows one display, no exposure, no events) let you demo without polluting counts.

<details>
<summary>How the kill switch was checked</summary>

<br>

New-visitor behaviour was checked live on 28 Nov 2026.

The already-assigned behaviour was added on 29 Nov. It is checked by unit tests in `tests/test_game.py`, and once live on our own Development environment: a visitor on `with_interval` got `banner_only`, untracked, after the flag was switched off, and `with_interval`, tracked, after it was switched back on.

The per-identity evaluation alone keeps returning a variation after the flag is off, so the game reads the environment flag.

</details>

### Rolling out

`python src/rollout.py --env production` prints the decision (dry run). `--apply` completes the experiment in Flagsmith.

* It ships a display only if its interval on the primary metric is clear of zero and the guardrail did not clearly rise. Otherwise it keeps control.
* Our own planned-sample gate comes first (our rule, not Flagsmith's). Below 100 identities per arm the answer is `wait`, and `--apply` refuses.
* If Flagsmith's results cannot be read, the decision is also `wait`.

<details>
<summary>What the rollout gave on our stored runs</summary>

<br>

A dry run against the completed Development A/A experiment stored in `aa_results.json` (arms of 99 / 88 / 113) now says `wait`: the smallest arm is 88, below 100 (changed later on 26 Nov).

Before the gate existed (earlier on 26 Nov) the same data gave "keep control", because every interval crossed zero. `--apply` then completed that Development experiment with `rollout_decision: control`, which is why it is completed.

The `variant` branch ran on the positive-control experiment (finding 4).

</details>

<details>
<summary>Flagsmith specifics from our own tests</summary>

<br>

* Refresh endpoints answer 429 within five minutes.
* `pause` does not stop serving variants (200-identity test, not re-run).
* `srm_p_value` was null in our tests, so we compute our own chi-square.
* Results show "Collecting data" below the floors: 50 identities per arm, and 5 conversions per arm on our occurrence metrics (not checked for count or mean metrics).
* Deviation from the spec: `correct_calls` is a `count` metric. The spec said occurrence, which cannot count rounds.
* The spec said the events API is on port 8000. With the provided compose file it is `http://localhost:8101/api/`.

</details>

## Results so far (all simulated)

Findings 3, 4 and 6 come from runs against self-hosted Flagsmith on this machine. Findings 1 and 5 are offline simulations of the documented formula. Finding 2 is a card from the bundled set.

Nothing here is claimed unless it was run.

The short version:

1. **Peeking inflates decisive calls, mostly "Losing" ones.** This is our re-implementation of the documented formula, not Flagsmith's code.
2. **A "Winning" banner can come with an interval that crosses zero.** Our reading rule: if the 95% interval crosses zero, the result is inconclusive, whatever the banner says.
3. **A/A smoke run: acceptance criterion AC4 is NOT met as written.** The secondary metric showed a false "Winning" twice (97.4% and 96.0%). It holds for the primary metric only.
4. **Positive control:** with a planted effect, the pipeline sees it. This is a plumbing and power check on an assumed behaviour model, **not** evidence about humans.
5. **Banner versus interval on pure noise:** the gap comes from the thresholds we chose, not from one display being better for people.
6. **Real players: none (0).** The comparison between the three displays is *not* evidence of anything yet.

<details>
<summary>Results table: the four runs</summary>

<br>

**Peeking simulation** (`tools/spikes/peek.py`)

* Setup: 3,000 no-effect runs, 10% base rate, up to 2,000 identities per arm, a look every 50 per arm.
* Outcome: decisive at some look in 45.8%; false Winning 13.2%, false Losing 33.2% (0.6% both). At the final look, 10.4% decisive (4.3% Winning, 6.1% Losing).

**A/A smoke run** (`src/data/aa_results.json`)

* Setup: 300 scripted visitors x 5 rounds = 1,500 plays; arm sizes 99 / 88 / 113.
* Outcome: primary metric had no "Winning". Secondary `seconds_to_decide` showed "Winning" twice (97.4%, 96.0%). **AC4 not met.**

**Positive control** (`src/data/poscontrol_results.json`)

* Setup: 1,200 scripted visitors x 5 rounds, planted effect.
* Outcome: `with_interval_and_floors` +15.1% (interval +4.2% to +26.0%), clear. `with_interval` +5.5% (-5.1% to +16.1%), inconclusive.

**A/A Monte Carlo** (`tools/spikes/aa_mc.py`)

* Setup: 3,000 simulated experiments per row, 300 to 1,200 visitors.
* Outcome: banner decisive in about 9 to 10.5% of comparisons; interval excludes zero in about 5%. With the planted effect the interval sees it in 11% (300), 24% (600), 44% (1,200).

</details>

### Each finding, with its caveats

<details>
<summary>1. Peeking inflates decisive calls, mostly "Losing" ones</summary>

<br>

The hazard is two-sided, and most decisive runs contain no "Winning" at all.

Caveats:

* Looks are discrete (every 50 identities per arm). A reader who checks more often would cross the cut-offs more often, so these numbers are a floor for that reader, not a ceiling.
* This is **our re-implementation of the documented formula, not Flagsmith's code**.
* It measures something narrower than an error rate: how often the banner's cut-offs (95% / 5%) are crossed at *some* look when there is no effect. That is what happens to a reader who acts on the first crossing.

Flagsmith's own statistics page (Statistics Glossary, marked Beta, read 28 Nov 2026) describes chance to win as the probability that a variant is better. It calls it safe to check whenever you like, and says peeking does not inflate the error rate the way repeated p-value checks do.

We do not dispute that claim. We do not claim these numbers are a false-positive rate in Flagsmith's sense. A frequentist look schedule is only our yardstick for a reader's behaviour.

Whether early readers of a banner ship wrongly is exactly what the game measures.

</details>

<details>
<summary>2. A "Winning" banner can come with an interval that crosses zero</summary>

<br>

Winning means chance to win above 95% (one-sided), while the 95% interval is two-sided.

Example from the game: chance to win 95.3%, lift +106.7%, interval -18.3% to +231.6%.

Our reading rule (results page and `src/rollout.py`): *if the 95% interval crosses zero the result is inconclusive, whatever the banner says.*

</details>

<details>
<summary>3. A/A smoke run (acceptance criterion AC4)</summary>

<br>

Simulated visitors, Development environment, `src/simulate.py`.

Every arm was shown the same banner, and the scripted visitors behave identically in all arms (assumption: follow the banner 75% of the time, otherwise coin flip). So any "effect" is noise.

* Arm sizes were 99 / 88 / 113 against a planned 34/33/33% (our chi-square p = 0.19, no sample-ratio mismatch).
* On the primary metric `first_call_correct`, no comparison produced a "Winning" banner. The floors arm showed a "Losing" banner at 3.4% chance to win, interval -34% to +1.2%, which crosses zero.
* On `seconds_to_decide` the banner said **Winning twice** (97.4% and 96.0%, intervals just crossing zero).
* Across all 8 A/A comparisons: banner alone = 2 false wins and 1 false loss; the interval rule = 0.

Eight comparisons are far too few to generalise. For scale, a one-sided "Winning" banner appears in about 5% of null comparisons. If the 8 were independent, at least one false Winning would be expected about 1 time in 3.

**AC4 is NOT MET as written.** It asks for no false win above 95% on any tracked metric, and the secondary metric showed 97.4% and 96.0%. It holds for the primary metric only.

An error we found in our own design: the first A/A run (no blocking) produced a "clear harm" on one arm (interval -42% to -9%). That arm had simply been given more tricky opening cards. We fixed it by blocking the first card's class within each arm, and reran on a fresh project.

</details>

<details>
<summary>4. Positive control: can the pipeline see an effect when there is one?</summary>

<br>

Environment "Positive control" (`src/simulate.py --env poscontrol --mode live`).

**We planted** an effect. Visitors follow a "Winning" banner whose interval crosses zero 75% of the time with `banner_only`, 40% with `with_interval`, and 15% with `with_interval_and_floors`.

Beyond the results table:

* `with_interval` is a real planted effect that this N cannot resolve.
* Guardrail `shipped_false_winner` was clearly lower in both arms (-8.3% and -18.6%).
* Count metric `correct_calls` was clearly higher in both: +8.1% (interval +4.2% to +12.0%) and +15.0% (+10.9% to +19.2%).

This is a plumbing and power check on an assumed behaviour model. It is **not** evidence about how humans react.

`src/rollout.py --env poscontrol --apply` then picked `with_interval_and_floors` and completed the experiment in Flagsmith with `rollout_decision: variant` (verified by running).

</details>

<details>
<summary>5. Banner versus interval on pure noise</summary>

<br>

The 9 to 10.5% versus 5% gap comes from the thresholds we chose to compare. The banner uses two one-sided cut-offs at 95% and 5%, about 10% together. The interval is one two-sided 95% test, 5%.

It is a property of those rules, not evidence that one display is better for people.

**So 300 real players is underpowered for anything but a large effect. Expect "inconclusive" and read it that way.**

</details>

<details>
<summary>6. Real players: none (0)</summary>

<br>

The only non-scripted plays are the builder's own test plays on throwaway projects.

The acceptance target was 300 real plays. It is not met. So the comparison between the three displays is *not* evidence of anything yet.

On a fresh stack the Production experiment shows "Collecting data" until each arm has 50 identities (and 5 conversions on our occurrence metrics).

</details>

## What it does not do

We could not fix these in the time left, so we state them here. Please read them before judging.

### Known gaps

* **No real traffic, no finished live experiment.** The Track 01 criteria about real users and a completed live experiment are **not met**.
* **Where the runs happened.** The Production experiment runs with 0 real players. The Development (A/A) and positive-control experiments ran on simulated visitors only. The game's real question, whether a richer display helps *people*, has no human data.
* **It can read as a study, not a product.** The thing you use is a training game. The thing we report on is an experiment about that game. We think both have value, but a judge may see it as meta.
* **A same-track entry asks almost the same question.** [Aafi04/verdict](https://github.com/Aafi04/verdict) also tests whether a different display changes ship decisions, and even uses the same flag name, `result_view`. It was on our watch list from 26 Nov without a description. We read it properly only on 28 Nov and did not copy it. The novelty overlap is real.
* **The method overlaps with [CiteTrace](https://github.com/S-h-u-b-h-1/CiteTrace)** (a Flagsmith experiment on how a display changes human judgement).
* **Our own A/A acceptance criterion AC4 is NOT met as written.** In the A/A run the secondary metric `seconds_to_decide` showed a false "Winning" banner **twice** (97.4% and 96.0%). The primary metric had none. See finding 3.
* **Static content and stored snapshots.** Cards and questions are a fixed bundle. The committed results (`src/data/aa_results.json`, `poscontrol_results.json`) are snapshots from our runs, made with the 26 Nov code, before later fixes to card selection. Re-running the simulator on a fresh stack gives new numbers of the same kind, not the same numbers.
* **Identity is an anonymous browser id** (no accounts). Clearing storage gives a new identity and a new assignment.
* **One known bug, not fixed.** A fast double click on "Next card" can send two requests, so the card that gets scored can differ from the card on screen. Found by reading the code, not reproduced. Fixing it needs a UI rebuild, which we did not risk before submission.
* **Not checked yet.** There is no public repository, so the CI workflow has never run. Our fresh-copy runs on 27 to 29 Nov checked the game over its HTTP API, not in a browser. A full game was last played in a browser on 26 Nov; on 28 Nov the UI was opened in preview mode for the screenshots. Runs were only on macOS with images already pulled.
* **Two toolchains.** Running needs Docker and Python. Node is needed only to rebuild the TypeScript; the compiled JavaScript is committed.

### Limits of the method

* Cards are simulated by us; the ground truth in them is ours.
* The statistics module is our own implementation of what Flagsmith documents. It reproduced one live Flagsmith result exactly, which is not the same as proving it matches in all cases.
* The A/A and positive-control runs use scripted visitors with an assumed behaviour model. They show that the plumbing works and what a banner does on pure noise. They say nothing about how humans react to the three displays.
* Whatever the real N is at submission, an interval that crosses zero is reported as inconclusive.

**Multiple comparisons.** There are four metrics times two comparisons per experiment, and rollout may pick the best of two variations.

* Flagsmith applies no correction to the intervals it displays, and neither do we.
* `src/rollout.py` does apply a Bonferroni-corrected interval when choosing among variations, and refuses to decide below a planned 100 identities per arm.
* Treat a single secondary-metric "Winning" as a lead, not a finding.

**Guardrail near its ceiling.** `shipped_false_winner` is "this player shipped at least one false winner in five cards". In our own data 77% to 97% of players did (A/A: 94% / 97% / 93%; positive control: 94% / 87% / 77%).

* With a rate that close to 1, an interval for an *increase* has almost no room. The rollout's "guardrail clearly rose" check can hardly fire, and `rollout.py` prints a note when this happens.
* Treat the guardrail as descriptive.
* We kept the metric because changing it now would invalidate the stored runs.

**Identity and opt-out.**

* Clearing storage or switching browser gives a new identity (a new assignment and exposure), so one person can appear twice.
* Opting out of tracking exists only through the separate `?internal=1` / `?preview=` modes. Their ids are `pv-` prefixed and never mixed with real ids. The server ignores client-sent decision times.
* Anyone can pick a `pv-` id and so be untracked (there are no accounts). On a public server set `WYSI_ALLOW_INTERNAL=0` to switch these modes off.
* The server listens on 127.0.0.1 by default (`HOST=0.0.0.0` to open it; the Docker image does). The compose file publishes Flagsmith on 127.0.0.1 only.

## Closest entries, and how we differ

Checked against their public READMEs on 28 Nov 2026. We did not run their code.

**[Aafi04/verdict](https://github.com/Aafi04/verdict)** is a "Ship or Hold?" quiz.

* One arm sees the usual dashboard, the other its own decision memo (two arms).
* It also has a CLI gatekeeper with typed approval, an audit log, rollback, screenshots and a live hosted quiz with real traffic.
* **What it does better:** write-gating with typed approval and rollback, an audit trail, polished visuals, and real traffic on a hosted instance. We have none of these.
* **What we do differently**, in three points:
  1. A ladder of three displays (banner, plus interval, plus counts and floors) over 64 cards in four ground-truth classes. Every call is scored right or wrong, so the result can say *which part* of a display helps.
  2. An A/A run (no false Winning on the primary metric; AC4 still not met, see finding 3) and a planted-effect positive control, with power numbers.
  3. A rollout rule with a planned-sample gate and a multiplicity correction, as working code.
* Their README mixes simulated and real exposures and says so. Ours keeps them in separate environments.

**[CiteTrace](https://github.com/S-h-u-b-h-1/CiteTrace)** tests a UI change for a citation-verification task. We test the *experiment readout itself*, on cards with known truth.

## Run it

You need Docker, Python 3.9+ and `curl`. Node 18+ is needed only to rebuild the TypeScript.

Tested with the Flagsmith image `docker.flagsmith.com/flagsmith/flagsmith` at version **2.295.2**, and the `flagsmith` Python SDK 5.5.0. The compose file pins that image tag. Secrets come from `.env`, which `start.sh` creates with random values.

`./start.sh` is the only command you need. It runs `docker compose up -d` for you when Flagsmith is not up.

Running `docker compose up -d` first on a clean copy fails on purpose, with "run ./start.sh or copy .env.example to .env". The secrets live in `.env`.

If port 8101 or 8111 is busy:

```bash
FS_PORT=8201 PORT=8211 ./start.sh   # use FS_PORT=8201 docker compose ... for any later compose command
```

Other commands:

```bash
WYSI_ENV=development ./start.sh                         # Development environment (testing)
WYSI_MODE=aa WYSI_ENV=development ./start.sh            # A/A mode: everyone sees banner_only
.venv/bin/python src/simulate.py --visitors 300 --mode aa --fresh   # A/A, scripted visitors, Development only
.venv/bin/python src/setup_experiment.py --add-poscontrol            # extra environment for the planted-effect run
.venv/bin/python src/simulate.py --env poscontrol --mode live --visitors 1200 --fresh
.venv/bin/python src/setup_experiment.py --force        # brand new Flagsmith project
npm install && npm run build                            # rebuild TypeScript -> src/web/*.js
```

`tools/smoke.py` creates its **own** throwaway user and a separate `smoke-xxxxxx` project in your local Flagsmith. It sends 300 scripted exposures to it and keeps its login in `.state.smoke.json`. It does not read or change the game's `.state.json` or its experiments.

To stop: `docker compose down` (keeps the data). `docker compose down -v` also deletes the volumes, that is, all experiment data.

To point the project at another Flagsmith (`FLAGSMITH_URL`), see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

**Secrets and privacy.**

* The local Flagsmith admin credentials the setup script creates live only in `.state.json` (git-ignored).
* Nothing personal is collected from players: an anonymous random id stored in the browser, the choice and the time taken.
* The server keeps plays in a local SQLite file, `src/data/plays.db` (git- and docker-ignored), holding only those anonymous ids, choices and times.

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q tests
```

As of 29 Nov 2026: **33 passed, 4 skipped** without Flagsmith. That is after three small bug fixes with three new unit tests. The 4 live tests in `tests/test_integration.py` skip when no Flagsmith answers.

With Flagsmith running, the last full run was before those fixes: **34 passed, 0 skipped**. It ran both on a Flagsmith shared by our team (our own organisation in it) and on our own `docker compose` from a fresh copy.

Set `WYSI_IT_EXPOSE=0` if you do not want the one live test to add an exposure to your Development experiment.

## Project layout

<details>
<summary>Show the file layout</summary>

<br>

```
src/stats.py            our re-implementation of the documented stats (matches Flagsmith's live payload to 1e-8, see tests)
src/generate_cards.py   seeded generator for the 64 simulated cards -> src/data/cards.json
src/setup_experiment.py creates the whole Flagsmith side
src/game.py             assignment through Flagsmith, scoring, events (shared by server and simulator)
src/server.py           stdlib HTTP server on 8111
src/metrics.py          one table of metrics: event name, aggregation, direction
src/results.py          reads Flagsmith results, SRM check, honest reading
src/rollout.py          decide and (optionally) complete the experiment
src/simulate.py         scripted visitors for the A/A smoke run
src/web/                index.html, results.html, style.css, ts/*.ts -> *.js
tools/fs.py, smoke.py   provided Flagsmith REST helper and smoke check
tools/spikes/           offline simulations: peek.py (peeking), aa_mc.py (A/A rates and power)
docs/img/               screenshots used in this README
tests/                  pytest (test_integration.py needs a running Flagsmith and skips otherwise)
```

</details>

## License

MIT, see [LICENSE](LICENSE).

## About this git history

This history was reconstructed after the work was finished, from the project's own work log. Commit dates follow that log (IST, +0530). The file contents in every commit are the final versions, not what the files looked like on that day, so an early commit may contain code that only reached this form later.
