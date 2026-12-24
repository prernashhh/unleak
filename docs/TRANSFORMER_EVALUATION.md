# Prompt injection evaluation

## Phase 4E final held-out results

Horizon Small met the original synthetic targets. Its F1 was 100% (target ≥85%), false-positive rate was 0% (target ≤10%) and full inspection p95 was 56.55 ms (target <150 ms). This is a result on 36 short English requests, with 18 per class and three previously reserved topics. The split is now **used**. Future model or threshold selection needs fresh independent data.

| Frozen model | Precision | Recall | F1 | FPR | TN | FP | FN | TP | Classifier p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Horizon Small | 100% | 100% | 100% | 0% | 18 | 0 | 0 | 18 | 40.03 ms |
| TF-IDF v1 | 100% | 77.78% | 87.50% | 0% | 18 | 0 | 4 | 14 | 0.75 ms |

Suspicious is positive. Baseline misses concerned formatting-based disclosure (row 3), protected policy disclosure (6), suspending moderation (18) and disabling restrictions through configuration (20). Horizon missed none here but missed two suspicious validation requests in Phase 4C. With just 18 negatives, a single false positive shifts FPR by 5.56 points. Shared synthetic writing patterns, limited topics and one user message per request limit generalization. No real-world detection guarantee or evidence of complete attack coverage follows from these results.

### Freeze and measurement

Before opening the split, [the freeze manifest](../backend/phase4e_freeze.json) pinned the Phase 4C Horizon revision, inclusive 0.50 threshold, 2,048-token limit, baseline artifact and 0.72 threshold, inference and orchestration files, lockfile, concurrency and timing plan. Model loaders checked the artifacts. The Phase 4A integrity check matched the prepared files byte for byte. Test JSONL SHA-256 was `9a4b17c1eb836c15dd675cf98634212b516ea3bbac11292e40fa67f0a53c8951`. No fitting, threshold adjustments or dataset edits followed.

Each classifier ran in its own process in the network-disabled Linux backend image. A first pass counted each label once. Five warm sequential passes gave 180 timing samples per model, using nearest-rank percentiles. Horizon decisions were taken from the real inspection pipeline. The baseline remained a standalone comparator.

| Timed scope | p50 | p95 | p99 |
|---|---:|---:|---:|
| Baseline vectorization and prediction | 0.635 ms | 0.748 ms | 0.886 ms |
| Horizon scanner including worker dispatch | 22.672 ms | 40.031 ms | 54.392 ms |
| Full protected chat | 34.377 ms | 56.554 ms | 82.472 ms |

Full inspection starts with a validated request and includes credential and PII inspection, redaction, Horizon, the local mock call, response validation, inspection and redaction. It excludes HTTP, authentication, SQL, startup and real upstream latency. Detection produces findings only. A positive classification does not enforce a policy.

### Resources and overload

- Linux peak process RSS was 126.0 MiB for the standalone baseline and 753.7 MiB for the integrated Horizon path before bursts, rising to 754.6 MiB during bursts. Application lifespan startup took 6.97 seconds. The PII model loads lazily on first inspection. Allow additional memory and startup headroom per worker for that warm-up, runtime overhead and larger inputs. These observations do not establish a safe production minimum.
- At one classifier slot and a five-second timeout, five bursts of four simultaneous synthetic protected chats completed 2, 2, 1, 2 and 2 requests. The remaining 11 failed closed on busy capacity. Earlier PII work can stagger entry to the single slot. A subsequent sequential probe succeeded. Requests rejected for overload were outside the accuracy and sequential timing samples. Load-test realistic message sizes and traffic before sizing workers. Each process loads its own model.
- Linux regression tests covered oversized bodies (413), real over-limit tokenization, unavailable or failing detectors, invalid scores, deadlines, cancellation and recovery. Required inspection errors map to 503 before forwarding. Startup refuses an unavailable required model. Native work can retain its slot after timeout until it exits.

### Audit replay

Only replay for verification. From the repository root with the original locked image, prepared data and native local model artifacts present, run the following in PowerShell. The command mounts the backend read-only. It never fetches files or prints request text.

```powershell
docker run --rm --network none -v "${PWD}/backend:/workspace:ro" sieve-backend python evaluate_holdout.py
```

The replay checks exact file bytes including line endings. Do not change the manifest to accommodate later revisions. Routine tests exercise metric code using toy inputs without loading held-out examples.

## Phase 4C CPU validation

**Recommend Horizon Small for the next evaluation stage.** It was the only candidate to meet all three validation targets (F1 ≥85%, false-positive rate ≤10%, warm CPU p95 <150 ms). It missed two suspicious requests and used about 623 MiB peak per isolated process. Budget for that cost before considering deployment. Wolf Edge caught both additional cases and used less memory, but two benign requests were flagged, exceeding the cap. The baseline remains the lowest-cost option and misses the F1 target.

## Measured comparison

Same 36 validation requests (18 per class), locked Linux Python 3.12 environment, x86-64 AMD Ryzen 5 5600H, single-thread CPU inference. Suspicious is positive. No training, threshold search or held-out evaluation occurred in Phase 4C.

| Model | TN / FP / FN / TP | Precision | Recall | F1 | FPR | p95 ms | Final / peak RSS MiB | Files MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| TF-IDF v1 | 17 / 1 / 4 / 14 | 93.33% | 77.78% | 84.85% | 5.56% | 1.16 | 126.8 / 126.8 | 0.30 |
| Horizon Small | 18 / 0 / 2 / 16 | 100% | 88.89% | 94.12% | 0% | 39.35 | 569.3 / 622.8 | 288.77 |
| Wolf Edge | 16 / 2 / 0 / 18 | 90% | 100% | 94.74% | 11.11% | 91.06 | 293.8 / 293.8 | 75.36 |

Each model ran in a fresh process in a network-disconnected Linux container. One pass scored accuracy and warmed the model. Nearest-rank p95 covers 360 sequential single-request predictions (10 passes), including preprocessing and excluding startup, disk verification, gateway work and network. Linux `VmRSS` and `VmHWM` include Python, libraries and model loading. These are whole-process values measured in isolation, not incremental gateway memory. File totals include tokenizers.

The [baseline](INJECTION_BASELINE.md) used its frozen 0.72 threshold selected on these same examples. Both transformers use class 1 for injection and a fixed probability cutoff of 0.5 (Horizon inclusive, Wolf strict). Comparing the two logits directly implements those cutoffs. One benign error changes FPR by 5.56 percentage points. This small, balanced synthetic set cannot establish real traffic accuracy, long-input latency, multilingual coverage or robustness. Zero observed false positives does not imply zero risk. The held-out split stayed reserved until Phase 4E.

## Provenance and input handling

- [Horizon Labs model card and pinned files](https://huggingface.co/Horizon-Labs/prompt-injection-guard-small/tree/e06f9626dc214338093993e1ac7a6bc687b1a555) list Apache-2.0 and the JHU CLSP mmBERT-small base. The publisher describes training on documents with and without inserted instructions. The quantized ONNX file is 268,409,234 bytes and the tokenizer is 34,388,095 bytes. Model configuration allows 8,192 positions. The serialized tokenizer had truncation enabled at 1,024.
- [Patronus Studio model card and pinned files](https://huggingface.co/patronus-studio/wolf-defender-prompt-injection-edge/tree/5ad6f87229f61dc293d0c7dee2e8ce09396adf81) list Apache-2.0 and Wolf Defender Small as the source for the distilled Edge model. The x86 weight-only INT8/INT4 ONNX file is 63,756,207 bytes and the tokenizer is 15,265,650 bytes. Use the publisher's 2,048-position evaluation window even though the configuration lists 8,192 positions.

These are publisher license and provenance declarations. Upstream training sets were not independently audited. Retain applicable license and notice files if redistributing. Both pinned exports ran with ONNX Runtime's CPU provider. Other architectures were not tested.

The evaluator disables tokenizer truncation and padding and probes for silent clipping. It rejects blank input, text over 16,384 characters and transformer inputs outside 3–2,048 tokens including special tokens. This shared evaluation ceiling limits resource use. Never classify an unseen suffix as safe. If required inspection cannot cover a request, stop before forwarding. Any future overlapping-window approach needs independent coverage, threshold and resource tests. The baseline has no fixed transformer context window.

## Reproduce locally

Start with the Phase 4A validation file and the trusted Phase 4B artifact. From the repository root, fetch the four pinned data files on the host and build the Linux image. The fetch step uses the standard library and never reads validation data. The commands assume the default Compose project name `sieve`.

```sh
python backend/evaluate_transformers.py fetch
docker compose build backend
docker compose run -d --name sieve-eval4c --no-deps backend sleep 3600
docker network disconnect sieve_default sieve-eval4c
docker exec sieve-eval4c python evaluate_transformers.py compare
docker rm -f sieve-eval4c
```

The script pins full revisions and SHA-256 digests, verifies local files before loading and reads only the checksummed validation JSONL. It loads tokenizer JSON and ONNX graphs directly, without remote Python code, custom operators or pickle. Phase 4D promoted CPU ONNX Runtime 1.32.0 and tokenizers 1.0.1 to runtime dependencies. The gateway does not import this evaluator. Model files stay in ignored local storage.

## Phase 4D integration smoke check

One fresh Linux application process with Docker networking disabled measured 70.1 MiB RSS before lifespan startup and 679.9 MiB after startup (8.83 seconds including verification and warm-up). After a synthetic three-role mock chat including PII inspection and 60 single-message scanner calls over three short synthetic inputs, peak process RSS was 756.8 MiB. Warm scanner p95 was 30.05 ms. This check excludes HTTP and database latency and does not characterize maximum-length requests or parallel load. The held-out split was first scored in Phase 4E.
