# Sandbox PostgreSQL restore verification

Verified on 2026-12-03 during `ENG-M4-001`. The source was the local `opsguardian-release-demo` project. The destination was a disposable `postgres:17.6-alpine3.22` container started with `--network none` and a new database named `opsguardian_restore`.

The test streamed `pg_dump --no-owner --no-privileges` from the sandbox to `psql -v ON_ERROR_STOP=1` in the isolated container. It then queried the migration revision, incident, recovery record, and timeline. The backup stream stayed local and the temporary database container exited after verification.

| Restored item | Observed value |
| --- | --- |
| Alembic revision | `0004_local_recovery` |
| Checkout incident | `INC002` |
| Incident state and recovery status | `RESOLVED`, `verified` |
| Time from recorded detection to resolution | 118.14 seconds |
| Time from the observed rollout to resolution | 57.41 seconds |
| Ordered incident events | `incident.detected`, `recovery.investigate`, `recovery.propose`, `recovery.approve`, `recovery.begin`, `recovery.observe`, `recovery.verify` |

This test covers restoring the local synthetic database into a separate database. Cloud backups, restoration times under load, and data retention remain open.
