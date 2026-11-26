// Would You Ship It? front end. The server decides the display (Flagsmith flag); this file only renders it.

interface Card {
  card_id: string; title: string; metric: string; banner: string; verdict: string;
  chance_to_win: number | null; view: string; round: number; rounds: number;
  lift?: number | null; ci_low?: number | null; ci_high?: number | null;
  n_control?: number; n_treatment?: number; conv_control?: number; conv_treatment?: number;
  floors_ok?: boolean; min_identities?: number; min_conversions?: number;
}
interface Reveal { correct_so_far: number; correct: boolean; truth: string; ship_correct: boolean; reveal: string; round: number; rounds: number; finished: boolean }
interface Assign { arm: string; view: string; tracked: boolean; internal: boolean; rounds: number; mode: string }

const $ = (id: string) => document.getElementById(id) as HTMLElement;
const params = new URLSearchParams(location.search);
const internal = params.get("internal") === "1";
const preview = params.get("preview");

function visitorId(): string {
  let id = "";
  try { id = localStorage.getItem("wysi_vid") || ""; } catch { /* storage blocked */ }
  if (!/^[A-Za-z0-9_-]{8,64}$/.test(id)) {
    const b = new Uint8Array(16); crypto.getRandomValues(b);
    id = "v" + Array.from(b, x => x.toString(16).padStart(2, "0")).join("");
    try { localStorage.setItem("wysi_vid", id); } catch { /* keep in memory */ }
  }
  return id;
}
// preview/internal plays use their own id (pv-...) so a real visitor id is never marked internal
const VID = (internal || preview ? "pv-" : "") + visitorId();

async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j as T;
}

const pct = (x: number | null | undefined, signed = false) =>
  x == null ? "n/a" : (signed && x > 0 ? "+" : "") + x.toFixed(1) + "%";

function esc(s: string): string {
  return s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" } as Record<string, string>)[c]);
}

function renderCard(c: Card): void {
  let rows = `<dt>Chance to win</dt><dd>${pct(c.chance_to_win)}</dd>`;
  if (c.view !== "banner_only") {
    rows += `<dt>Lift</dt><dd>${pct(c.lift, true)}</dd>`;
    rows += `<dt>95% interval</dt><dd>${pct(c.ci_low, true)} to ${pct(c.ci_high, true)}</dd>`;
  }
  if (c.view === "with_interval_and_floors") {
    rows += `<dt>Control</dt><dd>${c.conv_control} of ${c.n_control} converted</dd>`;
    rows += `<dt>Treatment</dt><dd>${c.conv_treatment} of ${c.n_treatment} converted</dd>`;
    rows += `<dt>Floors</dt><dd>${c.floors_ok ? "met" : "NOT met"} (need ${c.min_identities} identities and ${c.min_conversions} conversions per arm)</dd>`;
  }
  $("card").innerHTML =
    `<h2>${esc(c.title)}</h2><p class="metric">Metric: ${esc(c.metric)}</p>` +
    `<span class="banner ${esc(c.verdict)}">${esc(c.banner)}</span><dl class="rows">${rows}</dl>`;
  $("progress").textContent = `Card ${c.round} of ${c.rounds}`;
}

let correctCount = 0;
let rounds = 5;
const history: { title: string; banner: string; choice: string; correct: boolean; truth: string }[] = [];
let current: Card | null = null;
let isInternal = false;
let isTracked = true;

async function loadRound(): Promise<void> {
  $("reveal").hidden = true; $("next").hidden = true;
  const r = await api<{ done: boolean; card: Card | null }>(`/api/round?visitor_id=${VID}`);
  if (r.done || !r.card) return finish();
  rounds = r.card.rounds;
  current = r.card;
  renderCard(r.card);
  ($("ship") as HTMLButtonElement).disabled = false; ($("hold") as HTMLButtonElement).disabled = false;
  $("actions").hidden = false;
}

async function decide(choice: "ship" | "hold"): Promise<void> {
  ($("ship") as HTMLButtonElement).disabled = true; ($("hold") as HTMLButtonElement).disabled = true;
  const r = await api<Reveal>("/api/decide", { visitor_id: VID, choice });
  correctCount = r.correct_so_far;
  if (current) history.push({ title: current.title, banner: current.banner, choice, correct: r.correct, truth: r.truth });
  const el = $("reveal");
  el.className = "reveal " + (r.correct ? "ok" : "bad");
  el.innerHTML = `<b class="${r.correct ? "ok" : "bad"}">${r.correct ? "Good call." : "Wrong call."}</b> ` +
    `${r.ship_correct ? "This change should have shipped." : "This change should have been held."} ${esc(r.reveal)}`;
  el.hidden = false;
  $("actions").hidden = true;
  const next = $("next"); next.hidden = false;
  next.textContent = r.finished ? "See your score" : "Next card";
}

function finish(): void {
  $("game").hidden = true; $("end").hidden = false;
  $("score").textContent = `You got ${correctCount} of ${rounds} right.`;
  const names: Record<string, string> = { true_winner: "real winner", true_loser: "real loser", aa_null: "no real difference", peeking_null: "early look fooled the banner" };
  $("endtext").innerHTML = (isInternal
    ? "Preview mode: nothing was recorded."
    : isTracked ? "Thanks. Your calls are now part of a live experiment on how results should be shown."
                : "Thanks for playing. This run was not recorded, so it is not part of the experiment.") +
    (history.length ? "<table><tr><th>Card</th><th>Banner</th><th>You</th><th>Truth</th></tr>" +
      history.map(h => `<tr><td>${esc(h.title)}</td><td>${esc(h.banner)}</td><td>${h.choice} ${h.correct ? "✓" : "✗"}</td><td>${esc(names[h.truth] || h.truth)}</td></tr>`).join("") + "</table>" : "");
  const share = $("share") as HTMLButtonElement;
  share.hidden = false;
  share.onclick = async () => {
    const url = location.origin + "/";
    try { await navigator.clipboard.writeText(url); share.textContent = "Link copied"; } catch { share.textContent = url; }
  };
}

async function start(): Promise<void> {
  $("intro").hidden = true; $("game").hidden = false;
  try {
    const a = await api<Assign>("/api/assign", { visitor_id: VID, internal, preview });
    isInternal = a.internal;
    isTracked = a.tracked;
    if (a.internal) $("mode").textContent = "Preview/internal mode: nothing is tracked.";
    else if (!a.tracked) $("mode").textContent = "Your play is not being recorded right now (the experiment service is unavailable or switched off), so you see the standard display.";
    await loadRound();
  } catch (e) {
    $("card").textContent = "Something went wrong: " + (e as Error).message;
  }
}

$("start").addEventListener("click", start);
$("ship").addEventListener("click", () => decide("ship"));
$("hold").addEventListener("click", () => decide("hold"));
$("next").addEventListener("click", () => loadRound());

export {};
