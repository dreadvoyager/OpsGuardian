# M3 incident references and saved investigations

- Date: 2026-12-03
- Run ID: ENG-M3-002
- Base commit: `b52c548`
- Environment: local Compose and disposable PostgreSQL

| Check | Observed result |
| --- | --- |
| Existing demo upgrade | Alembic upgraded from `0002_incidents` to `0003_references`. The same three incident UUIDs received sequence numbers 1, 2, and 3. |
| Backend tests with disposable PostgreSQL | 73 passed, 90.22% combined branch-aware coverage. The integration test verified a stable sequence number under concurrent replay, distinct references, scoped reads, and idempotent snapshot writes. The first attempt reached the disposable database before it was ready. The suite passed after its readiness check. |
| Worker against retained Redis events | Three existing detections produced three saved snapshots. The consumer group reported zero lag and no pending entries after processing the retained events. |
| Chrome and smoke | Three browser checks passed against the rebuilt stack. Search found the incident by its lowercase typed reference, the details showed the uppercase reference, and the investigation returned the same reference with its saved capture checksum. Compose smoke passed. |
| Static checks | Frontend build, Ruff, Compose config, offline migration SQL, README references, SVG validation, and baseline security passed. |

References use `INC` followed by a database sequence padded to at least three digits. Gaps are valid, UUIDs remain usable, and retry/update events reuse the same incident reference. Saved investigations retain their capture-time checksum when a read response projects the current reference format. Correlated logs, verified deployments, and the isolated live runner remain pending.
