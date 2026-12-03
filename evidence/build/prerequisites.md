# M0 prerequisite inventory

Observed on 2026-11-29 in the initial repository workspace:

| Prerequisite | Observed version/status | M0/M1 use |
|---|---|---|
| OS | Darwin 24.6.0 arm64 | local development host |
| Python | 3.13.0 | supported M1 interpreter; CI pins 3.13.7 |
| Node | 26.5.0 | observed; unused until dashboard work |
| npm | 11.17.0 | observed; unused until dashboard work |
| Docker client | 28.1.1 | Compose/build prerequisite |
| Docker Compose | v5.0.2 | local topology |
| Codex CLI | 0.171.0 | observed only; M1 does not invoke it |
| Git | 2.49.0 | source control |
| Python app dependencies | not installed initially | `make bootstrap` required |
| Git history | no commits | base SHA unavailable until first authorized commit |

Docker daemon availability and image pulls were not yet verified at M0 inventory time. Cloud account, GitHub protection, OIDC, runtime model identity/price, and scoped runtime credentials are unconfirmed and remain gated per `PLANS.md`.
