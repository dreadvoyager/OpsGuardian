# Audit export and investigation replay

Verified on 2026-12-09 local time. The base revision was `9cc0b37` with local changes. The tests used a disposable PostgreSQL database. The existing port 8080 sandbox and its incident history were retained.

| Command or check | Observed result |
| --- | --- |
| `make test-live` with `M2_TEST_DATABASE_URL` | 101 passed, 88.50% branch-aware coverage. The PostgreSQL test checked service scope, rejected a non-detection event, and proved that two concurrent attempts saved exactly one snapshot. It verified the audit checksum, timeline cutoff, preserved evidence, and rejection of an inaccessible incident. |
| Chrome | Ten dashboard checks passed, including downloading the verified recovery’s audit JSON with its incident reference in the filename. |
| Local operation | Preview and apply both reported zero missing snapshots in the existing demo. The apply path’s nonempty batch and concurrent insert behavior were verified in disposable PostgreSQL. |
| Startup and checks | Docker Desktop started, the API and investigation worker were rebuilt, `make smoke` passed, and `/health/ready` reported the database ready. Ruff, the frontend build, baseline security, and Compose configuration checks passed. |

The first concurrency run exposed PostgreSQL’s secondary unique constraint on the same detection. The corrected insert handles both uniqueness constraints, permits one winner, and rejects an outbox ID associated with a different incident. The initial startup command was interrupted by a concurrent edit to its shell script. The final source passed `sh -n` and the local stack passed readiness and smoke checks after rebuilding.

The export’s SHA-256 is a reproducible payload checksum. The timeline cutoff can be carried across pages with `through`; incident metadata and saved evidence are read when each page is requested. Rebuilding evidence does not open PRs, consume approvals, change incident states, or release artifacts.
