# M1 security baseline

Planned/implemented controls:

- fault fixture rejects production or non-demo configuration at startup;
- application containers run as non-root, drop capabilities, use no-new-privileges and read-only root filesystems;
- PostgreSQL and Redis have no host port mapping;
- public host mappings bind loopback only;
- direct image versions and external action commit SHAs are pinned;
- readiness responses expose dependency status but not URLs, credentials, or raw exceptions;
- checkout error responses and structured logs exclude request bodies and exception messages;
- business metric route labels use a fixed template or `unmatched`, never raw paths;
- no deploy, publisher, cloud, or model credential is present in M1.

Unverified/gaps until commands complete: dependency audit, container scan, Docker runtime controls, resolved lock hashes, and integration migration round-trip. These are not claimed as passing.
