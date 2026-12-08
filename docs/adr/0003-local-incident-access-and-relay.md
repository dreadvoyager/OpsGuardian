# ADR 0003: Local incident viewer and outbox delivery

Status: accepted for the local M2 demo

The Compose dashboard and API share an origin on a loopback port. A dedicated HTTP Basic viewer credential grants read access to one configured sandbox service. The dashboard and incident API are disabled outside local and test profiles. This is a local substitute for the handover's authenticated session cookies and service-level user assignments. M4 owns the shared-environment identity, roles, and approval flow.

The dashboard reconnects with a PostgreSQL timeline cursor. It polls the API every five seconds when SSE is unavailable. The event stream scopes every query to the viewer's service and bounds each connection to 30 seconds. The current insertion path locks the service row, preserving visible cursor order within that service. Future writers must preserve that ordering.

The relay publishes committed outbox rows to Redis Streams using stable outbox IDs. It marks a row published after Redis acknowledges the write. A crash between the two operations can produce a duplicate stream entry. Consumers must deduplicate by event ID. The relay retries transient Redis failures up to five times and leaves exhausted rows in PostgreSQL for inspection.

The investigation consumer resolves each stream event against PostgreSQL and saves at most one initial snapshot per incident before acknowledging the event. It reclaims pending entries after 30 seconds. Existing snapshots keep their original payload and checksum. The read API shows the current incident-reference format and preserves the capture-time checksum separately. After lost stream history, a sandbox operator can rebuild missing snapshots in batches of 20 from durable detections without publishing anything to Redis. General queue replay and outbox alerting remain follow-up work.

## Incident history and audit

The dashboard groups incidents using their verified resolution or archival timestamp. Archival retains a duplicate historical record without recording a verified recovery. The active fingerprint constraint continues to permit only one open incident per fingerprint. A new recurrence can open after an earlier incident was resolved or archived. Timeline reads expose only the actor, timestamp, decision, and correlation ID from matching scoped audit rows. Imported records retain their original UUIDs and record a prior local reference in their timeline when the destination allocates a unique current reference.

Restored history and labeled examples do not enqueue remediation work. Existing audit records remain attached to the original incident UUIDs.
