// Results page: renders what /api/results returns (trimmed Flagsmith numbers + our honest reading).
interface Arm { n: number; sum: number; mean: number | null }
interface Inf { lift: number | null; ci_low: number | null; ci_high: number | null; chance_to_win: number | null; reading: string }
interface Metric { metric: string; arms: Record<string, Arm>; inference: Record<string, Inf>; collecting: boolean }
interface Res {
  env: string; refresh: string; as_of: string | null; our_srm_p_value: number | null; flagsmith_srm_p_value: number | null;
  srm_flag: boolean; excluded_identities: number | null; metrics: Metric[]; note: string; errors?: string[];
  local: { by_class?: Record<string, Record<string, { plays: number; correct: number; shipped_false: number }>>; visitors_by_arm: Record<string, number>; plays_by_arm: Record<string, { plays: number; correct: number }>; visitors_completed_all_rounds: number } | null;
}

const esc = (s: string) => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" } as Record<string, string>)[c]);
const num = (x: number | null | undefined, d = 1, signed = false) =>
  x == null ? "n/a" : (signed && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%";

function render(r: Res): void {
  document.getElementById("status")!.textContent =
    `Environment: ${r.env}. Flagsmith data as of: ${r.as_of ?? "not computed yet"}. Refresh: ${r.refresh}.`;
  let h = "";
  if (r.env !== "production") {
    h += `<div class="reveal bad"><b class="bad">Not real players.</b> This is the <b>${esc(r.env)}</b> environment: its numbers come from scripted, simulated visitors used for testing the pipeline. Real players are only counted in Production.</div>`;
  }
  if (r.errors && r.errors.length) {
    h += `<div class="reveal bad"><b class="bad">Flagsmith results could not be read.</b> ${esc(r.errors.join("; "))}. The tables below are empty because of that, not because nobody played.</div>`;
  }
  h += `<div class="card"><h2>How to read this</h2><p>Each display is compared with the control (<code>banner_only</code>). The reading column follows one rule: <b>if the 95% interval crosses zero, the result is inconclusive</b>, whatever Flagsmith's banner says. Below 50 identities per arm (and, for occurrence metrics only, 5 conversions per arm) Flagsmith shows "Collecting data".</p></div>`;
  if (r.local) {
    const l = r.local;
    const parts = Object.entries(l.visitors_by_arm).map(([a, n]) => `${esc(a)} ${n}`);
    h += `<div class="card"><h2>Who played</h2><p>` +
      (parts.length ? `${r.env === "production" ? "Production visitors (anyone not in internal/preview mode; includes test plays)" : "Counted visitors (simulated, not real people)"} per display: ${parts.join(", ")}. Finished all rounds: ${l.visitors_completed_all_rounds}.`
                    : (r.env === "production" ? `No real players yet on this server.` : `No counted visitors yet in this environment.`)) + `</p></div>`;
  }
  if (r.local && r.local.by_class && Object.keys(r.local.by_class).length) {
    const cls = ["true_winner", "true_loser", "aa_null", "peeking_null"];
    const label: Record<string, string> = { true_winner: "Real winners", true_loser: "Real losers", aa_null: "No real difference", peeking_null: "Early look fooled the banner" };
    h += `<div class="card"><h2>Right calls by card type</h2><p class="fine">Share of plays that were right, per display. Raw counts from this server (not Flagsmith's inference), ${r.env === "production" ? "Production visitors only, internal/preview plays excluded" : "simulated visitors, not real people"}.</p><table><tr><th>Card type</th>`;
    const arms = Object.keys(r.local.by_class);
    for (const a of arms) h += `<th>${esc(a)}</th>`;
    h += `</tr>`;
    for (const c of cls) {
      h += `<tr><td>${label[c]}</td>`;
      for (const a of arms) { const v = r.local.by_class[a][c]; h += `<td>${v ? Math.round(100 * v.correct / v.plays) + "% (" + v.plays + ")" : "-"}</td>`; }
      h += `</tr>`;
    }
    h += `</table></div>`;
  }
  if (r.local) {
    const done = r.local.visitors_completed_all_rounds;
    h += `<div class="card"><h2>Progress to 300 finished players</h2><progress max="300" value="${Math.min(done, 300)}" style="width:100%"></progress><p class="fine">${done} of 300 ${r.env === "production" ? "players" : "simulated visitors"} finished all five cards.</p></div>`;
  }
  if (r.srm_flag) h += `<div class="reveal bad"><b class="bad">Sample ratio mismatch.</b> Arm sizes do not match the planned split (p = ${r.our_srm_p_value?.toExponential(2)}). Do not trust the comparison below.</div>`;
  else if (r.our_srm_p_value != null) h += `<p class="fine">Split check (our chi-square): p = ${r.our_srm_p_value.toFixed(3)}. No mismatch flagged.</p>`;
  for (const m of r.metrics) {
    h += `<div class="card"><h2>${esc(m.metric)}</h2><table><tr><th>Display</th><th>Identities</th><th>Mean</th></tr>`;
    for (const [a, v] of Object.entries(m.arms)) h += `<tr><td>${esc(a)}</td><td>${v.n}</td><td>${v.mean == null ? "n/a" : v.mean.toFixed(3)}</td></tr>`;
    h += `</table>`;
    if (m.collecting) h += `<p class="fine">Collecting data: Flagsmith needs 50 identities per arm (plus 5 conversions per arm for occurrence metrics) before it shows an interval.</p>`;
    else {
      h += `<table><tr><th>Versus control</th><th>Lift</th><th>95% interval</th><th>Reading</th></tr>`;
      for (const [a, i] of Object.entries(m.inference)) {
        h += `<tr><td>${esc(a)}</td><td>${num(i.lift, 1, true)}</td><td>${num(i.ci_low, 1, true)} to ${num(i.ci_high, 1, true)}</td><td>${esc(i.reading)}</td></tr>`;
      }
      h += `</table>`;
    }
    h += `</div>`;
  }
  h += `<p class="fine">${esc(r.note)}</p>`;
  document.getElementById("out")!.innerHTML = h;
}

async function load(): Promise<void> {
  try {
    const r = await fetch("/api/results");
    const j = await r.json();
    if (!r.ok) throw new Error(j.error);
    render(j as Res);
  } catch (e) {
    document.getElementById("status")!.textContent = "Could not load results: " + (e as Error).message;
  }
}
load();
setInterval(load, 60000);

export {};
