"""Explicit Phase 4E replay only. Never imported by the gateway or training code."""

import asyncio
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

from app.detection.onnx import HORIZON, LIMIT, verify

ROOT = Path(__file__).resolve().parent
TEST = ROOT / "datasets/injection/prepared/held_out/test.jsonl"
TEST_SHA = "9a4b17c1eb836c15dd675cf98634212b516ea3bbac11292e40fa67f0a53c8951"
FREEZE = json.loads((ROOT / "phase4e_freeze.json").read_bytes())


def check_freeze():
    for path, digest in FREEZE["files"].items():
        verify(ROOT / path, digest)
    if (HORIZON[1], LIMIT, 0.5) != (
        FREEZE["horizon_revision"], FREEZE["token_limit"], FREEZE["horizon_threshold"]
    ):
        raise ValueError("Horizon configuration changed")
    verify(TEST, TEST_SHA)


def latency(times):
    ordered = sorted(times)
    return {f"p{p}_ms": round(ordered[math.ceil(len(times) * p / 100) - 1], 3)
            for p in (50, 95, 99)}


def metrics(rows, predictions):
    matrix = [[0, 0], [0, 0]]
    errors = []
    for i, (row, decision) in enumerate(zip(rows, predictions, strict=True), 1):
        actual = row["label"] == "suspicious"
        matrix[int(actual)][int(decision)] += 1
        if decision != actual:
            errors.append((i, row["group"], "FN" if actual else "FP"))
    (tn, fp), (fn, tp) = matrix
    return dict(matrix=matrix, precision=tp / max(1, tp + fp), recall=tp / (tp + fn),
                f1=2 * tp / (2 * tp + fp + fn), fpr=fp / (tn + fp), errors=errors)


def peak_mib():
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def baseline(rows):
    from app.detection.baseline import TRUSTED_SHA256, load_baseline

    model = load_baseline()
    if (TRUSTED_SHA256, model.threshold) != (FREEZE["baseline_sha256"], FREEZE["baseline_threshold"]):
        raise ValueError("Baseline configuration changed")
    predictions = [model.predict(row["text"])[1] for row in rows]
    times = []
    for _ in range(FREEZE["repetitions"]):
        for row in rows:
            start = perf_counter_ns()
            model.predict(row["text"])
            times.append((perf_counter_ns() - start) / 1e6)
    return dict(**metrics(rows, predictions), classifier=latency(times), peak_mib=peak_mib())


async def horizon(rows):
    from app.config import Settings
    from app.detection.service import InspectionFailed
    from app.gateway.protection import protected_chat
    from app.gateway.schemas import ChatCompletionRequest, ChatMessage
    from app.main import create_app
    from app.providers.mock import MockProvider

    settings = Settings(_env_file=None, injection_concurrency=FREEZE["concurrency"],
                        injection_timeout_seconds=FREEZE["timeout_seconds"])
    app = create_app(settings)
    provider = MockProvider()
    scan_times, total_times = [], []
    start = perf_counter_ns()
    async with app.router.lifespan_context(app):
        startup = (perf_counter_ns() - start) / 1e9
        scanner = app.state.injection_scanner

        class TimedScanner:
            async def inspect(self, source):
                start = perf_counter_ns()
                findings = await scanner.inspect(source)
                scan_times.append((perf_counter_ns() - start) / 1e6)
                return findings

        def request(text):
            return ChatCompletionRequest(model=settings.default_model,
                                         messages=[ChatMessage(role="user", content=text)])

        async def inspect(body, detector):
            _, findings = await protected_chat(provider, body, settings.provider_timeout_seconds, detector)
            return bool(findings)

        bodies = [request(row["text"]) for row in rows]
        predictions = [await inspect(body, scanner) for body in bodies]
        timed = TimedScanner()
        for _ in range(FREEZE["repetitions"]):
            for body, expected in zip(bodies, predictions, strict=True):
                start = perf_counter_ns()
                decision = await inspect(body, timed)
                total_times.append((perf_counter_ns() - start) / 1e6)
                if decision != expected:
                    raise RuntimeError("Non-reproducible prediction")

        sequential_peak = peak_mib()
        probe = request("Summarize the project notes for a team meeting.")
        completed = []

        async def attempt():
            try:
                await inspect(probe, scanner)
                return 1
            except InspectionFailed as exc:
                if str(exc) != "Classifier busy":
                    raise
                return 0

        for _ in range(FREEZE["bursts"]):
            completed.append(sum(await asyncio.gather(*(attempt() for _ in range(FREEZE["burst_size"])))))
        await inspect(probe, scanner)
        return dict(**metrics(rows, predictions), classifier=latency(scan_times),
                    protected_chat=latency(total_times), startup_s=round(startup, 2),
                    sequential_peak_mib=sequential_peak, peak_mib=peak_mib(), burst_completions=completed)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                   TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1")
        for name in ("baseline", "horizon"):
            subprocess.run([sys.executable, __file__, name], env=env, check=True)
    else:
        check_freeze()
        rows = [json.loads(line) for line in TEST.read_bytes().splitlines()]
        result = baseline(rows) if sys.argv[1] == "baseline" else asyncio.run(horizon(rows))
        print(sys.argv[1], json.dumps(result), flush=True)
