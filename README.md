# OpsGuardian

OpsGuardian is a sandbox project for incident response, with the goal of taking a service regression from detection through human-approved remediation and verified recovery.

## Architecture and implementation status

![OpsGuardian architecture. The sandbox path runs from checkout through Prometheus and Alertmanager to FastAPI, PostgreSQL, and the live dashboard. Dashed boxes show planned analysis, patch validation, approvals, and recovery.](docs/architecture/opsguardian-flow.svg)

**M0–M2 are complete locally, and M3 is in progress.** A synthetic checkout failure produces a durable PostgreSQL incident and updates the dashboard without a reload. Open an incident's **Investigation** panel to see evidence from its alert receipt, a historical Prometheus sample when available, and the information needed before assessing a fix. [M2 browser and relay evidence](evidence/tests/m2-dashboard.md)

| Area | Working today | Remaining work |
| --- | --- | --- |
| Detection and storage | Sandbox rules for checkout errors, high latency, and lost telemetry. Alertmanager delivers alerts to FastAPI, and PostgreSQL and Redis Streams store and relay incident events | Add a downstream consumer and operational replay tooling |
| Operator dashboard | React and Tailwind dashboard, service-scoped incident API, live SSE timeline with reconnect and polling fallback | Add diagnosis, patch, approval and recovery views, and shared-environment identity |
| Evidence and diagnosis | Read-only investigation with a scoped alert receipt, a bounded historical Prometheus query, and a rule-based finding that lists missing evidence | Correlate OpenTelemetry/Loki logs and verified deployment revisions, persist evidence snapshots, and enable model diagnosis |
| Remediation and recovery | Checkout patch path, size, and credential checks. A trusted test fixture independently fails on the Git base and passes after applying the checked diff | Verified isolation for live Codex candidates, downstream worker, approval and release controls, recovery verification, and rollback |
| Delivery | Local Docker Compose and GitHub Actions workflow | Terraform sandbox deployment, live URL or verified runnable release, benchmark, and final evidence pack |

The handover defines 16 functional requirements and 21 acceptance tests. The [milestone plan](PLANS.md) maps the MVP requirements and acceptance tests to delivery stages. The [evidence index](evidence/INDEX.md) tracks what has actually been verified for the challenge.

## Run the local stack

Install Docker Engine or Docker Desktop with Compose v2, Make, and curl. Ports `8000`, `8080`, and `9090` must be available. Run these commands from the repository root:

```sh
docker compose up --build --wait
docker compose exec -T api alembic upgrade head
make smoke
```

The migration runs inside the API container, where it can reach PostgreSQL on the Compose network. The stack uses local demo credentials and synthetic data.

| Service | Local endpoint |
| --- | --- |
| Checkout | [API docs](http://localhost:8000/docs) · [Metrics](http://localhost:8000/metrics/) |
| Control plane | [Liveness](http://localhost:8080/health/live) · [Readiness](http://localhost:8080/health/ready) |
| Prometheus | [Alerts](http://localhost:9090/alerts) · [Targets](http://localhost:9090/targets) |

## Try the checkout regression

Send a checkout request without a discount. The healthy service returns HTTP 200 and a total of 2,000 cents.

```sh
curl -si http://localhost:8000/checkout \
  -H 'Content-Type: application/json' \
  -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":2}'
```

Start the opt-in fault fixture on port `8002`, then send it the same request. Expect HTTP 500.

```sh
docker compose --profile fault up --build --wait checkout-fault
curl -si http://localhost:8002/checkout \
  -H 'Content-Type: application/json' \
  -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":2}'
docker compose logs --tail=20 checkout-fault
```

Check the [fault fixture metrics](http://localhost:8002/metrics/) for the `5xx` request counter. To see `CheckoutHigh5xxDemo` fire in Prometheus, let it scrape the counter first, then send about five failing requests per second for 20 seconds. The rule requires at least 20 requests in a 15-second window and an error rate above 10% sustained for five seconds. [Alert rule](observability/prometheus/rules.yml)

Stop the stack and preserve its named volumes:

```sh
docker compose --profile fault down
```

## Run the development checks

Install Python 3.13 and ripgrep (`rg`), then run:

```sh
make bootstrap
make lint
make test
make security
```

`make bootstrap` creates a local virtual environment and installs the development dependencies. The GitHub Actions workflow also renders migration SQL and validates both Compose configurations. The PostgreSQL integration test runs when `M2_TEST_DATABASE_URL` points to a disposable loopback database named `opsguardian_m2_test`. The revised CI workflow provisions that database and still needs a hosted run on the M2 revision. [CI workflow](.github/workflows/ci.yml)

To run the browser acceptance test, start the incident demo on a clean, seeded database and leave it running before sending any fault traffic. Install frontend dependencies and Chromium with Node 22:

```sh
npm --prefix apps/web ci
npm --prefix apps/web exec -- playwright install chromium
make e2e
```

With Chrome installed, use `OPSGUARDIAN_BROWSER_CHANNEL=chrome make e2e` instead of downloading Chromium. The test starts its own synthetic traffic and checks that one incident and its timeline appear in the open dashboard.

## Inspect an investigation

Select an incident and expand **Investigation**. The dashboard builds a small evidence bundle from the service-scoped alert record and queries Prometheus at the incident's creation time. If the sample is unavailable, the panel lists it under missing evidence. The local finding describes the detected symptom, cites its evidence, and remains **Needs investigation** while application logs and a verified deployment revision are missing.

The local API exposes the same read-only bundle and its SHA-256 at `GET /api/v1/incidents/{id}/investigation`. No model is invoked by this endpoint. The fixture in `make test` exercises the patch policy and runs the same trusted discount check on the original source and the version with the checked fixture diff applied. Live candidate execution remains gated on verified runtime isolation.

## Persist a sandbox incident

With OpenSSL installed, generate a local credential once from the repository root:

```sh
umask 077
mkdir -p -m 700 .local
test -f .local/alert-webhook-token || openssl rand -hex -out .local/alert-webhook-token 32
test -f .local/dashboard-token || openssl rand -hex -out .local/dashboard-token 32
chmod 0444 .local/alert-webhook-token .local/dashboard-token
```

The private directory is ignored by Git and excluded from image builds. The file is readable by both non-root containers through their read-only secret mounts.

```sh
docker compose -f compose.yaml -f compose.incidents.yaml --profile fault up --build --wait
docker compose exec -T api alembic upgrade head
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U opsguardian -d opsguardian \
  < scripts/seed-local-incidents.sql
```

Open the [local dashboard](http://127.0.0.1:8080/dashboard/) and sign in as `viewer` with the contents of `.local/dashboard-token`. The dashboard shows only the configured sandbox service. Use the **All types**, **Errors**, **Latency**, and **Telemetry** filters above the list to filter across pages. The search box narrows the current page. Select an incident to view its timeline, then expand an event to see its type and sequence. The workspace sidebar links to Prometheus alerts and scrape targets. On mobile, use the navigation button in the header. The live indicator reports stream or polling status, and new events briefly highlight their incident row. A separate Alertmanager token authenticates ingestion.

Send one warm-up fault request and wait for at least one scrape before starting paced traffic. Then send 100 failing requests using the same payload:

```sh
for request in $(seq 1 100); do
  curl --silent --show-error --output /dev/null --write-out '%{http_code}\n' \
    http://localhost:8002/checkout \
    -H 'Content-Type: application/json' \
    -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":2}' || break
  sleep 0.2
done
```

After the alert fires, the incident appears in the dashboard. Select it to view its timeline. To inspect the same incident and its transport event from the terminal:

```sh
docker compose exec -T postgres psql -U opsguardian -d opsguardian \
  -c 'SELECT rule_id, state, occurrences FROM incidents ORDER BY opened_at DESC;'
docker compose exec -T redis redis-cli XLEN opsguardian:incident-events:v1
```

Expect one active `high_5xx` incident in `DETECTED` state on a clean demo database. Alertmanager authenticates with a sandbox-only bearer credential. A resolved monitoring alert is recorded as an inbound event and leaves incident closure to the future recovery gate.

Try the other rules on the same local fixture:

- **High checkout latency.** Wait for the error traffic to stop, then run the loopback command below. The explicit discount preserves HTTP 200 while the `demo-slow` fixture adds latency. A p95 above 800 ms with at least 10 requests in the 20-second window must persist for five seconds.
- **Checkout telemetry unavailable.** After the fault fixture shows as healthy in Prometheus, stop only `checkout-fault` with the same Compose project and files used to start the demo. Wait for Prometheus to see six seconds of failed scrapes, then start `checkout-fault` again. This signal describes missing telemetry. It does not confirm an application outage.

```sh
for request in $(seq 1 24); do
  curl --fail --silent --show-error --output /dev/null \
    http://127.0.0.1:8002/checkout \
    -H 'Content-Type: application/json' \
    -d '{"sku":"demo-slow","unit_price_cents":1000,"quantity":1,"discount_percent":0}' || break
done
```

Stop the incident demo and preserve its named volumes:

```sh
docker compose -f compose.yaml -f compose.incidents.yaml --profile fault down
```

## Project documentation

- [Goals and acceptance targets](GOALS.md)
- [Foundation architecture and trust boundaries](docs/architecture/m0-foundation.md)
- [Threat model](docs/threat-model.md)
- [M1 verification](evidence/tests/m1-summary.md) and [M2 ingress verification](evidence/tests/m2-ingress.md)
- [M2 browser and relay verification](evidence/tests/m2-dashboard.md)
- [Production readiness gates](docs/production-readiness.md)
