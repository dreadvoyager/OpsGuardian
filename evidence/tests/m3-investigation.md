# M3 investigation and checkout patch policy

- Date: 2026-12-03
- Run ID: ENG-M3-001
- Fixture base revision: `e5efe1b`
- Runtime: local Compose, existing sandbox incidents, disposable PostgreSQL, Chrome via Playwright

| Check | Observed result |
| --- | --- |
| `make test` with disposable PostgreSQL | 64 passed, 93.62% combined coverage, two upstream deprecation warnings |
| Evidence scope and content | Investigation requires viewer credentials. A viewer scoped to another service received HTTP 404. The alert record was correlated through its audit delivery key. Alert annotations were excluded. A bounded Prometheus response provided a historical sample in the running demo |
| Missing or invalid metrics | Oversized, malformed, non-finite, ambiguous, redirected, and unavailable responses produced a missing metric result. The finding refused to make the incident eligible for patching |
| Static gate | Refused unrelated and traversal paths, binary data, credential-like text, oversized diffs, unpinned base names, and changes without a regression test |
| Independent trusted fixture | The same HTTP check failed at the Git base with the expected missing-discount HTTP 500. After applying the checked fixture diff in a fresh temporary tree, that check passed with a zero discount, a valid explicit discount, and rejection of an invalid discount |
| Browser and smoke | Existing incident opened in Chrome, showed source labels and missing deployment evidence, and remained patch-ineligible. The first browser test used a case-sensitive locator for a CSS-capitalized label. The corrected browser test and Compose smoke passed |
| Build and static checks | Frontend build, formatting, lint, Compose config, and repository baseline security passed |

The red/green fixture uses trusted test code and a separate local test process. It does not exercise agent-controlled code. The read-only investigation generates a bundle checksum on demand. Durable evidence snapshots, correlated logs, verified deployment provenance, and an isolated live runner remain pending. The installed CLI reports `codex-cli 0.171.0`; it was not invoked for inference.
