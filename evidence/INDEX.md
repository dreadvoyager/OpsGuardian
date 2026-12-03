# Engineering evidence index

Only observed results may be marked passing. Target values and planned artifacts are not evidence.

| Rubric | Artifact | Commit / run ID | Observed result | Limitations |
|---|---|---|---|---|
| Lifecycle | `GOALS.md`, `PLANS.md`, ADRs, `evidence/tests/m1-summary.md` | ENG-M0M1-001 | M0/M1 local gates passed | later milestones planned |
| Codex | `AGENTS.md`, model decision log | ENG-M0M1-001 | lead-agent workflow and failures recorded | product runtime not built until M3 |
| Reasoning | `evidence/agent/model-decisions.csv` | ENG-M0M1-001 | model/effort rationale recorded | usage/cost unavailable; no effort comparison yet |
| Engineering | Compose, checkout, API, migration, CI | ENG-M0M1-001 | 16 tests and runtime smoke passed | no incident lifecycle/dashboard/cloud; no hash lock |
| Originality | `GOALS.md`, architecture baseline | ENG-M0M1-001 | concept traceability documented | benchmark planned M6; no impact claim |

## Challenge lifecycle

| Required stage | Evidence available now | Evidence still needed |
|---|---|---|
| Understand | [Problem, scenario, and acceptance targets](../GOALS.md) | Add observed support for the problem from the checkout scenario |
| Plan | [Milestones, dependencies, and acceptance gates](../PLANS.md) | Record the actual challenge dates and milestone decisions |
| Build | [M1 foundation](tests/m1-summary.md), [M2 incident ingestion](tests/m2-ingress.md), [M2 live incident dashboard](tests/m2-dashboard.md) | Link the remaining implementation commits and demonstrate the primary workflow |
| Test | [M1 smoke](tests/m1-summary.md), [M2 replay, restart, and real alert](tests/m2-ingress.md), [M2 browser, scope, and relay recovery](tests/m2-dashboard.md), [Sandbox incident types](tests/m2-incident-types.md), [M3 investigation and fixture regression](tests/m3-investigation.md), [M3 IDs and saved snapshots](tests/m3-incident-references.md), [M3 live checkout log correlation](tests/m3-log-correlation.md) | Capture live runner, full-loop, and recovery results |
| Review | [Trust boundaries and security baseline](../docs/threat-model.md) | Record actual review findings, decisions, and resulting changes |
| Document | [Setup and demo instructions](../README.md) | Verify final instructions from a fresh checkout |
| Ship | [Local Compose setup](../README.md#run-the-local-stack) | Verify public repository access and a live URL or tagged runnable release |
| Automate | [Passing hosted CI on `2c8234b`](https://github.com/dreadvoyager/OpsGuardian/actions/runs/46292928687) | Record final workflow results on the submitted revision |

For the submission, link each stage to a commit, run, or artifact. Describe the Codex capabilities actually used and link the [model decision log](agent/model-decisions.csv). Pull-request review, scheduled tasks, and skills can be included when used.
