# OpsGuardian local sandbox release

On 2026-12-03, `OpsGuardian-sandbox.tar.gz` was extracted into a fresh directory. `make demo-up` built the repository in a separate local Compose project, generated new sandbox credentials, and applied the full migration chain through `0004_local_recovery`. The API reported ready, PostgreSQL held the two registered synthetic services, and the fault fixture returned HTTP 500 for the documented checkout request. The package verification environment was stopped after the run.

The separate recovery demo observed an error alert, saved source evidence, durable approval, image rollout, and the complete recovery gate. The published GitHub repository was independently confirmed public. Its last hosted workflow for `1217a8b` failed at `make test`. The corrected local revision passed 98 backend tests and eight browser checks. [Recovery evidence](../tests/m4-local-recovery.md) · [Published workflow](https://github.com/dreadvoyager/OpsGuardian/actions/runs/47165291810)

The archive contains source, Compose configuration, and the evidence pack. Its setup creates deployment-local passwords. Git-history-backed tests should run in a Git checkout. The delivery is a local source release. The hosted deployment, live patch runner, and protected release and rollback acceptance runs remain open. [Run instructions](../../docs/demo.md)

The refreshed source archive includes migration `0005_incident_archive` and the optional history examples. That migration was tested in disposable PostgreSQL and applied to the verified dashboard on port 8080. [Queue and audit verification](../tests/m4-incident-queues.md)

The 2026-12-09 local package adds the audit download, snapshot replay, and read benchmark. A fresh extraction passed script syntax, command discovery, and Compose configuration checks. The existing sandbox was rebuilt with the new code and passed smoke, readiness, and Chrome checks. [Audit and replay verification](../tests/m5-audit-and-replay.md)
