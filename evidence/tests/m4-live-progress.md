# Live incident progress and local verification

Verified on 2026-12-04 in the local dashboard, using disposable PostgreSQL for test data.

| Check | Observed result |
| --- | --- |
| `make test-live` | Ruff style and syntax checks, baseline security, the Python coverage gate, and the Vite production build passed. Pytest reported 100 passes, zero skips, and 89.80% combined branch-aware coverage. |
| Verification feed | An authenticated reader observed the same endpoint used by the browser. The feed advanced from a running lint check through incremental Python test counts and finished at 100 passed. Tests verified authentication, bounded input, and rejection of unstructured output. |
| Incident status | PostgreSQL-backed tests exposed saved evidence capture and status-update timestamps. The list projects recovery status from the scoped recovery record. The incident detail renders stages from the saved incident, its evidence snapshot, and the recovery ledger. |
| Chrome checks | Ten targeted checks passed against the existing demo with `OPSGUARDIAN_ALL_TYPES=1`, `OPSGUARDIAN_VERIFY_DEMO=1`, `OPSGUARDIAN_HISTORY_DEMO=1`, and `OPSGUARDIAN_LIVE_CHECKS=1`. The browser rendered the recorded test names and the verified recovery of `INC006`. A controlled recovery event refreshed both a queue row and the selected progress view without navigation. The first run found two ambiguous investigation-text selectors that passed after scoping them to the evidence summary. |

`make test-live` uses [pytest’s reporting hooks](https://docs.pytest.org/en/stable/reference/reference.html#pytest.hookspec.pytest_runtest_logreport). The test runner publishes names, statuses, and counts to an atomic local file. The viewer API reads those results and the dashboard polls while its checks section is open. Browser checks run separately through Playwright. The report contains no raw terminal output.
