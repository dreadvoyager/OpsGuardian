# OpsGuardian goals

- Status: active build contract
- Source of truth: the separately supplied project handover (`handover.md`, v1.0, 2026-11-29)
- Deployment scope: project-owned synthetic sandbox only

## Product outcome

Deliver a reproducible, auditable incident lifecycle for one checkout regression:

`detect -> investigate -> diagnose -> propose -> independently validate -> approve -> publish PR -> protected release -> verify -> resolve or separately approve rollback`

The runtime coding agent can inspect a sanitized immutable source snapshot and propose a patch. It cannot publish, merge, deploy, access production, or override deterministic policy.

## P0 success gates

1. A deliberately faulty checkout release emits real structured logs and Prometheus metrics under deterministic traffic.
2. Sustained high 5xx telemetry creates exactly one durable incident per canonical fingerprint, including after duplicate delivery/restart.
3. A bounded evidence bundle has provenance, hashes, redaction, completeness, and missing-data flags.
4. A structured diagnosis references existing evidence IDs; unsupported or uncertain conclusions safely escalate.
5. A real Codex run in an externally isolated workspace produces only a candidate diff and regression test tied to an immutable base SHA.
6. A separate validator proves candidate regression red-on-base/green-on-patch, runs trusted tests, and rejects forbidden paths/content.
7. Review approval binds actor, action, base SHA, patch hash, state version, and expiry. Trusted publishing creates at most one draft PR.
8. Protected CI/review/release controls deploy an immutable artifact only after distinct authorization.
9. Resolution requires expected version, fresh telemetry, sufficient traffic, and a continuous healthy window. Missing data is never healthy.
10. Failed recovery offers a separately approved known-good rollback and preserves the complete audit trail.

## Target measures (not yet observed)

| Measure | P0 target | Evidence |
|---|---:|---|
| Demo MTTD | <= 30 s | timestamped run CSV + telemetry |
| Usable diagnosis | <= 120 s | validated diagnosis record |
| Demo MTTR | <= 10 min | incident timeline; approval wait separated |
| Detection precision/recall | >= 90% on labeled fixtures | fixture evaluation report |
| Evidence reference integrity | 100% | automated validator |
| Primary patch outcome | red on base, green on patch | independent logs |
| Core backend line coverage | >= 80% | coverage report |
| Unauthorized releases | 0 in adversarial suite | security report |
| Duplicate logical effects | 0 in replay tests | integration report |
| Recovery false positives | 0 in missing/wrong/unhealthy cases | verifier tests |

Targets are hypotheses until measured. Small samples must be reported as individual runs, not generalized claims.

## Current milestone objective

M0 and M1 established the starting point:

- M0: repository policy, traceable plan, architecture/trust decisions, prerequisite inventory, threat baseline, evidence templates.
- M1: fresh-checkout foundation with control-plane and checkout health endpoints, initial database migration, healthy/fault fixtures, structured logs, Prometheus metrics, Compose topology, baseline CI, and verified tests.

M2 is complete locally. It persists authenticated sandbox alerts as durable incidents and exposes a service-scoped read API and live dashboard. M3 includes correlated telemetry, static patch checks, and a trusted red-to-green regression fixture. M4 includes the sandbox manual approval and recovery path. Live isolated patch generation, full source provenance, protected publication, and executed rollback remain open.

## Non-goals

- Unrestricted or automatic deployment, destructive migrations, real production access, real customer data, generalized security remediation, arbitrary repositories, or replacing human incident owners.
- Polished dashboard, multi-tenancy, Kubernetes, learned anomaly detection, and third-party incident integrations before the primary P0 path works.

## Definition of complete MVP

All P0 FR/AT items in the handover have passing evidence or explicit unresolved status. Any unresolved P0 item means the MVP is incomplete. Cloud hosting alone, a diagnosis, a generated patch, or a simulated dashboard is not completion.
