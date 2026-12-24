"""Phase 4C only. Fetch pinned data separately from offline validation."""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns
from urllib.request import urlopen

from app.detection.onnx import HORIZON, load_logits, verify

ROOT = Path(__file__).resolve().parent
VALIDATION = ROOT / "datasets/injection/prepared/development/validation.jsonl"
VALIDATION_SHA = "180f7a5fa4a6ea82d0cdaedcb5a7aacd3255fa3e5b327b325120ff0ab67aa34e"
MODELS = {
    "horizon": HORIZON,
    "wolf": (
        "patronus-studio/wolf-defender-prompt-injection-edge",
        "5ad6f87229f61dc293d0c7dee2e8ce09396adf81",
        {
            "tokenizer.json": "b3f42c219f2199c2c79649d4a8dee96a1868db65f15ab83fc47978a485e1ade3",
            "onnx/int8_int4_embeddings_x86_weight_only/model.onnx":
                "94068c581c389ea3f1bbe0231d8e6e135793b2a19f725b54207684962f8fd2a8",
        },
    ),
}


def files(name, fetch=False):
    repo, revision, manifest = MODELS[name]
    paths = {}
    for remote, digest in manifest.items():
        path = ROOT / "artifacts" / name / Path(remote).name
        if fetch and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".part")
            with urlopen(f"https://huggingface.co/{repo}/resolve/{revision}/{remote}", timeout=90) as src:
                with temp.open("xb") as out:
                    while block := src.read(1024 * 1024):
                        out.write(block)
            verify(temp, digest)
            temp.replace(path)
        verify(path, digest)
        paths[path.suffix] = path
    return paths


def transformer(name):
    logits = load_logits(files(name))

    def predict(text):
        safe, injection = logits(text)
        return injection > safe if name == "wolf" else injection >= safe

    return predict


def measure(name):
    verify(VALIDATION, VALIDATION_SHA)
    rows = [json.loads(line) for line in VALIDATION.read_bytes().splitlines()]
    if name == "baseline":
        from app.detection.baseline import load_baseline
        model = load_baseline()

        def predict(text):
            return model.predict(text)[1]
    else:
        predict = transformer(name)

    matrix = [[0, 0], [0, 0]]
    for row in rows:
        matrix[int(row["label"] == "suspicious")][int(predict(row["text"]))] += 1
    timings = []
    for _ in range(10):
        for row in rows:
            start = perf_counter_ns()
            predict(row["text"])
            timings.append((perf_counter_ns() - start) / 1e6)
    (tn, fp), (fn, tp) = matrix
    memory = {line.split(":")[0]: int(line.split()[1]) / 1024
              for line in Path("/proc/self/status").read_text().splitlines()
              if line.startswith(("VmRSS:", "VmHWM:"))}
    print(json.dumps(dict(model=name, matrix=matrix, precision=tp / max(1, tp + fp),
                          recall=tp / (tp + fn), f1=2 * tp / (2 * tp + fp + fn),
                          fpr=fp / (tn + fp), p95_ms=sorted(timings)[math.ceil(.95 * len(timings)) - 1],
                          rss_mib=memory["VmRSS"], peak_mib=memory["VmHWM"])), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "fetch-horizon", "compare", "baseline", *MODELS])
    action = parser.parse_args().action
    if action in ("fetch", "fetch-horizon"):
        for name in (MODELS if action == "fetch" else ["horizon"]):
            print(name, sum(p.stat().st_size for p in files(name, fetch=True).values()), "bytes verified")
    elif action == "compare":
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                   TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1")
        for name in ("baseline", *MODELS):
            subprocess.run([sys.executable, __file__, name], env=env, check=True)
    else:
        measure(action)
