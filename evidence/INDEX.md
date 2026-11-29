# Engineering evidence index

Only observed results may be marked passing. Target values and planned artifacts are not evidence.

| Rubric | Artifact | Commit / run ID | Observed result | Limitations |
|---|---|---|---|---|
| Lifecycle | `GOALS.md`, `PLANS.md`, ADRs, `evidence/tests/m1-summary.md` | ENG-M0M1-001 | M0/M1 local gates passed | only M0/M1 in scope; hosted CI unverified |
| Codex | `AGENTS.md`, model decision log | ENG-M0M1-001 | lead-agent workflow and failures recorded | product runtime not built until M3 |
| Reasoning | `evidence/agent/model-decisions.csv` | ENG-M0M1-001 | model/effort rationale recorded | usage/cost unavailable; no effort comparison yet |
| Engineering | Compose, checkout, API, migration, CI | ENG-M0M1-001 | 16 tests and runtime smoke passed | no incident lifecycle/dashboard/cloud; no hash lock |
| Originality | `GOALS.md`, architecture baseline | ENG-M0M1-001 | concept traceability documented | benchmark planned M6; no impact claim |
