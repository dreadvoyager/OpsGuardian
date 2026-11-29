# M0/M1 verification summary

- Run ID: `ENG-M0M1-001`
- Completed: 2026-11-29T17:43:35Z
- Scope: local synthetic sandbox only
- Source base SHA: `0c9c1de`

## Observed passing gates

| Gate | Command / observation | Result |
|---|---|---|
| Python static checks | `make lint` | Ruff lint/format and compileall passed; 14 Python files checked |
| Unit/contract tests | `make test` | 16 passed; 98.81% combined branch-aware coverage; required 80% met |
| Test warning | Pytest output | one upstream Starlette/AnyIO deprecation warning; no test failure |
| Migration render | `alembic upgrade head --sql` | PostgreSQL transactional DDL generated for `0001_foundation` |
| Compose schema | `docker compose config --quiet` | passed |
| Baseline security | `make security` | secret-pattern, `latest` manifest, and DB/queue exposure checks passed |
| Container health | `docker compose ps` plus `scripts/smoke.sh` | API, checkout, PostgreSQL, Redis, and Prometheus healthy; smoke passed |
| Real migration | containerized Alembic downgrade/upgrade | `head -> base -> head` passed |
| Durable schema | PostgreSQL table query | `alembic_version`, `audit_events`, `deployments`, `inbound_events`, `outbox`, `services` observed |
| Healthy behavior | checkout smoke + tests | absent discount succeeds as zero; explicit discount and invalid input covered |
| Fault behavior | 60 synthetic requests total | fault endpoint returned bounded HTTP 500; counter observed at 25 after first burst |
| Structured fault log | container log | service/environment/version/route/request ID/event/error type only; no body or exception message |
| Alert rule | paced 35-request burst over scrape intervals | `CheckoutHigh5xxDemo` observed `firing`, SEV2, `high_5xx`, accelerated-demo |

Local image identities at evidence capture:

- API: `sha256:24e466745353e8472c674ea2affc4d9505cd5c31982b139f126cff126d6e4af1`
- fault checkout: `sha256:025b4f668d13fab6e249c145b0d8f40a419b9287f7035e39294e1eaf2f298b54`

These are local build identities, not registry-published release provenance.

## Failures encountered and resolved

1. Initial `make bootstrap` failed because sandbox DNS/network access was denied. The same scoped dependency installation was rerun with explicit approval and succeeded.
2. Initial lint failed on import ordering, then format check found one file. Imports and formatting were corrected; the full lint/test chain passed afterward.
3. Initial Compose attempt could not reach the stopped/restricted Docker daemon. Docker Desktop and scoped Compose access were explicitly approved; no security gate was bypassed.
4. First runtime smoke attempted before the rebuilt API was reachable from the sandbox network. Container health/log inspection showed it healthy; loopback smoke was rerun with scoped access and passed.
5. The first immediate 25-request fault burst occurred before Prometheus had a usable pre-burst sample, so no alert fired. A second 35-request burst was paced across scrape intervals; the rule then fired as designed.

## Unverified or incomplete

- [GitHub Actions run 46291587158](https://github.com/dreadvoyager/OpsGuardian/actions/runs/46291587158) failed at `make security` because the runner lacked ripgrep. The workflow now installs ripgrep before that step. Local workflow checks passed, including negative checks for a missing scanner and a scanner error. Hosted verification of the fix is pending.
- Direct Python dependencies are exact-pinned, but a reviewed hash-locked transitive dependency artifact has not been generated.
- Dependency/SBOM/container vulnerability scans are not yet executed.
- M1 does not implement auth, incident detection/deduplication, SSE/dashboard, model calls, patch validation, approvals, publishing, deployment, recovery, rollback, cloud infrastructure, or benchmark claims.
- Model token counts and cost were unavailable and are recorded as `unknown`.
