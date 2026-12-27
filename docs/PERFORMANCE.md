# Phase 7B.3 local capacity

## Scope and reproduction

Use a disposable, migrated-by-Pytest PostgreSQL test service and the pinned local models. With the existing Linux backend image and the repository mounted read-only, run the following command from `backend/` inside a container sharing only the test database's isolated network namespace. Set both database URLs to the same disposable `sieve_test` database. No private environment file is needed.

```sh
SIEVE_ENV=test SIEVE_INJECTION_CONCURRENCY=1 python -m pytest -q -s -p no:cacheprovider tests/benchmark_gateway.py
```

The explicit benchmark seeds a unique workspace, issues a synthetic key and uses the real FastAPI lifespan, detectors, policies, PostgreSQL audit path and mock provider. It removes only its own workspace. HTTPX uses in-process ASGI, so timings exclude sockets and TLS. Startup measures lifespan entry after imports and seeding. Warm results cover 30 serial requests after one first request. Four synchronized batches per width reuse the same key. Times include failures, admission and cleanup. During bursts the client checks readiness and samples checked-out connections roughly every 10 ms. RSS is Linux process memory, excluding PostgreSQL.

## Observations

Docker reported 12 CPUs and 2.77 GiB of RAM shared across containers. Each column is one fresh worker run. The two-slot experiment ran on the original implementation. All times are milliseconds except startup. The same short synthetic message was used throughout.

| Measurement | Original, one slot | Original, two slots | Bounded, one slot |
| --- | ---: | ---: | ---: |
| Lifespan startup (s) | 47.86 | 23.73 | 24.70 |
| First request | 430 | 240 | 552 |
| Warm p50 / p95 | 104 / 350 | 86 / 114 | 58 / 171 |
| Ready / warm RSS (MiB) | 773 / 773 | 781 / 781 | 748 / 749 |
| RSS after 16-way bursts (MiB) | 776 | 788 | 751 |
| Highest sampled connections | 15 | 15 | 4 |
| 16-way readiness p95 | 25 | 18 | 14 |

| Concurrent requests | Original successes | Two-slot successes | Bounded successes | Bounded p50 / p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| 2 | 5/8 | 8/8 | 8/8 | 136 / 218 |
| 4 | 8/16 | 14/16 | 16/16 | 304 / 515 |
| 8 | 16/32 | 28/32 | 32/32 | 475 / 670 |
| 16 | 30/64 | 57/64 | 60/64 | 774 / 1,171 |

All other responses were 503. No readiness poll failed. Connections returned to zero after each batch. Waiting increased 16-way p95 from 1,107 to 1,171 ms as more requests completed. A second native slot improved acceptance but still exhausted the available pool in the sample. The default stays at one, with no additional model copies.

### Repeat with terminal audit checks

A second bounded run measured 21.29 s startup, 1,061 ms first request, 56/101 ms warm p50/p95 and 765.5 MiB peak RSS. All 120 burst requests succeeded, with 16-way p50/p95 of 541/1,041 ms. The run verified 152 completed audit events including first, serial and recovery requests. No checked-out connections remained. Plan for overload at 16 despite this successful repeat.

## Interpretation and operating limits

- The earlier seven-request warm sample cannot establish a regression. In these runs median injection time ranged from 24 to 47 ms, request content from 8 to 13 ms and response inspection from 7 to 10 ms. Startup and first request varied substantially. Host scheduling, model file reads, cold database connections and SQL work are included in different parts of the measurements. No single cause or general speedup is established.
- A separate network-disabled Uvicorn worker passed the Docker-style health check after 24.1 seconds. The prior transient exit could not be reproduced or attributed to OOM. Startup can exceed the 30-second Compose grace period. Allow for subsequent retries. The async probe avoids waiting behind synchronous work, but a stalled event loop or process exit still prevents replies.
- Plan for four active inspections per worker. Eight-way bursts succeeded in this short mock workload. Sixteen-way bursts can exceed the wait limit. A 503 is a refusal, never permission to skip inspection. No sustained throughput guarantee follows from these samples.
- Admission is shared across workspaces in one process. Other console traffic still shares the database. spaCy remains serialized and native work cannot be forcibly cancelled. Longer messages, slow clients, external providers and multiple workers require separate sizing. Keep deadlines and pool headroom. The gateway audit latency starts after admission and authentication, so use client timings for queue delays.
