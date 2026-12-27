# Local detection evaluation

## Phase 7B.2 technical context

Run `python -m tests.evaluate_protection` from `backend/` in the locked Linux environment. For Docker with an existing development image, the following command runs without database access, server secrets or external networking.

```powershell
docker run --rm --network none -v "${PWD}/backend:/workspace:ro" sieve-backend:latest python -m tests.evaluate_protection
```

`backend/tests/pii_context_dev.py` and `backend/tests/pii_context_holdout.py` each contain 40 distinct synthetic English messages. Both splits were written before changing the detector. Development covered technical prose, ambiguous personal aliases and places, unambiguous PII and mixed messages. The separate evaluation used different sentences with intentionally shared vocabulary. Its results were inspected only after fixing the rules. Use fresh independent cases for future tuning.

Presidio assigns the same default 0.85 score to many real names and technical terms. A higher global threshold cannot separate them. For Docker, Redis, PostgreSQL, Java, Kafka, API Gateway and Jenkins, a product name alone never suppresses a finding. The exact span needs a matching technical role and local prefix, or a short standalone technology list with supporting terms. Personal cues can supply a missing label or correct the category. Only person and location findings are changed. The fallback score of 0.65 for contextual evidence is heuristic.

### Paired offline results

The pre-change and final context functions used the same cached English model and exact-span scorer. A wrong category or boundary counts as both FP and FN. PII rows exclude credentials. Combined rows include two credential spans per split.

| Split and scope | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development PII | 21 → 25 | 21 → 0 | 4 → 0 | 50.0 → 100% | 84.0 → 100% | 62.7 → 100% |
| Held-out PII | 20 → 24 | 27 → 14 | 7 → 3 | 42.6 → 63.2% | 74.1 → 88.9% | 54.1 → 73.8% |
| Development combined | 23 → 27 | 21 → 0 | 4 → 0 | 52.3 → 100% | 85.2 → 100% | 64.8 → 100% |
| Held-out combined | 22 → 26 | 27 → 14 | 7 → 3 | 44.9 → 65.0% | 75.9 → 89.7% | 56.4 → 75.4% |

Warm credential and PII inspection, five repetitions per message, measured in milliseconds. Development median/p95 changed from 11.19/26.67 to 9.30/21.73. Held-out median/p95 changed from 11.71/25.39 to 9.21/28.77. The held-out tail increased. Host load and a single paired run limit timing conclusions. These timings exclude injection, providers and audit writes.

The acceptance check compared exact sensitive spans before and after across all 170 messages, including both older sets. No prior true positive was lost and all non-person/non-location predictions were unchanged. The original 41/41 and earlier held-out 25/30 matches were preserved. The new tests check redaction by position because the historical `removed` column checks disappearance of a string everywhere, which undercounts correct redactions when the same word is also a technical term.

Remaining held-out person errors were a widened span (21), an undetected name (27) and a location label for a person (37). A category or boundary error can still mask the name, but case 27 can leak it. False positives include unrecognized list formats and overextended NER spans. Context can be misleading and personal names can resemble software terms. These fixtures do not establish production coverage.

The held-out regression test also checks that cases 21 and 37 still mask the full name despite their scoring errors. Losing that masking fails the test even if the exact-match recall stays unchanged.

## Phase 3F local evaluation

Run from the repository root after building the Linux backend image.

```sh
docker compose run --rm --no-deps backend python -m tests.evaluate_protection
```

The fixed English dataset in `backend/tests/protection_dataset.py` contains 50 short synthetic messages, including 12 benign examples and 41 labeled spans. Each tuple marks an expected category and text. The evaluator derives offsets before detection. A true positive requires the correct category, message index and exact character bounds. Duplicate predictions count as extras. A wrong boundary counts as both a miss and an extra detection. All counts include mixed examples and incidental predictions.

## Phase 3F comparison

The command runs both sets. The original file's SHA-256 before and after refinement was `6822817ac81f246de8d5c35c6c32cdb5218dac37f8a14dffedbc56e10b36d087`. The separate `backend/tests/protection_holdout.py` was written before detector edits and contains 40 messages, 12 benign examples and 30 labeled spans. Its results were withheld during refinement. Both sets use the same exact-span scorer.

Paired local runs below show baseline → refined. P95 measures both detectors on messages carrying the group label, with each message counted once per timing repetition in the overall row. The earlier Phase 3E run lacked pooled latency, so the baseline was rerun before edits.

| Set and group | Precision % | Recall % | F1 % | FP | FN | Warm p95 ms |
|---|---:|---:|---:|---:|---:|---:|
| Original credentials | 100 → 100 | 93.3 → 100 | 96.6 → 100 | 0 → 0 | 1 → 0 | 4.98 → 4.81 |
| Original PII | 84.6 → 100 | 84.6 → 100 | 84.6 → 100 | 4 → 0 | 4 → 0 | 6.16 → 7.69 |
| Original overall | 90.0 → 100 | 87.8 → 100 | 88.9 → 100 | 4 → 0 | 5 → 0 | 5.41 → 7.01 |
| Held-out credentials | 100 → 100 | 66.7 → 88.9 | 80.0 → 94.1 | 0 → 0 | 3 → 1 | 4.17 → 4.08 |
| Held-out PII | 66.7 → 81.0 | 66.7 → 81.0 | 66.7 → 81.0 | 7 → 4 | 7 → 4 | 5.73 → 7.19 |
| Held-out overall | 74.1 → 86.2 | 66.7 → 83.3 | 70.2 → 84.7 | 7 → 4 | 10 → 5 | 5.29 → 6.37 |

### Error analysis and threshold choice

Original case numbers are one-based. Case 3 missed a short contact name. Case 9 classified a destination as a person, contributing one FP and one FN. Case 10 missed a destination label. Case 17 missed a grouped international number. Case 36 missed a short bare password. Cases 38 and 42 classified email labels as people. Case 44 classified an order identifier as a phone number.

The changes use contact verbs, a second local NER check for ambiguous destinations, explicit telephone context, field and numeric reference exclusions, and short assignment values containing digits or punctuation. Context can still be misleading. The extra model call for some destinations adds work. Timing varies with host load.

On the refined original set, retaining PII scores at or above 0, 0.41, 0.60, 0.70, 0.80 and 0.90 retained 26, 23, 23, 21, 19 and 10 of 26 true positives respectively, with zero false positives throughout. Raising the cutoff above 0.4 lost three phone matches. The gateway keeps all validated scores. Reproduce a cutoff with `evaluate(repeats=1, threshold=0.41)` from `tests.evaluate_protection`.

### Acceptance and limits

Original recall met both targets (15/15 credentials, 26/26 PII). Redaction removed 41/41 original and 25/25 held-out exact matches. The Linux suite also verified fail-closed request and response handling. Five held-out misses remain: three people, one phone number and one alphabetic short password. The four extra detections were three people and one location. One extra detection occurred on a benign message. Missed values can survive redaction.

The original set informed the rules. The held-out set is small, hand-authored and uses similar formats. Neither result establishes real-world coverage. Future tuning needs a fresh independent check.

## Historical Phase 3E results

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

### Phase 3E gaps before refinement

Both recall goals were missed in Phase 3E. Credential recall fell below 100% because a three-character bare password fell outside the supported pattern. PII recall fell below 95% with two missed locations, one name and one phone number. Person and phone predictions also produced false positives.

All 36 exactly detected values were absent after redaction. Missed spans can still pass through. Gateway tests separately exercise multiple messages, nested credential spans, typed replacements, simulated provider leaks and required detector failures. Request failures prevent the mock call. Response failures withhold the result. Both return 503.

These hand-authored cases are small and format-specific. Key labels cover opening markers only. They do not measure full private key coverage, multilingual text, obfuscation or real traffic. The test suite checks redaction coverage separately from the recall targets.
