# Development notes: running against another Flagsmith

Judges do not need this. `./start.sh` uses the project's own Flagsmith stack from `docker-compose.yml`.

Everything reads one variable, `FLAGSMITH_URL` (default `http://localhost:8101/api/v1`, the own stack). During development this project also ran on the team's shared Flagsmith:

```bash
export FLAGSMITH_URL=http://localhost:8500/api/v1
./start.sh        # never starts Docker when FLAGSMITH_URL is set
```

`src/setup_experiment.py` creates the project's own user and organisation there and writes `.state.json`. `WYSI_STATE=<path>` points the tools at another state file; keep saved states of other stacks outside the project folder. Final tests, demo and review run on the own stack. Never run `docker compose down` or `down -v` against a shared Flagsmith.
