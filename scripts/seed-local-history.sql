-- Opt-in archived examples for the synthetic sandbox. These rows never attest to a recovery.
BEGIN;
SELECT id FROM services WHERE name = 'checkout-demo-fault' AND environment = 'sandbox' FOR UPDATE;

WITH examples(label, rule_id, severity, days, duration) AS (
    VALUES ('Intermittent checkout errors during a smoke test', 'high_5xx', 'SEV2', 1, 14),
           ('Checkout slowdown during a load rehearsal', 'high_latency', 'SEV2', 2, 19),
           ('Metrics scrape interrupted during a restart', 'telemetry_unavailable', 'SEV3', 3, 8),
           ('Error rate rose in a checkout fixture exercise', 'high_5xx', 'SEV2', 4, 23),
           ('Checkout latency increased under synthetic traffic', 'high_latency', 'SEV2', 5, 11),
           ('Metrics target disconnected during a network rehearsal', 'telemetry_unavailable', 'SEV3', 6, 6)
), staged AS (
    SELECT e.*, s.id AS service_id, md5('demo-history:' || e.label)::uuid AS incident_id,
           now() - make_interval(days => days) AS opened_at
    FROM examples e CROSS JOIN services s
    WHERE s.name = 'checkout-demo-fault' AND s.environment = 'sandbox' AND s.active
), inserted AS (
    INSERT INTO incidents (
        id, service_id, fingerprint, rule_id, severity, state, state_version,
        opened_at, last_seen_at, archived_at, occurrences, is_fixture
    )
    SELECT incident_id, service_id, encode(sha256(convert_to(label, 'UTF8')), 'hex'),
           rule_id, severity, 'ARCHIVED', 2, opened_at,
           opened_at + make_interval(mins => duration), opened_at + make_interval(mins => duration),
           1, true
    FROM staged
    WHERE NOT EXISTS (SELECT 1 FROM incidents i WHERE i.id = staged.incident_id)
    ON CONFLICT (id) DO NOTHING
    RETURNING id, service_id, opened_at, archived_at
), events AS (
    INSERT INTO incident_events (incident_id, seq, event_type, occurred_at, summary)
    SELECT i.id, 1, 'fixture.recorded', i.opened_at, s.label
    FROM inserted i JOIN staged s ON s.incident_id = i.id
    UNION ALL
    SELECT id, 2, 'fixture.archived', archived_at, 'Synthetic example archived for the demo'
    FROM inserted
    RETURNING incident_id, event_type, occurred_at
)
INSERT INTO audit_events (id, actor_type, actor_id, service_id, incident_id, action, target_id,
    decision, correlation_id, timestamp, metadata)
SELECT md5(e.incident_id::text || e.event_type)::uuid, 'service', 'sandbox-fixture', i.service_id,
       e.incident_id, e.event_type, e.incident_id::text, 'fixture', e.incident_id::text,
       e.occurred_at, '{}'::jsonb
FROM events e JOIN inserted i ON i.id = e.incident_id;

COMMIT;
