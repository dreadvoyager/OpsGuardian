# ADR 0002: M1 platform and deterministic checkout fixture

Status: accepted for M1  
Date: 2026-11-29

## Decision

Use Python 3.13, FastAPI, Pydantic, SQLAlchemy/Alembic, Prometheus client, Pytest, Ruff, and Docker Compose. Pin direct dependencies and container images; generate a fully resolved lock once dependencies are installed and verified.

The checkout behavior accepts an optional `discount_percent`. Healthy behavior treats absence as zero, preserves a valid explicit discount, and rejects invalid ranges. The fault fixture is enabled only by the explicit `CHECKOUT_FAULT_MODE=absent_discount` setting and deliberately attempts arithmetic on the absent value. It is synthetic and must never be enabled outside a demo/test profile.

Expose low-cardinality request counts/durations and build metadata. Exclude health and metrics endpoints from business SLIs. Log JSON metadata and exception type, never request bodies or arbitrary exception text.

## Consequences

- M1 proves real healthy/fault telemetry without prematurely implementing incident detection.
- The deliberate bug remains obvious in source; evaluation answer keys for later fixtures must be kept outside agent-readable workspaces.
- Direct pins are not a transitive lock. CI/release readiness requires a generated, reviewed lock artifact.
