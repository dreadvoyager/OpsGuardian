# M0/M1 architecture baseline

## M1 runtime

```text
synthetic client -> checkout FastAPI -> /metrics <- Prometheus
                         | JSON logs
control-plane FastAPI -> PostgreSQL (business state/migrations)
         |              -> Redis (future M2 transport)
```

M1 contains no model call and no external write. It establishes observable service behavior and durable schema prerequisites.

## Future trust flow

```text
untrusted webhooks -> verified ingress -> PostgreSQL + outbox -> worker
worker -> bounded/redacted evidence -> isolated agent (candidate only)
candidate -> trusted diff collector -> independent validator
validated hash -> human approval -> trusted publisher -> protected CI/release
verified deployment -> telemetry recovery gate -> resolve OR approved rollback
```

## Security invariants

- Agent workspace has no publisher, deploy, cloud, Docker socket, host-home, or live-data access.
- Service/repository/telemetry targets come from a trusted registry, not arbitrary request values.
- Raw bodies are signature-checked before parsing; unknown versions quarantine.
- Approval is one-use, expiring, and bound to immutable content and expected state.
- Missing, stale, insufficient, or wrong-version telemetry can never resolve an incident.
- Unknown external effects are reconciled before retry; exactly-once external execution is not claimed.

## M1 port map

| Component | Host port | Purpose |
|---|---:|---|
| checkout healthy | 8000 | primary synthetic service |
| checkout faulty profile | 8002 | M1-only fixture comparison |
| control plane API | 8080 | health/readiness foundation |
| Prometheus | 9090 | local telemetry inspection |

PostgreSQL and Redis remain on the internal Compose network by default.
