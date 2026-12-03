# Dashboard consolidation and incident audit

Verified on 2026-12-03 against the dashboard on port 8080. The three original databases were backed up and their dumps listed successfully before migration `0005_incident_archive` ran.

| Check | Observed result |
| --- | --- |
| Consolidated incident history | Port 8080 retained `INC001` through `INC003`. Four records from the other local demos kept their UUIDs, timelines, and evidence snapshots. The earlier verified recovery is now `INC006`. Three imported records were archived as duplicate active alerts. The original reference appears on each import or archive event. |
| Additional data | `make demo-history` added six labeled archived examples. A second run added zero rows. The resulting dashboard had 3 open and 10 closed incidents, including one verified recovery. |
| Audit checks | Compared the imported audit records, timeline entries, saved investigation payloads, and recovery status with the source databases before stopping the duplicate servers. The alternate dashboard ports no longer accepted connections. |
| Backend checks | `make test` with disposable PostgreSQL passed 98 tests with 89.46% combined coverage. It verified the open and closed API filters, actor and decision fields, and a recurrence after archiving. Ruff, baseline security, and the Vite build passed. |
| Browser checks | Eight Chrome checks passed with `OPSGUARDIAN_ALL_TYPES=1`, `OPSGUARDIAN_VERIFY_DEMO=1`, and `OPSGUARDIAN_HISTORY_DEMO=1`. They covered both queues, exact-reference search across queues, recovery history, and expanded audit details. The initial run found two selectors that matched repeated actor labels. Scoping those assertions to their investigation panel and timeline entry passed. |

Archive and fixture labels distinguish historical records from a release that passed health verification. The import and additional examples are local synthetic data. The source containers were stopped and their volumes were retained.
