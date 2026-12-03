# ADR 0003: Local incident viewer and outbox delivery

Status: accepted for the local M2 demo

The Compose dashboard and API share an origin on a loopback port. A dedicated HTTP Basic viewer credential grants read access to one configured sandbox service. The dashboard and incident API are disabled outside local and test profiles. This is a local substitute for the handover's authenticated session cookies and service-level user assignments. M4 owns the shared-environment identity, roles, and approval flow.

The dashboard reconnects with a PostgreSQL timeline cursor. It polls the API every five seconds when SSE is unavailable. The event stream scopes every query to the viewer's service and bounds each connection to 30 seconds. The current insertion path locks the service row, preserving visible cursor order within that service. Future writers must preserve that ordering.

The relay publishes committed outbox rows to Redis Streams using stable outbox IDs. It marks a row published after Redis acknowledges the write. A crash between the two operations can produce a duplicate stream entry. Consumers must deduplicate by event ID. The relay retries transient Redis failures up to five times and leaves exhausted rows in PostgreSQL for inspection. The consumer group, recovery tools, and operational alerting follow with the downstream worker.
