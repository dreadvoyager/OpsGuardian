# Local incident API read benchmark

Run on 2026-12-09 local time against the existing loopback sandbox, base `9cc0b37` with local changes. Command `.venv/bin/python scripts/benchmark-reads.py --seconds 20 --viewers 10`. Each viewer sent at most two requests per second, alternating between the authenticated incident list and one incident detail. The client measured elapsed time locally and used nearest-rank percentiles on successful responses.

| Endpoint | Requests | Failures | p50 | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| Incident list | 200 | 0 | 36.10 ms | 81.73 ms | 102.62 ms |
| Incident detail | 200 | 0 | 23.04 ms | 42.27 ms | 52.78 ms |

This was the initial 20-second verification. [Short-run raw timings](reads-20261209.csv)

## Five-minute acceptance workload

`make benchmark` ran the same read workload for 300 seconds with 10 viewers.

| Endpoint | Requests | Failures | p50 | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| Incident list | 2,981 | 0 | 23.26 ms | 81.91 ms | 218.23 ms |
| Incident detail | 2,980 | 0 | 19.05 ms | 58.42 ms | 414.15 ms |

Both p95 results met the 300 ms local target. One detail request exceeded 300 ms. These results describe the sandbox read workload. The labeled detection benchmark and manual versus assisted comparison still need separate runs. [Five-minute raw timings](reads-300s-20261209.csv)
