# M2 incident ingress verification

- Date: 2026-12-03
- Run ID: ENG-M2-001
- Base commit: `09f7d6b`
- Environment: local Docker Compose, disposable PostgreSQL 17.6, Prometheus 3.5.0, Alertmanager 0.28.1, synthetic checkout fixtures

| Check | Observed result |
|---|---|
| `make lint`, `make security`, base and incident profile Compose config, and offline Alembic upgrade SQL | Passed |
| `make test` with `M2_TEST_DATABASE_URL` pointing to the disposable loopback database | 24 passed with 98.68% combined coverage and two upstream deprecation warnings |
| Replay and transaction safety | Four concurrent deliveries accepted one copy. An unregistered service in a batch rolled back the other valid alert. A distinct firing updated the same active incident. A conflicting resolution delivery returned HTTP 409 |
| Ingress guards | Missing or invalid authorization, unreadable credential file, oversized payload, unknown schema, and production mode were rejected |
| Live Compose smoke | Applied migrations, seeded two registered services, and passed `make smoke`. All 100 paced requests to the fault fixture returned HTTP 500. Alertmanager delivery returned HTTP 202 |
| Elapsed time | Fault traffic started at 14:27:36 UTC. PostgreSQL recorded one `DETECTED` incident at 14:27:50.931 UTC. About 15 seconds in one run, measured from a whole-second traffic timestamp |
| API restart and monitoring resolution | After restart, PostgreSQL showed the same active incident, one timeline entry, one outbox entry, and two inbound deliveries. The first readiness probe hit the restart window and received an empty reply. A subsequent `make smoke` passed |

The M2 exit gate remains open. The protected incident read API, dashboard, SSE, outbox relay, and hosted CI on this revision are pending. No diagnosis, approval, or remediation ran.
