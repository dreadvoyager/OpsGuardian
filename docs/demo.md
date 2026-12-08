# OpsGuardian sandbox demo

The demo runs locally with synthetic checkout traffic. It covers detection, saved investigation, exact-image approval, rollout, and recovery verification.

## Start the demo

Install Docker Engine or Docker Desktop with Compose v2.24.4 or later, Make, OpenSSL, curl, and Python 3.13. From the repository root, run `make demo-up`. The command generates local credentials, starts the services, applies database migrations, and registers the synthetic checkout. Existing containers and incident data are preserved when you rerun it. Use a different demo project and unused ports for a fresh run.

Open the [dashboard](http://127.0.0.1:8080/dashboard/) and sign in as `viewer` with the value in `.local/dashboard-token`. The dashboard and synthetic checkout listen on loopback. The log store, message queue, and database stay on Docker networks.

Use **Open incidents** for active alerts and **Closed incidents** for verified recoveries and archived history. An exact incident reference searches both queues. The audit timeline records the source or actor, timestamp, and decision. `make demo-history` adds six synthetic examples to **Closed incidents** when you want a populated demo history.

Follow **Incident progress** in the details panel to see when the alert was received, evidence was saved, approval was granted, and the image rollout was observed. The resolution step shows verification while the health window is running. Open **Project checks** while `make test-live` runs in a project terminal to watch test progress separately from incident progress.

Use **Download audit JSON** to keep the recorded decisions and saved investigation with your demo evidence. If a prior queue outage left missing snapshots, preview candidates with `make demo-replay`, then apply the bounded repair with `make demo-replay-apply`.

## Detect and investigate

Send an omitted-discount request once to establish Prometheus samples, wait three seconds, then send a short burst. The faulty fixture should return HTTP 500. The healthy fixture on port 8000 returns a total of 2,000 cents for the same request.

```sh
fault() {
  curl --silent --show-error --output /dev/null --write-out '%{http_code}\n' \
    http://127.0.0.1:8002/checkout -H 'Content-Type: application/json' \
    -d '{"sku":"demo-widget","unit_price_cents":1000,"quantity":2}'
}
fault
sleep 3
for request in $(seq 1 100); do
  fault || break
  sleep 0.2
done
```

Select the **High checkout error rate** incident. A new database starts at `INC001`. The **Investigation** panel shows the saved alert receipt, a historical metric, and the sanitized Loki error when available. Open the timeline to see the event order and capture times.

## Approve and verify a recovery

1. Propose the healthy sandbox checkout image. Replace `INC001` with the actual reference if needed.

   ```sh
   python3 scripts/local-recovery.py propose INC001
   ```

2. Confirm the image ID on the dashboard under **Sandbox recovery**. Use the separate credential from `.local/recovery-approver-token` and click **Approve this image**. The approval binds the current incident version and exact Docker image, and it expires after 10 minutes.
3. Run the local controller to consume the approval, apply the stable checkout profile, and verify recovery. Run these commands together to begin the verification window promptly.

   ```sh
   python3 scripts/local-recovery.py apply INC001 && python3 scripts/local-recovery.py verify INC001
   ```

The controller checks the running Docker image and sends synthetic checkout requests. OpsGuardian checks fresh Prometheus scrapes, the expected checkout version, a 30-second observation window, at least 30 requests, errors below 1%, and p95 below 800 ms. When the gate passes, the dashboard shows **Recovery verified** and the incident state is `RESOLVED`.

If the Docker response was interrupted after the approval was consumed, use `python3 scripts/local-recovery.py observe INC001` to reconcile an exact match for the already-running image before running `verify`. The controller declines to apply a consumed approval a second time. If the health gate times out, the incident stays open as `ROLLBACK_REQUIRED`. Keep that timeline for review.

For a live presentation, spend the first minute on the synthetic checkout problem. Trigger the fault, then use its incident timeline and saved evidence to explain detection. Approve the displayed image and start the controller. While the verifier gathers traffic, show the approval event and the health criteria. Finish with the `RESOLVED` incident and the [recorded restore proof](../evidence/tests/m6-local-restore.md).

## Rehearse again on a separate local stack

Choose unused ports and export the same environment for `make demo-up` and the controller commands. In this example, add `--project opsguardian-rehearsal` to each controller command and use port `18002` for fault traffic.

```sh
export OPSGUARDIAN_DEMO_PROJECT=opsguardian-rehearsal
export OPSGUARDIAN_DASHBOARD_PORT=18080 OPSGUARDIAN_HEALTHY_PORT=18000
export OPSGUARDIAN_CHECKOUT_PORT=18002 OPSGUARDIAN_PROMETHEUS_PORT=19090
make demo-up
```

The demo recovery uses an already-tested local baseline and the stable profile. Earlier investigation snapshots retain their original evidence about the failing revision. The recovery timeline records the image and health checks for the new rollout. A live Codex-generated patch, GitHub PR, protected cloud release, and a separately approved rollback require the pending setup listed in the milestone plan. [Milestone plan](../PLANS.md)
