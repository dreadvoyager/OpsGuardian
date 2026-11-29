# M1 security baseline

Planned/implemented controls:

- fault fixture rejects production or non-demo configuration at startup;
- application containers run as non-root, drop capabilities, use no-new-privileges and read-only root filesystems;
- PostgreSQL and Redis have no host port mapping;
- public host mappings bind loopback only;
- direct image versions and external action commit SHAs are pinned;
- Docker build context excludes `.env`, `.git`, `.venv`, evidence, and local data;
- readiness responses expose dependency status but not URLs, credentials, or raw exceptions;
- checkout error responses and structured logs exclude request bodies and exception messages;
- business metric route labels use a fixed template or `unmatched`, never raw paths;
- no deploy, publisher, cloud, or model credential is present in M1.

Observed locally: baseline repository scan passed; container health and non-root/read-only service
configuration started successfully; PostgreSQL migration downgrade/upgrade round trip passed.

Remaining gaps: dependency audit, SBOM/container vulnerability scan, resolved lock hashes, hosted CI,
and adversarial runtime-isolation testing. These are not claimed as passing.
