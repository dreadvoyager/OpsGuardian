# OpsGuardian

OpsGuardian detects synthetic checkout failures, collects evidence, and guides an operator through an approved recovery on a local sandbox. Run `make demo-up` to start the dashboard and its dependencies. [Full demo walkthrough](docs/demo.md)

## Architecture and implementation status

![OpsGuardian architecture. Prometheus and Alertmanager detect checkout incidents, and the OpenTelemetry Collector sends checkout errors to Loki. The investigation worker saves scoped evidence for the dashboard. The local recovery path binds approval to an image before the controller rolls it out and verifies health. Dashed boxes show planned provenance, live patch validation, and protected release.](docs/architecture/opsguardian-flow.svg)

**M0–M2 are complete locally, and M3 is in progress.** A synthetic checkout failure produces a durable PostgreSQL incident and updates the dashboard without a reload. Open its **Investigation** panel to see the alert receipt, a historical Prometheus sample, and a correlated checkout error from Loki when those sources are available. [M3 log correlation evidence](evidence/tests/m3-log-correlation.md)

| Area | Working today | Remaining work |
| --- | --- | --- |
| Detection and storage | Sandbox alert rules, durable incident delivery, and bounded restoration of missing investigation snapshots | Add general queue replay and consumer lag monitoring |
| Operator dashboard | React and Tailwind dashboard, live incident stages, downloadable audit, and sandbox approval and recovery panel | Add live patch review and shared-environment identity |
| Evidence and diagnosis | A Redis Streams consumer saves the first bounded investigation snapshot. The scoped dashboard shows the receipt, historical Prometheus sample, and correlated checkout error when available | Verify deployment revisions and enable model diagnosis |
| Remediation and recovery | Trusted red-to-green patch test fixture. The manual recovery path requires a one-use, exact-image sandbox approval before rollout and checks health before resolving the incident | Isolated live Codex candidates, protected hosted release, and executed rollback |
| Delivery | Local Docker Compose demo and GitHub Actions workflow | Verify a hosted sandbox, provider controls, and the full acceptance matrix |

The handover defines 16 functional requirements and 21 acceptance tests. The [milestone plan](PLANS.md) maps the MVP requirements and acceptance tests to delivery stages. The [evidence index](evidence/INDEX.md) tracks what has actually been verified for the challenge.

## Run the local stack

For the full dashboard workflow, use `make demo-up`. It sets up the synthetic service registry, local credentials, log correlation, and sandbox approvals. [Demo instructions](docs/demo.md)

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

`make bootstrap` creates a local virtual environment and installs the development dependencies. The GitHub Actions workflow renders migration SQL, validates the Compose configurations, and provisions PostgreSQL for integration tests. To run those tests locally, set `M2_TEST_DATABASE_URL` to a disposable loopback database named `opsguardian_m2_test`. [CI workflow](.github/workflows/ci.yml)

Run `make test-live` while the dashboard is running and open **Project checks** from the sidebar. It shows code style and syntax, baseline security, Python tests and coverage, and the production frontend build. Open **Individual backend tests** to see names and results grouped by suite. The panel polls every two seconds while open and records skipped integration cases when the disposable database is unavailable. Run the browser checks separately with `make e2e` against a clean demo stack. Terminal output includes the full test diagnostics.

To run the browser acceptance test, start the incident demo on a clean, seeded database and leave it running before sending any fault traffic. Install frontend dependencies and Chromium with Node 22:

```sh
npm --prefix apps/web ci
npm --prefix apps/web exec -- playwright install chromium
make e2e
```

With Chrome installed, use `OPSGUARDIAN_BROWSER_CHANNEL=chrome make e2e` instead of downloading Chromium. The test starts its own synthetic traffic and checks that one incident and its timeline appear in the open dashboard. When running the log-enabled stack below, set `OPSGUARDIAN_EXPECT_LOG_EVIDENCE=1` to verify the saved error in the dashboard too.

## Inspect an investigation

Each incident has a reference such as `INC001`. Enter the full reference in the dashboard search box to find it across pages. References are unique within one PostgreSQL deployment and stay the same on replay. The number has at least three digits, grows after `INC999`, and can have gaps. Existing incidents are backfilled in creation order, and internal UUIDs stay valid.

Select an incident and expand **Investigation**. For a high-error-rate incident, OpsGuardian looks for one matching checkout error in the 20 seconds before the incident opened. The OpenTelemetry Collector and Loki run on private Compose networks. The dashboard shows a fixed summary of the matching error. The local log store is best-effort and clears on restart. The worker saves the first evidence bundle in PostgreSQL with a capture time and checksum. Earlier snapshots keep their originally captured evidence. The panel lists missing sources and the rule-based finding stays **Needs investigation** while deployment verification is pending.

The API accepts either a reference or a UUID at `GET /api/v1/incidents/{id}/investigation`, and returns the bundle and its SHA-256. The fixture in `make test` applies a checked test patch and runs the trusted discount check before and after. Live candidate execution remains gated on verified runtime isolation.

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
docker compose -f compose.yaml -f compose.incidents.yaml -f compose.logs.yaml --profile fault up --build --wait
docker compose exec -T api alembic upgrade head
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U opsguardian -d opsguardian \
  < scripts/seed-local-incidents.sql
```

Open the [local dashboard](http://127.0.0.1:8080/dashboard/) and sign in as `viewer` with the contents of `.local/dashboard-token`. **Open incidents** shows work in progress. **Closed incidents** includes verified resolutions and archived history, with each state labeled. The **Errors**, **Latency**, and **Telemetry** filters work in either queue. A full incident ID searches both queues. Select an incident to see its audit timeline, including the actor, time, decision, and correlation ID where recorded. Expand **Investigation** to review its evidence.

The selected incident’s progress shows **Detection → Investigation → Approval → Remediation → Resolution**. The queue and incident detail refresh on server events, with five-second polling when the connection drops. Recovery stays in progress until the approved image passes the health checks. Archived examples show their archive status and date. [Project objective](GOALS.md) · [Walkthrough](docs/demo.md)

Use **Download audit JSON** to save the selected incident, its audit timeline, and its saved investigation. The file includes a SHA-256 checksum of the exported payload. Each request includes up to 100 timeline entries. If `timeline.next_cursor` is set, request the next page with `cursor` set to that value and `through` set to `through_state_version` to keep the timeline cutoff stable.

If a queue outage leaves gaps in saved investigations, run `make demo-replay` to preview up to 20 committed detections for the local sandbox service. Run `make demo-replay-apply` to rebuild those missing snapshots. A repeated run keeps existing snapshots and does not publish queue messages or trigger remediation.

With the local dashboard running and at least one recorded incident, `make benchmark` measures authenticated list and detail reads from 10 viewers over five minutes. It prints p50, p95, maximum latency, and failures, and saves the raw timings under `.local/benchmarks/`. The labeled failure benchmark remains a separate milestone.

Run `make demo-history` after setup to add six clearly labeled archived examples. The command can be repeated safely. Live monitoring and verified recoveries retain their own audit records.

To run the incident stack without log evidence, omit `-f compose.logs.yaml`. When the overlay is enabled, Compose waits for Loki before starting the collector. After startup, send one warm-up fault request and wait for at least one scrape before starting paced traffic. Then send 100 failing requests using the same payload:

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
docker compose -f compose.yaml -f compose.incidents.yaml -f compose.logs.yaml --profile fault down
```

## Project documentation

- [Goals and acceptance targets](GOALS.md)
- [Foundation architecture and trust boundaries](docs/architecture/m0-foundation.md)
- [Threat model](docs/threat-model.md)
- [M1 verification](evidence/tests/m1-summary.md) and [M2 ingress verification](evidence/tests/m2-ingress.md)
- [M2 browser and relay verification](evidence/tests/m2-dashboard.md)
- [Production readiness gates](docs/production-readiness.md)
- [Local acceptance status and known limitations](docs/known-limitations.md)
- [PostgreSQL data model](docs/architecture/data-model.md) and [local operations runbook](docs/runbooks/local-operations.md)
