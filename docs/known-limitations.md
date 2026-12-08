# Local sandbox acceptance status

The checkout demo verifies a real failure, evidence capture, human approval, application of a known-good sandbox profile, and recovery from fresh metrics. Its audit timeline is downloadable. [Local recovery run](../evidence/tests/m4-local-recovery.md) · [Audit and replay checks](../evidence/tests/m5-audit-and-replay.md)

| Remaining handover gate | Dependency |
| --- | --- |
| Verified deployment provenance and live patch generation | Approved runtime model credentials and an outer sandbox with verified file and network restrictions. Existing patch tests use a trusted regression fixture. |
| Draft PR and protected deployment | A project-owned target repository with scoped publisher access, protected checks, and a separately approved deployment environment. |
| Executed rollback | A registered, independently verified previous artifact and a separately approved target for rollback and health verification. |
| Hosted demo URL | Explicit provider, account, region, budget, and deployment authorization. The current server binds to loopback. |
| Full resilience and benchmark evidence | Run the labeled detection fixtures and the manual/assisted comparison. Exercise external integration outages and runner isolation in the approved sandbox. |
| Production readiness | Shared sign-in and service-role management, deployment provenance, dependency scanning, capacity/SLO testing, and independent security review. |

[Milestone and acceptance mapping](../PLANS.md) · [Production readiness](production-readiness.md)
