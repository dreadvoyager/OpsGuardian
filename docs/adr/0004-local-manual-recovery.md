# ADR 0004 — Manual recovery in the local sandbox

Status: accepted for the local demo

The handover allows a manual remediation path from `NEEDS_HUMAN` to `VERIFYING`. Use that path for the synthetic checkout while the live candidate runner, protected GitHub target, and cloud sandbox are pending. The demo makes a real rollout to the fault fixture with its stable checkout profile. The baseline Docker image can have the same digest as the faulty fixture, since the fixture deliberately injects the fault through configuration. The proposal binds the exact image ID, the fixed stable profile, the incident state version, and the approval expiry. This exercises recovery from a fixture fault. Immutable source revision provenance still requires a trusted build attestation.

The viewer can read the timeline and recovery ledger. The approver can authorize the exact image in the dashboard. A host-side controller verifies the baseline, consumes the one-use grant, and checks the running container against the approved image and configuration. Only the controller uses the local Docker socket. The API polls internal Prometheus independently before it resolves the incident. A timeout records `ROLLBACK_REQUIRED`. The sandbox needs a separately verified safe target and a new approval for an actual rollback.

Both roles are synthetic credentials on a loopback-only dashboard. PostgreSQL serializes recovery and keeps one in-flight action per service. An uncertain Docker outcome stays pending for reconciliation. The release command never automatically runs again on a consumed approval. The workflow does not grant the diagnosis or any model deployment authority.

Protected CI, project-owned target repositories, real deployment provenance, and the rollback integration retain their original acceptance gates. [Milestone plan](../../PLANS.md)
