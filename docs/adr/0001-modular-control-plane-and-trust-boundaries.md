# ADR 0001: Modular control plane and separated authority

Status: accepted for P0 foundation  
Date: 2026-11-29

## Context

OpsGuardian must correlate telemetry, generate a candidate repair, and verify recovery without allowing model output to mutate a repository or production environment directly. The hackathon path favors a small runnable system, while durable incidents, approvals, and replay require transactional state.

## Decision

Use a Python/FastAPI modular control plane and a separate worker, with PostgreSQL as business truth and Redis Streams as retryable transport. Keep the runtime agent, independent validator, trusted publisher, and release controller as separate trust domains. Deterministic code owns authentication, authorization, signatures, hashes, state transitions, patch policy, approval consumption, release reconciliation, and recovery gates.

The M1 repository is a monorepo for delivery speed, but runtime patch paths are restricted to the checkout target and copied into isolated workspaces. A separate target repository remains the safer M4 deployment design and must be confirmed before real publishing.

## Consequences

- Duplicate transport delivery is expected; consumers and external operations require durable idempotency.
- No agent-reported test, PR, CI, deployment, or health status is authoritative.
- PostgreSQL/Redis increase local prerequisites but expose the real failure boundaries early.
- Monorepo enforcement needs allowlists and trusted-test separation; it is not equivalent to repository isolation.

## Rejected alternatives

- Agent with repository/deploy credentials: violates separation of authority.
- In-memory state/queue: cannot satisfy restart, replay, approval, or audit requirements.
- Many microservices at M1: adds operational surface without improving the primary slice.
