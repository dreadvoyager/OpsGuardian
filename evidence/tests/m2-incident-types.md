# Sandbox incident types and dashboard navigation

- Date: 2026-12-03
- Run ID: ENG-M2-003
- Base commit: `59e5565`, with the dashboard interaction changes present in the working tree

| Check | Observed result |
| --- | --- |
| `promtool test rules /rules/rules.test.yml` in the pinned Prometheus image | Passed for slow successes, a recently healthy target losing telemetry, and an intentionally unstarted fixture |
| `make test` with disposable PostgreSQL | 42 passed with 92.12% combined coverage. Integration tests verified distinct incident records, same-rule replay, scoped server-side filtering, and invalid rule/environment rejection |
| Local Compose demo | The existing checkout failure stayed in the dashboard. Twenty-four slow checkout requests returned HTTP 200. Briefly stopping and restarting the fault fixture added a telemetry incident. PostgreSQL showed one `DETECTED` incident per type |
| Chrome Playwright | Both the interaction test and the all-types menu test passed. Selecting a type returned exactly its incident. The all-incidents view showed three |
| Frontend build, lint, baseline security, and smoke | Passed |

These observations cover the local demo. The loss-of-telemetry rule detects failure of a previously responding synthetic scrape target. It does not establish customer impact.
