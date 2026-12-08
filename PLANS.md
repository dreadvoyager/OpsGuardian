# OpsGuardian implementation plan

- Last updated: 2026-12-03
- Owner: solo participant
- State legend: `complete`, `in_progress`, `planned`, `blocked`, `deferred`

## One-month challenge

Build individually and start the new project within the participant's one-month challenge window. The exact dates are pending confirmation. This replaces the handover's illustrative 24-hour team schedule.

| Relative week | Milestones | Lifecycle focus |
|---|---|---|
| 1 | M0–M2 | Understand the checkout failure, plan the vertical slice, establish telemetry and durable detection |
| 2 | M3 | Build evidence collection and bounded patch validation, then test the primary scenario and rejection paths |
| 3 | M4–M5 | Exercise approvals, recovery, and automated regression checks. Review the changes and record findings |
| 4 | M6–M7 | Ship a verified release, document reproduction, and capture automation results and submission evidence |

Testing, review, and documentation continue throughout the build. [Eight-stage evidence checklist](evidence/INDEX.md#challenge-lifecycle)

## Global invariants

- One real primary vertical slice stays runnable at each milestone.
- PostgreSQL is authoritative business state; Redis Streams is transport only.
- Every state change is allowlisted, version-checked, transactional with immutable timeline/outbox evidence.
- Model output never decides RBAC, signatures, hashes, thresholds, approvals, release, or recovery.
- No externally visible success is claimed before authoritative reconciliation.
- Each milestone exits only after its acceptance commands run and evidence is recorded.

## Milestones

### M0 — Define (`complete`)

Dependencies: none.

Deliverables:

- `AGENTS.md`, `GOALS.md`, `PLANS.md` with FR/AT traceability and safety boundaries.
- ADRs for architecture/trust boundaries and initial platform choices.
- Architecture and threat-model baselines; prerequisite inventory.
- Evidence index and model-decision log initialized with honest observed/unverified status.

Acceptance criteria:

- Primary scenario, P0 boundaries, non-goals, ownership unknowns, and approval gates are explicit.
- M1–M7 dependencies and deliverables map to OG tickets and relevant FR/AT identifiers.
- Installed prerequisite versions and unavailable prerequisites are recorded from actual commands.
- Repository contains no credentials or implied production authorization.

Verification: documentation/link checks, secret-pattern scan, repository inventory review.

### M1 — Foundation (`complete` locally and in hosted CI)

Tickets: OG-01, OG-02, OG-03 foundation, OG-04 schema foundation.  
Dependencies: M0 architecture and safety policy.

Deliverables:

- Pinned Python project configuration, Makefile, `.env.example`, `.gitignore`, README.
- Minimal FastAPI control plane with liveness/readiness and safe dependency reporting.
- Versioned initial Alembic migration for service/deployment/event/incident/outbox/audit foundations.
- Instrumented checkout FastAPI service with healthy and authorized deterministic absent-discount fault fixtures.
- Prometheus scrape/rule configuration, structured JSON logs, Compose services for API, checkout, PostgreSQL, Redis, and Prometheus.
- Unit/contract tests and baseline CI.

Acceptance criteria:

- Fresh environment can install dependencies and `make test` passes.
- Healthy missing-discount checkout returns 200 with zero discount; explicit valid discount is preserved; invalid input is rejected.
- Fault profile produces a real 5xx and sanitized structured exception log.
- `/metrics` exposes request count, duration, and build info with low-cardinality labels; health/metrics endpoints do not affect business counters.
- Compose config validates; services use healthchecks and pinned image versions (no `latest`).
- Initial migration upgrades/downgrades cleanly against the declared schema when integration dependencies are available.
- CI runs lint, tests, coverage, migration import/compile checks, and Compose config validation.

Evidence: `evidence/tests/m1-*`, `evidence/build/prerequisites.md`, `evidence/security/m1-baseline.md`.

### M2 — Detect and observe (`complete` locally)

Tickets: OG-04 remainder, OG-05, OG-07. Dependencies: M1 telemetry, schema, Compose.

Deliverables: signed/authenticated alert ingress, canonical event v1, transaction/outbox, dedup detector, incident state machine/API, SSE and minimal incident UI.

Acceptance: AT-01–04; actual fault creates exactly one persisted live incident within measured target; replay/restart does not duplicate it.

Implemented sandbox-only Alertmanager ingress, a registered-service check, atomic PostgreSQL incident, timeline, audit, and outbox writes, and an outbox relay to Redis Streams. The same-origin React dashboard uses a service-scoped read API and resumable SSE. The downstream Redis consumer and shared-environment identity follow with M3 and M4 respectively.

Verification: AT-01–04 have local evidence. One browser run showed a real checkout fault as exactly one incident about 16 seconds after fault traffic began. Concurrent replay, API restart, cross-service access restrictions, and SSE resume passed. Hosted CI on this revision is pending. [M2 ingress evidence](evidence/tests/m2-ingress.md) · [M2 dashboard evidence](evidence/tests/m2-dashboard.md)

Sandbox extension: the incident menu now includes error rate, latency, and telemetry loss. These scenarios exercise the detection and viewing path. The primary repair scenario remains the checkout 5xx regression. [Incident-type evidence](evidence/tests/m2-incident-types.md)

### M3 — Diagnose and patch (`in_progress`)

Tickets: OG-06, OG-08, OG-09. Dependencies: M2 incident/evidence contract.

Deliverables: bounded redaction/provenance evidence bundle, diagnosis schema, fixture runner, real Codex CLI adapter, external sandbox boundary, trusted diff collector and independent validator.

Acceptance: AT-05–08 and AT-19; real Codex primary-scenario diff; referential integrity; red/base-green/patch; forbidden changes and escape attempts blocked.

The scoped investigation view uses fixed historical Prometheus queries and a rule-based finding that abstains from patching. Incidents have a database-allocated `INC001` style reference. A Redis consumer uses the authoritative outbox to save one initial investigation snapshot per detection. For the high-5xx fixture, the optional OpenTelemetry and Loki stack adds a sanitized error observation matching the sandbox service and the 20-second incident window. Static policy checks cover the checkout handler and a new regression test, and a trusted fixture demonstrates red on the Git base and green after applying the checked diff. Verified deployment provenance and the live isolated runner remain open.

[Log correlation acceptance evidence](evidence/tests/m3-log-correlation.md) covers the producer, trust-boundary checks, saved snapshot, and dashboard on a separate sandbox stack.

### M4 — Review and recover (`in_progress`)

Tickets: OG-10–12. Dependencies: M3 validated immutable proposal.

Deliverables: service-scoped RBAC, hash/version/expiry-bound approvals, idempotent trusted draft-PR publisher, protected CI/release callbacks, verifier, rollback request.

Acceptance: AT-09–15 and AT-17; one PR per logical approval, stale/unauthorized actions blocked, healthy exact artifact resolves, unhealthy/missing data does not, approved rollback verifies.

The local manual remediation path has a durable approval ledger, distinct sandbox roles, a one-time exact-image grant, and an independently checked recovery window. A real sandbox checkout alert reached verified recovery. GitHub publication, protected release credentials, and an operational rollback path remain gated. [Local recovery design](docs/adr/0004-local-manual-recovery.md) · [Verification](evidence/tests/m4-local-recovery.md)

The local dashboard now has separate open and closed incident queues and a service-scoped audit timeline. Local demo consolidation preserved the underlying incident and evidence records. [Queue and audit verification](evidence/tests/m4-incident-queues.md)

The dashboard shows live incident progress across detection, investigation, approval, remediation, and resolution. The local verification panel displays measured check and test progress from `make test-live`. [Progress and verification evidence](evidence/tests/m4-live-progress.md)

### M5 — Hardening (`in_progress`)

Ticket: OG-13. Dependencies: M2–M4 full local slice.

Deliverables: adversarial, restart, resilience, load and security suites; rate/budget limits; degraded-state UX/runbooks.

Acceptance: AT-16, AT-19, core coverage target, no blocking security finding, bounded retries and visible manual fallbacks.

The dashboard downloads a service-scoped audit export with bounded timeline pages, the saved investigation, and an integrity checksum. The operator can preview and rebuild missing investigation snapshots from committed detections in batches of 20. Tests exercise cross-service rejection and concurrent rebuilds. General queue replay, operational alerting, and runner escape testing remain open. [Audit and replay verification](evidence/tests/m5-audit-and-replay.md)

### M6 — Deploy and benchmark (`planned`)

Tickets: OG-14, OG-15. Dependencies: stable M5 slice and explicit cloud/GitHub/budget authorization.

Deliverables: reviewed Terraform sandbox, immutable deployment, restore smoke, labeled fixture benchmark, observed metrics/costs.

Acceptance: AT-18, AT-20, AT-21. If authorization or capability is missing, mark blocked/unverified; never bypass it.

A local dump and restore reproduced the resolved incident, recovery status, timeline, and schema in an isolated PostgreSQL instance. One run recorded time to detection and recovery. The broader fixture benchmark and cloud acceptance still require their own runs. [Restore evidence](evidence/tests/m6-local-restore.md)

`make benchmark` now measures authenticated list and detail reads. The five-minute local workload used 10 concurrent viewers, recorded 5,961 successful requests, and met the 300 ms p95 target on both endpoints. The labeled failure study remains unverified. [Local read benchmark](evidence/metrics/local-read-benchmark.md)

### M7 — Demo and handover (`in_progress`)

Dependencies: M6 or an honestly disclosed local-only result.

Deliverables: rehearsed reset-to-recovery demo, labeled fallback recording/artifacts, postmortem, runbooks, known limitations, and the final challenge submission.

Acceptance: primary path reproduced from reset. Verify the public GitHub repository contains source, commit history, `AGENTS.md`, and tests, with confidential employer code, customer data, and credentials excluded. Submit a Codex evidence pack covering all eight stages, capabilities, and models used, plus a verified live project URL or runnable release with setup instructions tested from a fresh checkout.

The runnable local archive passed setup from a fresh extraction and the working local dashboard shows the resolved checkout incident. The GitHub repository is public. Final CI evidence and publication of the updated local archive remain pending. [Local release evidence](evidence/build/sandbox-release.md)

## Dependency chain

`M0 -> M1 -> M2 -> M3 -> M4 -> M5 -> M6 -> M7`

The solo participant owns integration and migrations. Dashboard work follows the M2 API contract. Review security throughout the build.

## Requirement traceability

| Capability | Milestone | Requirements | Acceptance tests |
|---|---|---|---|
| Service registration/foundation | M1–M2 | FR-01, FR-02 | AT-01, AT-02 |
| Detect/deduplicate/live view | M2 | FR-03, FR-04, FR-12 | AT-02–04, AT-15 |
| Evidence/diagnosis | M3 | FR-05, FR-06, FR-13 | AT-05, AT-06, AT-16 |
| Patch/validation | M3 | FR-07 | AT-07, AT-08, AT-19 |
| Approval/PR/release | M4 | FR-08, FR-09, FR-14 | AT-09–11, AT-17 |
| Verify/rollback | M4 | FR-10, FR-11 | AT-12–14 |
| Hardening/degraded modes | M5 | FR-13, FR-14 | AT-16, AT-17, AT-19 |
| Benchmark/deployment | M6 | section 4/14 | AT-18, AT-20, AT-21 |

## Open decisions and blockers

| Item | Default | Status / gate |
|---|---|---|
| Challenge window | one month, individual build | confirm the participant's actual start and submission dates |
| Cloud/region/budget | Azure sandbox | unconfirmed; blocks M6 apply |
| GitHub target/protections | separate project-owned repo | unconfirmed; blocks real M4 publisher/release |
| Runtime model/auth/pricing | installed Codex CLI, eligible model TBD | CLI version observed; live M3 run requires scoped auth/isolation approval |
| Identity provider | OIDC preferred | unavailable now; seeded sandbox identities may be used only with clear labels |
| Data retention owner | 7/30/90-day proposed policy | unconfirmed; blocks production readiness, not local synthetic build |

## Change log

- 2026-11-29: initialized M0/M1 plan from handover v1.0; no implementation results claimed yet.
- 2026-11-29: M0 documentation/security baseline completed. M1 lint, tests, coverage,
  migration SQL generation, Compose validation, security scan, real Compose health smoke,
  PostgreSQL migration round trip, healthy checkout, fault 5xx metric, structured log, and
  Prometheus firing alert verified. Hosted GitHub CI and transitive hash lock remain explicit gaps.
- 2026-11-30: aligned the schedule and submission gates with the solo one-month challenge. M1 hosted CI passed on `2c8234b`.
