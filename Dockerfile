# Optional: run the game itself in a container (Flagsmith still runs from docker-compose.yml).
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY tools ./tools
ENV PORT=8111 HOST=0.0.0.0
EXPOSE 8111
# Needs FLAGSMITH_ENV_KEY (the Production environment key), FLAGSMITH_API_URL and FLAGSMITH_EVENTS_URL pointing at your Flagsmith.
# Tested 26 Nov 2026: builds, serves, and tracked an assignment against local Flagsmith (host.docker.internal:8101, Development key; with FLAGSMITH_URL set, API and events URLs follow it).
# On Linux add --add-host=host.docker.internal:host-gateway. The /results page needs the admin token in .state.json (mount it read-only), otherwise it returns an error.
CMD ["python", "src/server.py"]
