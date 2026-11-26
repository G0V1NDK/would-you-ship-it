"""Tiny Flagsmith REST helper (standard library only).

Config through environment variables:
  FLAGSMITH_URL   base URL of the API, default http://localhost:8101/api/v1 (own stack); shared Flagsmith: http://localhost:8500/api/v1
  FLAGSMITH_TOKEN user token (set by smoke.py into .state.json if not given)

State (ids, environment key, test login) lives in .state.json, which is git-ignored.
Never commit tokens or passwords.
"""
import json, os, time, urllib.request, urllib.error

BASE = os.environ.get("FLAGSMITH_URL", "http://localhost:%s/api/v1" % os.environ.get("FS_PORT", "8101")).rstrip("/")
HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.abspath(os.environ.get("WYSI_STATE") or os.path.join(HERE, "..", ".state.json"))  # git-ignored; WYSI_STATE picks another file (e.g. .state.own.json for the own stack)


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_state(st):
    with open(STATE_FILE, "w") as f:
        json.dump(st, f, indent=1)


def call(method, path, body=None, token=None, headers=None):
    """Return (status, parsed_json_or_text). Never raises on HTTP errors."""
    h = {"Content-Type": "application/json"}
    token = token or os.environ.get("FLAGSMITH_TOKEN") or load_state().get("token")
    if token:
        h["Authorization"] = "Token " + token
    if headers:
        h.update(headers)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else None)
    except urllib.error.HTTPError as e:
        t = e.read().decode()
        try:
            return e.code, json.loads(t)
        except Exception:
            return e.code, t[:300]


def must(res, what):
    status, body = res
    if status >= 300:
        raise RuntimeError(f"{what} failed: HTTP {status} {str(body)[:300]}")
    return body


def register_and_login(email, password):
    """Create a local test admin (first user on a fresh stack) and return a token."""
    call("POST", "/auth/users/", {"email": email, "password": password, "first_name": "Test",
                                   "last_name": "Admin", "marketing_consent_given": False}, token="")
    body = must(call("POST", "/auth/login/", {"email": email, "password": password}, token=""), "login")
    return body["key"]


def setup_project(name):
    """organisation -> project -> environment -> warehouse (Flagsmith Postgres)."""
    st = load_state()
    org = must(call("POST", "/organisations/", {"name": name + " org"}), "organisation")
    proj = must(call("POST", "/projects/", {"name": name, "organisation": org["id"]}), "project")
    env = must(call("POST", "/environments/", {"name": "Dev", "project": proj["id"]}), "environment")
    ek = env["api_key"]
    wh = must(call("POST", f"/environments/{ek}/warehouse-connections/",
                   {"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}), "warehouse")
    st.update(org=org["id"], project=proj["id"], env_key=ek, env_id=env["id"], warehouse=wh["id"])
    save_state(st)
    return st


def create_multivariate(project_id, name, control_value, variations):
    """variations: list of keys. Each gets 0% default allocation. Returns (feature_id, {key: option_id})."""
    f = must(call("POST", f"/projects/{project_id}/features/",
                  {"name": name, "type": "MULTIVARIATE", "default_enabled": True,
                   "initial_value": control_value}), "feature")
    opts = {}
    for key in variations:
        # gotchas: body needs "feature" and "key"; key may not be "control"
        o = must(call("POST", f"/projects/{project_id}/features/{f['id']}/mv-options/",
                      {"type": "unicode", "string_value": key, "default_percentage_allocation": 0,
                       "key": key, "feature": f["id"]}), "mv-option")
        opts[key] = o["id"]
    return f["id"], opts


def create_metric(env_key, name, event, direction="up", aggregation="occurrence"):
    m = must(call("POST", f"/environments/{env_key}/experiment-metrics/",
                  {"name": name, "description": name, "aggregation": aggregation, "direction": direction,
                   "definition": {"version": 1, "event": event}}), "metric")
    return m["id"]


def create_experiment(env_key, feature_id, name, hypothesis, metrics, control_value, split, audience_segment=None):
    """metrics: [(metric_id, expected_direction)]; split: {option_id: percentage}."""
    rollout = {"enabled": True, "rollout_percentage": 100,
               "feature_state_value": {"type": "string", "value": control_value},  # "string", not "unicode"
               "multivariate_feature_state_values": [
                   {"multivariate_feature_option": oid, "percentage_allocation": pct} for oid, pct in split.items()]}
    if audience_segment:
        rollout["audience"] = {"segment_ids": [audience_segment]}
    body = {"feature": feature_id, "name": name, "hypothesis": hypothesis,
            "metrics": [{"metric": m, "expected_direction": d} for m, d in metrics],
            "experiment_rollout": rollout}
    return must(call("POST", f"/environments/{env_key}/experiments/", body), "experiment")["id"]


def start(env_key, exp_id):
    return must(call("POST", f"/environments/{env_key}/experiments/{exp_id}/start/"), "start")


def refresh_and_read(env_key, exp_id, wait=8):
    """Refresh exposures and results, wait, read. A second refresh within 5 minutes returns HTTP 429."""
    r1 = call("POST", f"/environments/{env_key}/experiments/{exp_id}/exposures/refresh/")
    r2 = call("POST", f"/environments/{env_key}/experiments/{exp_id}/results/refresh/")
    time.sleep(wait)
    exp = call("GET", f"/environments/{env_key}/experiments/{exp_id}/exposures/")[1]
    res = call("GET", f"/environments/{env_key}/experiments/{exp_id}/results/")[1]
    return {"refresh_status": (r1[0], r2[0]), "exposures": exp, "results": res}


def send_raw_event(env_key, event, identifier, value=None, traits=None):
    """Post an event without any SDK. Returns (status, body); 202 means accepted."""
    root = BASE[: -len("/v1")] if BASE.endswith("/v1") else BASE
    ev = {"event": event, "identifier": identifier, "timestamp": int(time.time() * 1000)}
    if value is not None:
        ev["value"] = value
    if traits:
        ev["traits"] = traits
    req = urllib.request.Request(BASE + "/events/", data=json.dumps({"events": [ev]}).encode(),
                                 headers={"Content-Type": "application/json", "X-Environment-Key": env_key},
                                 method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
