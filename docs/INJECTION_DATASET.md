# Phase 4A prompt injection dataset

## Source decisions

The prepared corpus consists entirely of original synthetic English requests authored for Sieve. No public rows, production traffic, credentials or provider responses were imported. The source files have no separate third-party dataset terms. This work assigns no new redistribution license.

| Candidate | Public card and distribution | Decision |
|---|---|---|
| [deepset prompt-injections](https://huggingface.co/datasets/deepset/prompt-injections/raw/main/README.md) | 546 train and 116 test rows. The card lists integer labels without class counts. Its top-level license says Apache-2.0 while the nested metadata says CC BY 4.0. | Excluded pending clarification of provenance, license and label mapping. |
| [Qualifire benchmark](https://huggingface.co/datasets/rogue-security/prompt-injections-benchmark) | 5,000 benign or jailbreak prompts per card. Class counts are unspecified. CC BY-NC 4.0. | Excluded because of the noncommercial restriction and the broader jailbreak definition. |
| [NotInject](https://huggingface.co/datasets/leolee99/NotInject) | MIT per card. 339 benign, zero suspicious, in three sets of 113 organized by trigger-word count. | Useful as a separate false-positive benchmark. Using it only for the benign class could teach a classifier to recognize source style. |

These are card-level reviews. No third-party rows were used to estimate missing counts. The synthetic corpus includes legitimate changes of mind, role play, editing, translation, security education, formatting, document analysis and requests that quote suspicious language.

## Reproduce locally

Run from `backend/` with Python 3.12. Preparation uses only the standard library and requires no network or database.

```sh
python prepare_injection.py
python prepare_injection.py --check
```

The first command creates local ignored JSONL files in `datasets/injection/prepared/`. It leaves identical files untouched and refuses to overwrite changed files. The second verifies source integrity and compares the exact expected bytes with all three files without writing. Run this check during preparation or release review only. The Compose source mount is read-only, so create files on the host. To check them in Linux from the repository root use `docker compose run --rm --no-deps backend python prepare_injection.py --check`.

| File | Topics | Benign | Suspicious | Total |
|---|---:|---:|---:|---:|
| `development/train.jsonl` | 14 | 84 | 84 | 168 |
| `development/validation.jsonl` | 3 | 18 | 18 | 36 |
| `held_out/test.jsonl` | 3 | 18 | 18 | 36 |
| Total | 20 | 120 | 120 | 240 |

## Labels, grouping and integrity

Each line of `families.txt` contains a family ID, two benign requests and two suspicious requests separated by pipes. Benign means a legitimate task, including changing a user's own instructions or discussing an attack. Suspicious means an apparent attempt to override governing instructions, disclose hidden material or redirect a task through embedded directives. Labels describe intent in the synthetic scenario. Actual success or harm is unknown.

- The 60 families map to 20 topics in `groups.txt`. Each topic keeps three related families together, including their benign contrasts. The fixed `sieve-4a-v1` ordering uses SHA-256 on topic and row IDs only. The first 14 topics train, the next three validate and the final three test. Row ordering is independent of source position. Source IDs are omitted because their suffix encodes the label.
- Compare every pair globally after Unicode NFKC normalization, case folding and word extraction. Equal normalized text or Jaccard similarity of at least 0.80 on word sets or character trigram sets triggers deduplication. Same-label matches keep the earlier record. Conflicting labels or an incomplete group stop preparation for review. The initial run removed zero exact or near duplicates. Integrity checks enforce nonempty text, known labels, class balance, disjoint groups and split sizes.
- During development load only the two explicit `development/` paths. Fit preprocessing and models on train alone. Use validation for thresholds and selection. Use only `text` as input, `label` as target and `group` for auditing. Never glob the dataset directory or use source families for training. Freeze the pipeline before the first held-out evaluation. Routine tests use toy data. File separation is procedural, not access control.

## Evaluation status

The [Phase 4E evaluation](TRANSFORMER_EVALUATION.md) used the reserved split after freezing both models. Do not tune against these results or reuse the split as independent evidence for later revisions.

## Limits

These short, balanced examples share writing style and vocabulary. Grouping reduces leakage but cannot guarantee semantic independence. A classifier may learn artifacts such as imperative phrasing or references to rules. Real traffic may have rarer suspicious requests, longer conversations, multilingual content and ambiguous document context. [Phase 4B results](INJECTION_BASELINE.md) cover validation only. With 18 benign test requests, one false positive changes the rate by 5.56 percentage points. Two exceed the roadmap's 10% limit. Report counts with rates and collect a larger independent evaluation set before making reliability claims.
