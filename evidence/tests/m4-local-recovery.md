# M4 local manual recovery

- Run `ENG-M4-001` on 2026-12-03
- Base revision `1217a8b` with working-tree recovery updates
- Fresh local Compose project, disposable PostgreSQL, and Chrome

| Verification | Observed result |
| --- | --- |
| `make test` with disposable PostgreSQL | 98 passed with 89.40% combined branch-aware coverage. The integration tests rejected missing approval, mismatched image, expiration, duplicate consumption under concurrency, an incomplete recovery window, and unhealthy telemetry. Healthy and failed outcomes retained matching timeline, audit, and outbox records. |
| API credential tests | Unauthorized role combinations, equal approver/controller credentials, oversized requests, and invalid image IDs or state versions were rejected before any action reached the database. |
| Browser and rollout | `OPSGUARDIAN_DASHBOARD_PORT=28080 OPSGUARDIAN_CHECKOUT_PORT=28002 OPSGUARDIAN_BROWSER_CHANNEL=chrome OPSGUARDIAN_EXPECT_LOG_EVIDENCE=1 make e2e` passed six browser checks. A separate browser run with `OPSGUARDIAN_APPROVAL_DEMO=1` rejected a wrong credential and authorized the displayed image. An apply attempt before approval returned HTTP 409. The controller applied `INC002` on the local sandbox, and the Prometheus gate returned `verified` at 18:01:13 UTC. A separate browser run with `OPSGUARDIAN_VERIFY_DEMO=1` displayed `RESOLVED`, the verification status, and the final timeline event. The optional three-incident menu check was skipped. |

The checkout fault was visible in the browser 15.06 seconds after paced fault traffic began. `INC002` resolved 118.14 seconds after the incident opened, including 13.68 seconds from proposal to approval and 57.41 seconds after the controller observed the rollout. These measurements describe one local run. [Restore proof](m6-local-restore.md)
| Build checks | Ruff, frontend build, baseline security, offline migration SQL, architecture XML, and Compose validation passed. |

The first test pass identified an ambiguous PostgreSQL parameter in the state transition and an omitted log-export module in the trusted regression fixture. The final run used an explicitly bound `resolved_at` value and the committed checkout source tree in the fixture. The initial browser run encountered a separate telemetry alert before the 5xx test started. The revised test scopes setup and assertions to the error-rate rule and retains the telemetry alert.

The local controller uses a Docker image ID and a fixed stable configuration for a synthetic service. The same image can back both fixture profiles. Trusted source build provenance, a model-generated proposal, GitHub draft PR, protected release workflow, and actual rollback still need separate evidence. [Recovery boundary](../../docs/adr/0004-local-manual-recovery.md)
