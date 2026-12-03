# M2 dashboard and relay verification

- Date: 2026-12-03
- Run ID: ENG-M2-002
- Base commit: `bcff288`
- Environment: local Compose on macOS arm64, PostgreSQL 17.6, Redis 8.2.1, Prometheus 3.5.0, Alertmanager 0.28.1, installed Chrome via Playwright, synthetic checkout fixtures

| Check | Observed result |
| --- | --- |
| `make lint`, `make security`, Compose config, and offline Alembic migration SQL | Passed |
| `make test` with `M2_TEST_DATABASE_URL` pointing to a disposable loopback database | 40 passed, 92.28% combined coverage, two upstream deprecation warnings |
| `npm --prefix apps/web run build` | The React and Tailwind production build passed |
| `OPSGUARDIAN_BROWSER_CHANNEL=chrome make e2e` | One scenario passed. The authenticated browser opened to an empty list, 100 paced synthetic requests returned HTTP 500, and the open page displayed exactly one incident and its timeline without a reload |
| Fault-to-browser elapsed time | 16.128 seconds from the start of the paced requests in one run. This is whole-path timing, including detection, rather than an SSE latency percentile |
| Authorization and reconnect | The backend test rejected missing and incorrect viewer credentials and production access. Another service scope received no incident details or events. `Last-Event-ID` replay returned the later event only |
| Relay with Redis available | PostgreSQL showed one committed incident, one timeline entry, and one published outbox entry. Redis contained the corresponding `incident.detected` event with its stable outbox ID |
| Relay during a brief Redis outage | An authenticated synthetic delivery returned HTTP 202 while Redis was stopped. The outbox row remained pending with one attempt. After restart, PostgreSQL showed one incident with two occurrences and two published rows. Redis showed two stream entries |
| Responsive browser smoke | Captured the dashboard at 1200 px and 390 px and checked for horizontal overflow at 390 px |

These checks cover the local M2 exit gate. The dashboard uses a local, read-only service credential as described in [ADR 0003](../../docs/adr/0003-local-incident-access-and-relay.md). Hosted CI, shared-environment identity, downstream Redis consumption, long-run performance, and remediation remain pending.

## Dashboard interaction follow-up

The production frontend build and the targeted Chrome Playwright test passed on the rebuilt local stack. The test delayed real API responses to verify both loaders, filtered the loaded incident page and cleared the filter, expanded and collapsed a timeline event, and confirmed manual refresh kept the incident visible while the request was pending.

The workspace redesign passed four targeted Chrome Playwright checks on the running demo. Coverage included the desktop navigation, the keyboard-operated mobile menu at 390 px, reduced motion, all three incident filters, timeline and refresh interactions, and the short animation on a matching live incident row. Desktop and mobile screenshots were visually inspected.
