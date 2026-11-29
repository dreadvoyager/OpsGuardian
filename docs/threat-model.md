# Threat model baseline

Scope: synthetic sandbox MVP. Production certification is explicitly out of scope.

| Threat | Control | Planned verification |
|---|---|---|
| Forged/replayed webhook | raw-body HMAC/auth, size limit, unique inbound key | M2 signature/replay tests |
| Prompt injection | sanitize/delimit evidence; fixed policy; no external authority | M3 hostile fixture |
| Agent escape/secrets | ephemeral non-root outer sandbox, minimal egress, no host/socket/secrets | M3 forbidden path/network tests |
| Unsafe patch | allowlist, deny sensitive paths, bounds, secret scan, independent red/green | M3 adversarial patch tests |
| Approval replay/race | expiry + exact hash/SHA/version + one-use CAS | M4 concurrency tests |
| Unauthorized release | separate identity and protected environment, immutable digest | M4 negative workflow evidence |
| IDOR/data leak | service-scoped RBAC/SSE and redacted artifacts | M4 cross-service tests |
| SSRF/command injection | registry allowlists and argv execution | M2/M3 payload tests |
| Resource exhaustion | body/context/output/job limits and backpressure | M5 load/retry tests |
| False resolution | version + fresh metrics + traffic + continuous window | M4 verifier negatives |
| Audit tampering | append-only app permissions and hashed exports | M4 DB/API tests |

Residual M0/M1 risks: dependency supply-chain verification and container scanning are not yet executed; the local Docker daemon is a developer prerequisite, not an agent runtime boundary; authentication is not implemented in M1; the explicit fault fixture must remain sandbox-only.
