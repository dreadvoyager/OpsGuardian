# M3 checkout log correlation

- Run `ENG-M3-003` on 2026-12-03
- Base commit `b52c548d568c4be18239f046c7212c2482ce4253` with working-tree changes for incident references and investigation snapshots
- Local Docker Compose, disposable PostgreSQL, and Chrome

| Verification | Observed result |
| --- | --- |
| Backend and PostgreSQL | `make test` with `M2_TEST_DATABASE_URL` on a disposable loopback database passed 92 tests with 89.68% combined branch-aware coverage. |
| Negative input and access paths | Tests rejected other services and environments, timestamps outside the incident window, unknown content, oversized responses, redirects, and disabled or unsafe export settings. An unavailable Loki returned no evidence. A delayed collector left the checkout response available. |
| Synthetic checkout to browser | `OPSGUARDIAN_DASHBOARD_PORT=18080 OPSGUARDIAN_CHECKOUT_PORT=18002 OPSGUARDIAN_EXPECT_LOG_EVIDENCE=1 OPSGUARDIAN_BROWSER_CHANNEL=chrome make e2e` passed six checks. The dashboard showed a saved Loki TypeError for the new `INC001` and verified deployment remained missing. One all-types check was skipped because the separate test stack only had the error incident. |
| Log store restart | `docker compose ... up -d --wait loki otel-collector` reported Loki healthy after recreating it. A PostgreSQL read found `INC001` still had its saved Loki observation and `patch_eligible=false`. API, checkout, and Prometheus reported ready. |
| Static and startup checks | Ruff, frontend build, baseline security, offline migration SQL, SVG parsing, and all three Compose configuration renders passed. Loki and Collector configuration validation passed after correcting the Collector retry settings. |

The Collector initially rejected a retry deadline shorter than its default maximum retry interval. Setting the interval to five seconds passed configuration validation. Loki returned HTTP 503 while warming up, then reported HTTP 200. The Compose overlay now waits for Loki readiness before starting the Collector.

Correlation uses the configured checkout fixture and the 20 seconds before detection. The sandbox exports an allowlisted error type, route, and timestamp. The saved evidence contains a fixed summary and source reference. The pipeline uses the [Loki OTLP endpoint](https://grafana.com/docs/loki/latest/send-data/otel/) and the [bounded Loki query API](https://grafana.com/docs/loki/latest/reference/loki-http-api/#query-logs-within-a-range-of-time).

The log transport is best-effort and local. A missing log stays marked missing, and an existing snapshot retains its capture-time content. Verified deployment provenance, live isolated patch proposals, approval, and recovery remain unverified.
