# Local sandbox operations

## Start and check the dashboard

Start Docker Desktop and run `make demo-up` from the repository. Open the [dashboard](http://127.0.0.1:8080/dashboard/) with the local viewer credential. `make smoke` checks the control plane, checkout, and Prometheus. The browser’s **Project checks** section shows the most recent local test result.

## An alert or investigation is missing

- Check the checkout target and rule state in the local Prometheus interface. An empty alert list can mean the traffic threshold or evaluation window has yet to be reached.
- Check database readiness and whether the relay and investigator are running. If the incident already exists but its saved investigation is missing, run `make demo-replay` to count eligible detections. Run `make demo-replay-apply` to restore up to 20 snapshots. Expired telemetry can still appear as an evidence gap.
- Open the incident details and use **Download audit JSON** before changing the environment. Verify the status, actors, recorded decisions, and timestamp sequence. [Dashboard walkthrough](../demo.md)

## A rollout outcome is uncertain

Keep the incident open and preserve the audit. If the controller consumed the approval and lost its response, use the documented `observe` command to check the running image. Proceed with verification only when the observed image and profile match the approved inputs. A verification timeout records `ROLLBACK_REQUIRED`. A rollback requires a separately authorized, independently verified target. [Recovery steps](../demo.md#approve-and-verify-a-recovery)

## The database is unavailable

Wait for the configured PostgreSQL instance to report ready. Before any restore, preserve the source and restore into a fresh isolated database. The existing restore drill checked the schema revision, incident, recovery status, and audit ordering. [Restore evidence](../../evidence/tests/m6-local-restore.md)
