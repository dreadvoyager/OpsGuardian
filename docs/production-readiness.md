# Production readiness

OpsGuardian currently runs a local synthetic sandbox. Deployment to a real environment requires evidence for the gates below.

| Gate | Status and required evidence |
| --- | --- |
| Incident intake and operator view | Local alert authentication, persistence, replay, service-scoped reads, and dashboard tested. Before rollout, validate real service thresholds, telemetry freshness, RBAC, and load limits. |
| Diagnosis and patch safety | M3 pending. Verify bounded redacted evidence, isolated Codex execution, independent regression validation, and failure or abstention behavior. |
| Release and recovery | The local sandbox separates approver and controller credentials, pins the Docker image ID, and verifies recovery against Prometheus. Protected CI and release environments, build provenance, and separately approved rollback still require a witnessed external run. |
| Security and privacy | Verify production identity, tenant isolation, TLS, secret rotation, dependency provenance, artifact retention, and independent security and privacy reviews. |
| Reliability and operations | Validate service SLOs, alert routing, on-call ownership, observability retention, backup restores, capacity, cost limits, and disaster recovery drills. |
| Production authorization | Obtain an authorized cloud target, deployment ownership, and written change approval. Exercise the emergency stop and manual incident path in a staged pilot before approving real traffic. |

The current work keeps incident fixtures and the viewer local. The [milestone plan](../PLANS.md) tracks implementation and evidence for the remaining gates.
