"""Smoke test: whole Flagsmith experiment path in about 8 REST calls plus an SDK burst.
Run:  python tools/smoke.py        (needs the stack from docker-compose.yml running)
It creates its OWN throwaway user and a "smoke-xxxxxx" project in that Flagsmith, and keeps its login in
.state.smoke.json (git-ignored). It never reads or rewrites the game's .state.json, so the game keeps working.
"""
import os
import random, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["WYSI_STATE"] = os.environ.get("WYSI_SMOKE_STATE") or os.path.join(HERE, "..", ".state.smoke.json")
import fs  # noqa: E402  (reads WYSI_STATE at import)

BASE_API_ROOT = fs.BASE[: -len("/v1")]


def main():
    st = fs.load_state()
    if not st.get("token"):
        email = f"dev-{uuid.uuid4().hex[:8]}@example.com"
        password = uuid.uuid4().hex + "Aa1!"
        st.update(email=email, password=password, token=fs.register_and_login(email, password))
        fs.save_state(st)
    st = fs.setup_project("smoke-" + uuid.uuid4().hex[:6])
    ek = st["env_key"]
    fid, opts = fs.create_multivariate(st["project"], "smoke_flag", "a", ["b"])
    m = fs.create_metric(ek, "smoke_goal", "smoke_goal", "up")
    eid = fs.create_experiment(ek, fid, "smoke-exp", "b beats a", [(m, "increase")], "a", {opts["b"]: 50})
    fs.start(ek, eid)
    print("experiment running:", eid)

    import flagsmith
    from flagsmith.analytics import EventProcessorConfig
    sdk = flagsmith.Flagsmith(
        environment_key=ek, api_url=fs.BASE + "/", enable_events=True,
        event_processor_config=EventProcessorConfig(events_api_url=BASE_API_ROOT + "/", max_buffer_items=50,
                                                    flush_interval_seconds=2))
    rnd = random.Random(1)
    arms = {}
    for i in range(300):
        ident = f"user-{i}"
        flag = sdk.get_experiment_flag("smoke_flag", ident)
        arm = getattr(flag, "variant", None) or "control"
        arms[arm] = arms.get(arm, 0) + 1
        if rnd.random() < (0.35 if arm == "b" else 0.25):
            sdk.track_event("smoke_goal", identifier=ident)
    sdk._event_processor.flush()
    time.sleep(3)
    print("arms served:", arms)
    out = fs.refresh_and_read(ek, eid)
    print("refresh status:", out["refresh_status"])
    print("results keys:", list((out["results"] or {}).keys()))
    st = fs.load_state(); st.update(smoke_experiment=eid); fs.save_state(st)


if __name__ == "__main__":
    main()
