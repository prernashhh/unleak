# Phase 3E local evaluation

Run from the repository root after building the Linux backend image.

```sh
docker compose run --rm --no-deps backend python -m tests.evaluate_protection
```

The fixed English dataset in `backend/tests/protection_dataset.py` contains 50 short synthetic messages, including 12 benign examples and 41 labeled spans. Each tuple marks an expected category and text. The evaluator derives offsets before detection. A true positive requires the correct category, message index and exact character bounds. Duplicate predictions count as extras. A wrong boundary counts as both a miss and an extra detection. All counts include mixed examples and incidental predictions.

## Observed results

Linux Compose backend, Python 3.12, locked dependencies and local English model. Precision, recall and F1 are percentages. Group rows use pooled counts. The last column measures warm p95 milliseconds for both detectors together on messages labeled with that category.

| Category | TP | FP | FN | Precision | Recall | F1 | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| API_KEY | 3 | 0 | 0 | 100 | 100 | 100 | 7.14 |
| AWS_ACCESS_KEY | 2 | 0 | 0 | 100 | 100 | 100 | 3.67 |
| BEARER_TOKEN | 3 | 0 | 0 | 100 | 100 | 100 | 4.48 |
| GITHUB_TOKEN | 2 | 0 | 0 | 100 | 100 | 100 | 3.52 |
| PASSWORD | 2 | 0 | 1 | 100 | 66.7 | 80.0 | 4.72 |
| PRIVATE_KEY | 2 | 0 | 0 | 100 | 100 | 100 | 5.93 |
| CREDIT_CARD | 4 | 0 | 0 | 100 | 100 | 100 | 5.97 |
| EMAIL_ADDRESS | 6 | 0 | 0 | 100 | 100 | 100 | 4.72 |
| LOCATION | 4 | 0 | 2 | 100 | 66.7 | 80.0 | 5.55 |
| PERSON | 5 | 3 | 1 | 62.5 | 83.3 | 71.4 | 4.72 |
| PHONE_NUMBER | 3 | 1 | 1 | 75.0 | 75.0 | 75.0 | 16.52 |
| **Credentials** | 14 | 0 | 1 | 100 | 93.3 | 96.6 | — |
| **PII** | 22 | 4 | 4 | 84.6 | 84.6 | 84.6 | — |
| **Overall** | 36 | 4 | 5 | 90.0 | 87.8 | 88.9 | — |

Two of the four false positives occurred on benign messages (benign p95 4.75 ms). After one warm-up, each input ran five times for timing and contributed once to accuracy. Mixed messages contribute to each applicable timing group. Nearest-rank p95 excludes model initialization, redaction, HTTP and database work. Small groups and machine load make timing estimates variable.

## Acceptance and gaps

Both recall goals remain open. Credential recall fell below 100% because a three-character bare password fell outside the supported pattern. PII recall fell below 95% with two missed locations, one name and one phone number. Person and phone predictions also produced false positives.

All 36 exactly detected values were absent after redaction. Missed spans can still pass through. Gateway tests separately exercise multiple messages, nested credential spans, typed replacements, simulated provider leaks and required detector failures. Request failures prevent the mock call. Response failures withhold the result. Both return 503.

These hand-authored cases are small and format-specific. Key labels cover opening markers only. They do not measure full private key coverage, multilingual text, obfuscation or real traffic. The test suite checks redaction coverage separately from the recall targets.
