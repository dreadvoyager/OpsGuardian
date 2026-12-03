# OpsGuardian

OpsGuardian is a sandbox project for incident response, with the goal of taking a service regression from detection through human-approved remediation and verified recovery.

## Architecture and implementation status

![OpsGuardian architecture. The verified sandbox path runs from checkout through Prometheus and Alertmanager to FastAPI and PostgreSQL. Dashed boxes show the planned dashboard, analysis, patch validation, approvals, and recovery loop.](docs/architecture/opsguardian-flow.svg)

**M0 and M1 are complete. M2 is in progress.** The local demo turns a real synthetic checkout failure into a durable PostgreSQL incident. The alert delivery and incident writes are replay-safe in local tests. One paced fault run produced an incident in about 15 seconds. [M2 test evidence](evidence/tests/m2-ingress.md)

| Area | Working today | Remaining work |
| --- | --- | --- |
| Detection and storage | FastAPI checkout and control plane, Prometheus, Alertmanager, PostgreSQL migrations, incident timeline and transactional outbox | Complete the event contract, relay outbox events to Redis Streams, and verify worker replay |
| Operator dashboard | Prometheus shows firing alerts. The incident demo can be inspected with the SQL command below | React and Tailwind UI, scoped incident API, live SSE timeline, and Playwright coverage |
| Evidence and diagnosis | Checkout emits structured logs and Prometheus metrics | OpenTelemetry and Loki ingestion, Grafana dashboards, deployment correlation, and grounded diagnosis |
| Remediation and recovery | Repository CI and local security checks | Isolated Codex runner with independent patch tests, approval and release controls, recovery verification, and rollback |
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

## Persist a sandbox incident

With OpenSSL installed, generate a local credential once from the repository root:

```sh
mkdir -m 700 .local
openssl rand -hex -out .local/alert-webhook-token 32
chmod 0444 .local/alert-webhook-token
```

The private directory is ignored by Git and excluded from image builds. The file is readable by both non-root containers through their read-only secret mounts.

```sh
docker compose -f compose.yaml -f compose.incidents.yaml --profile fault up --build --wait
docker compose exec -T api alembic upgrade head
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U opsguardian -d opsguardian \
  < scripts/seed-local-incidents.sql
```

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

After the alert fires, inspect the incident:

```sh
docker compose exec -T postgres psql -U opsguardian -d opsguardian \
  -c 'SELECT rule_id, state, occurrences FROM incidents ORDER BY opened_at DESC;'
```

Expect one active `high_5xx` incident in `DETECTED` state on a clean demo database. Alertmanager authenticates with a sandbox-only bearer credential. A resolved monitoring alert is recorded as an inbound event and leaves incident closure to the future recovery gate.

Stop the incident demo and preserve its named volumes:

```sh
docker compose -f compose.yaml -f compose.incidents.yaml --profile fault down
```

## Project documentation

- [Goals and acceptance targets](GOALS.md)
- [Foundation architecture and trust boundaries](docs/architecture/m0-foundation.md)
- [Threat model](docs/threat-model.md)
- [M1 verification](evidence/tests/m1-summary.md) and [M2 ingress verification](evidence/tests/m2-ingress.md)
