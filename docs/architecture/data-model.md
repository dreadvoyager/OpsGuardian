# Local PostgreSQL data model

This diagram documents the implemented schema through `0005_incident_archive`. The Alembic migrations define the full columns, keys, and indexes. [Migrations](../../apps/api/migrations/versions)

```mermaid
erDiagram
    SERVICES ||--o{ INCIDENTS : monitors
    SERVICES ||--o{ DEPLOYMENTS : owns
    SERVICES o|--o{ AUDIT_EVENTS : scopes
    SERVICES ||--o{ LOCAL_RECOVERIES : scopes
    INCIDENTS ||--o{ INCIDENT_EVENTS : records
    INCIDENTS ||--o| INCIDENT_INVESTIGATIONS : captures
    INCIDENTS ||--o| LOCAL_RECOVERIES : authorizes
    OUTBOX ||--o| INCIDENT_INVESTIGATIONS : triggers
    INCIDENTS o|..o{ OUTBOX : aggregates
    INCIDENTS o|..o{ AUDIT_EVENTS : identifies
    INBOUND_EVENTS o|..o{ AUDIT_EVENTS : references_delivery
```

Dotted lines describe application-level references. `outbox.aggregate_id` supports multiple event types. An audit entry can associate with an incident ID and a delivery key without a database foreign key to either.

| Invariant | Enforcement |
| --- | --- |
| One active incident per fingerprint | Partial unique index covering incidents without a resolution or archive timestamp |
| Stable incident references | Unique PostgreSQL sequence value rendered with an `INC` prefix |
| One saved initial investigation | Primary key on the incident and a unique foreign key to its committed outbox event |
| Ordered timeline | Unique incident and sequence pair. State changes write their timeline entry and outbox message in the same transaction |
| One in-flight local recovery per service | Partial unique index over recovery records in the deploying or verifying state |
| Durable delivery deduplication | Unique source and external event ID for inbound events |
