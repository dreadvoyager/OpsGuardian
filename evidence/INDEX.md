# Engineering evidence index

Only observed results may be marked passing. Target values and planned artifacts are not evidence.

| Rubric | Artifact | Commit / run ID | Observed result | Limitations |
|---|---|---|---|---|
| Lifecycle | `GOALS.md`, `PLANS.md`, ADRs, `evidence/tests/m1-summary.md` | ENG-M0M1-001 | M0/M1 local gates passed | later milestones planned |
| Codex | `AGENTS.md`, model decision log | ENG-M0M1-001 | lead-agent workflow and failures recorded | product runtime not built until M3 |
| Reasoning | `evidence/agent/model-decisions.csv` | ENG-M0M1-001 | model/effort rationale recorded | usage/cost unavailable; no effort comparison yet |
| Engineering | Compose, checkout, API, migration, CI | ENG-M0M1-001 | 16 tests and runtime smoke passed | no incident lifecycle/dashboard/cloud; no hash lock |
| Originality | `GOALS.md`, architecture baseline, [read benchmark](metrics/local-read-benchmark.md) | ENG-M0M1-001 / ENG-M5-001 | concept traceability documented; local API read workload measured | labeled detection and manual/assisted comparison remain open |

## Challenge lifecycle

| Required stage | Evidence available now | Evidence still needed |
|---|---|---|
| Understand | [Problem, scenario, and acceptance targets](../GOALS.md) | Add observed support for the problem from the checkout scenario |
| Plan | [Milestones, dependencies, and acceptance gates](../PLANS.md) | Record the actual challenge dates and milestone decisions |
| Build | [M1 foundation](tests/m1-summary.md), [M2 incident ingestion](tests/m2-ingress.md), [M2 live incident dashboard](tests/m2-dashboard.md), [M4 local manual recovery](../docs/adr/0004-local-manual-recovery.md) | Hosted publisher, live runner, and rollback integrations |
| Test | [M1 smoke](tests/m1-summary.md), [M2 replay, restart, and real alert](tests/m2-ingress.md), [M2 browser, scope, and relay recovery](tests/m2-dashboard.md), [Sandbox incident types](tests/m2-incident-types.md), [M3 investigation and fixture regression](tests/m3-investigation.md), [M3 IDs and saved snapshots](tests/m3-incident-references.md), [M3 live checkout log correlation](tests/m3-log-correlation.md), [M4 local approval and recovery](tests/m4-local-recovery.md), [Sandbox database restore](tests/m6-local-restore.md) | Capture the live model, protected release, and approved rollback runs |
| Review | [Trust boundaries and security baseline](../docs/threat-model.md), [Recovery design and trust boundaries](../docs/adr/0004-local-manual-recovery.md), [Incident queues and audit verification](tests/m4-incident-queues.md), [Live progress and verification](tests/m4-live-progress.md), [Audit export and replay verification](tests/m5-audit-and-replay.md) | Independent security and production release review |
| Document | [Setup and demo instructions](../README.md), [Demo walkthrough](../docs/demo.md), [Observed recovery postmortem](demo/postmortem.md), [Known limitations](../docs/known-limitations.md) | Cloud runbook for the approved target |
| Ship | [Fresh startup from local release archive](build/sandbox-release.md), [Public GitHub repository](https://github.com/dreadvoyager/OpsGuardian) | Publish the verified runnable package to an authorized public destination |
| Automate | [Passing hosted CI on `2c8234b`](https://github.com/dreadvoyager/OpsGuardian/actions/runs/46292928687), [historical failure at `make test` on `1217a8b`](https://github.com/dreadvoyager/OpsGuardian/actions/runs/47165291810) | Verify hosted CI on the final submitted revision. The updated suite passed locally. |

For the submission, link each stage to a commit, run, or artifact. Describe the Codex capabilities actually used and link the [model decision log](agent/model-decisions.csv). Pull-request review, scheduled tasks, and skills can be included when used.
