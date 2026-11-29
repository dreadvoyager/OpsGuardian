# OpsGuardian

OpsGuardian is a sandbox project for incident response, with the goal of taking a service regression from detection through human-approved remediation and verified recovery.

The current milestone (M1) demonstrates the first step. A synthetic checkout service emits request metrics and structured logs. An opt-in fault fixture returns HTTP 500 when a discount is omitted, and Prometheus can alert on a sustained increase in errors. Incident records, diagnosis, patch review, and recovery are planned for later milestones. [Milestone plan](PLANS.md)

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

`make bootstrap` creates a local virtual environment and installs the development dependencies. GitHub Actions runs these checks, renders the migration SQL, and validates the Compose configuration. [CI workflow](.github/workflows/ci.yml)

## Project documentation

- [Goals and acceptance targets](GOALS.md)
- [Architecture and trust boundaries](docs/architecture/m0-foundation.md)
- [Threat model](docs/threat-model.md)
- [Verification results and known gaps](evidence/tests/m1-summary.md)
