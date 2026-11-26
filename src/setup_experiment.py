"""Create the whole Flagsmith side of "Would You Ship It?" from scratch, then start the experiments.

Run (needs `docker compose up -d` already running):
    python src/setup_experiment.py            # creates everything, writes ids to .state.json
    python src/setup_experiment.py --force    # create a brand new project even if state exists

What it builds (in the order Flagsmith requires):
  organisation -> project -> two environments (Production = real players, Development = A/A + simulated traffic)
  -> a warehouse connection per environment -> multivariate flag `result_view`
       control value  banner_only
       variations     with_interval, with_interval_and_floors
  -> four metrics per environment -> one experiment per environment -> start.
Metric names are the event names the server sends. Secrets stay in .state.json (git-ignored).
"""
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import fs  # noqa: E402  (provided helper, standard library only)

FLAG = "result_view"
CONTROL = "banner_only"
VARIATIONS = ["with_interval", "with_interval_and_floors"]
import metrics as _m  # noqa: E402

# (name, event, aggregation, direction): built from src/metrics.py, the single definition
METRICS = [(n, n, v[0], v[1]) for n, v in _m.TABLE.items()]
EXPECTED = {n: v[3] for n, v in _m.TABLE.items()}
HYPOTHESIS = ("Showing the 95% interval (and the 50-identity / 5-conversion floors) next to the Winning banner "
              "makes people more often right on their first call and ship fewer false winners than the banner alone.")


def ensure_login(st):
    if st.get("token"):
        return st
    email = "wysi-%s@example.com" % uuid.uuid4().hex[:8]
    password = uuid.uuid4().hex + "Aa1!"
    st.update(email=email, password=password, token=fs.register_and_login(email, password))
    fs.save_state(st)
    return st


def build_environment(project_id, name, exp_name, feature_id, option_ids):
    env = fs.must(fs.call("POST", "/environments/", {"name": name, "project": project_id}), "environment " + name)
    ek = env["api_key"]
    wh = fs.must(fs.call("POST", "/environments/%s/warehouse-connections/" % ek,
                         {"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}),
                 "warehouse " + name)
    metric_ids = {}
    for mname, event, agg, direction in METRICS:
        metric_ids[mname] = fs.create_metric(ek, mname, event, direction, agg)
    split = {option_ids[VARIATIONS[0]]: 33, option_ids[VARIATIONS[1]]: 33}  # control keeps the remaining 34
    metrics = [(metric_ids[m[0]], EXPECTED[m[0]]) for m in METRICS]
    eid = fs.create_experiment(ek, feature_id, exp_name, HYPOTHESIS, metrics, CONTROL, split)
    fs.start(ek, eid)
    return {"env_key": ek, "env_id": env["id"], "warehouse": wh["id"], "experiment": eid, "metrics": metric_ids}


def main():
    force = "--force" in sys.argv
    st = ensure_login(fs.load_state())
    if "--add-poscontrol" in sys.argv:  # extra environment for the planted-effect (positive control) simulation
        w = st.get("wysi") or sys.exit("run setup first")
        if "poscontrol" in w["environments"]:
            return print("poscontrol already exists")
        w["environments"]["poscontrol"] = build_environment(w["project"], "Positive control", "result-view-poscontrol",
                                                           w["feature"], w["options"])
        fs.save_state(st)
        return print("environment 'Positive control' created, experiment %s running" % w["environments"]["poscontrol"]["experiment"])
    if st.get("wysi") and not force:
        print("already set up (use --force for a fresh project):")
        for k, v in st["wysi"]["environments"].items():
            print("  %-12s experiment %s" % (k, v["experiment"]))
        return
    suffix = uuid.uuid4().hex[:6]
    org = fs.must(fs.call("POST", "/organisations/", {"name": "wysi org " + suffix}), "organisation")
    proj = fs.must(fs.call("POST", "/projects/", {"name": "would-you-ship-it", "organisation": org["id"]}), "project")
    fid, opts = fs.create_multivariate(proj["id"], FLAG, CONTROL, VARIATIONS)
    envs = {
        "production": build_environment(proj["id"], "Production", "result-view-live", fid, opts),
        "development": build_environment(proj["id"], "Development", "result-view-sim", fid, opts),
    }
    st = fs.load_state()
    st["wysi"] = {"org": org["id"], "project": proj["id"], "feature": fid, "options": opts, "environments": envs}
    fs.save_state(st)
    print("project %s created, flag %s with arms %s" % (proj["id"], FLAG, [CONTROL] + VARIATIONS))
    for k, v in envs.items():
        print("  %-12s experiment %s running" % (k, v["experiment"]))
    print("Next: python src/server.py")


if __name__ == "__main__":
    main()
