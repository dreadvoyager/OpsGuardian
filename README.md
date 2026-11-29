# OpsGuardian

OpsGuardian is an evidence-first, approval-gated incident remediation platform. The current repository implements M0/M1 only: project governance plus an observable checkout foundation with healthy and deliberately faulty synthetic behavior. Incident detection, AI diagnosis, publishing, deployment, and recovery are not yet implemented and must not be inferred from this scaffold.

The authoritative specification currently lives at `/Users/adeebkhan/Downloads/handover.md`. Read it with `AGENTS.md`, `GOALS.md`, and `PLANS.md` before changing the system.

## Prerequisites

- Python 3.13.x
- Docker Engine/Desktop and Docker Compose v2+
- GNU or BSD Make, Git, and curl
- Ports 8000, 8002, 8080, and 9090 free for the complete M1 demo

Node and Codex CLI are future milestone prerequisites; M1 does not invoke either.

## Local Python verification

```bash
make bootstrap
make lint
make test
make security
```

`make bootstrap` creates `.venv` and installs exact direct dependency versions. A fully resolved, hash-locked transitive dependency file remains an explicit M1 release-readiness gap until generated and reviewed from the successful environment.

## Compose workflow

```bash
cp .env.example .env
# Replace local placeholder database password before any nonlocal use.
make up
make migrate
make smoke
```

Endpoints:

- checkout: `http://localhost:8000`
- control plane health: `http://localhost:8080/health/live`
- Prometheus: `http://localhost:9090`

The faulty comparison fixture is explicit and sandbox-only:

```bash
make demo-fault
curl -sS -X POST http://localhost:8002/checkout \
  -H 'content-type: application/json' \
  -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":1}'
```

That request is expected to return HTTP 500 and increment the faulty service's 5xx metric. Never enable this mode in a real environment. Shut down without deleting data using `make down`.

## Healthy contract

```bash
curl -sS -X POST http://localhost:8000/checkout \
  -H 'content-type: application/json' \
  -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":2}'
```

Expected total is 2000 cents with a zero discount. Valid explicit discounts are preserved; Pydantic rejects invalid prices, quantities, and discount ranges.

## Common failures

- Readiness returns 503: inspect the minimal dependency names/statuses; it intentionally omits credentials and exception details.
- Docker cannot pull images: obtain network authorization; never substitute unpinned `latest` tags.
- Database migration fails: verify `DATABASE_URL`, PostgreSQL health, and that the host is `postgres` inside Compose or `localhost` from the host.
- Port collision: stop the conflicting local service or adjust the host-side Compose mapping; internal service ports and Prometheus targets stay unchanged.

No target performs volume deletion, cloud deployment, Git push, or credential changes.
