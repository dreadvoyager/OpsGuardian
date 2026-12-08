# Sandbox checkout incident INC006

**Status:** Draft based on the observed local run. The recovery demonstration originally used `INC002`. Consolidation preserved its UUID and audit timeline under `INC006`.

## Impact and cause

Synthetic checkout requests omitting the optional discount returned HTTP 500 in the faulty profile. Prometheus detected a sustained error rate and the investigation saved the alert and a correlated sanitized TypeError. The fixture regression checks reproduced the missing-discount failure and verified the expected zero-discount behavior. The run used a synthetic service in the local sandbox.

## Response and recovery

1. The checkout failure appeared in the dashboard 15.06 seconds after paced fault traffic began.
2. The controller proposed the known-good checkout image. A separate approver authorized its exact image ID and current incident version. The unapproved apply attempt returned HTTP 409.
3. The controller applied the stable checkout profile and observed the running image. Prometheus then verified sufficient traffic, error and latency limits, and the expected version before the incident moved to `RESOLVED`.
4. Resolution occurred 118.14 seconds after detection. Proposal-to-approval took 13.68 seconds. Time from observed rollout to resolution was 57.41 seconds. These measurements describe a single local run.
5. An isolated PostgreSQL restore reproduced the recovery record and its ordered audit timeline.

[Recovery run](../tests/m4-local-recovery.md) · [Restore proof](../tests/m6-local-restore.md) · [Incident consolidation](../tests/m4-incident-queues.md)

## Follow-up

- Bind the incident’s source revision to verified deployment provenance before accepting a live patch proposal.
- Exercise the protected PR and release workflow and separately approved rollback on an authorized target.
- Repeat the failure study on labeled fixtures before claiming a change in detection accuracy or recovery time.
