"""Bounded, local request inspection with the pinned Horizon Small classifier."""

import asyncio
import math
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import monotonic

from app.detection.onnx import load_horizon
from app.detection.schemas import DetectionInput, Finding
from app.detection.service import DetectionService, DetectorRegistry, InspectionFailed


class InjectionDetector:
    name = "injection"
    categories = frozenset({"PROMPT_INJECTION"})

    def __init__(self, logits: Callable[[str], tuple[float, float]], timeout: float):
        self.logits = logits
        self.timeout = timeout

    def detect(self, source: DetectionInput) -> list[Finding]:
        deadline = monotonic() + self.timeout
        findings = []
        for index, message in enumerate(source.messages):
            if monotonic() >= deadline:
                raise InspectionFailed("Inspection deadline exceeded")
            safe, injection = self.logits(message.get_secret_value())
            if not math.isfinite(safe) or not math.isfinite(injection):
                raise InspectionFailed("Invalid model output")
            # Inclusive class-1 softmax threshold of 0.5, exactly as evaluated.
            if injection >= safe:
                findings.append(Finding(
                    detector=self.name, category="PROMPT_INJECTION", severity="high",
                    confidence=1 / (1 + math.exp(safe - injection)), message_index=index,
                ))
        return findings


class InjectionScanner:
    def __init__(self, concurrency: int, timeout: float):
        try:
            logits = load_horizon()
        except Exception:
            logits = None
        if logits is None:
            raise InspectionFailed("Required classifier unavailable")
        registry = DetectorRegistry()
        registry.register(InjectionDetector(logits, timeout))
        self.service = DetectionService(registry)
        self.timeout = timeout
        self.slots = BoundedSemaphore(concurrency)
        self.pool = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="horizon")

    async def inspect(self, source: DetectionInput) -> tuple[Finding, ...]:
        if not self.slots.acquire(blocking=False):
            raise InspectionFailed("Classifier busy")
        try:
            job = self.pool.submit(self.service.inspect, source, required=("injection",))
        except RuntimeError:
            self.slots.release()
            raise InspectionFailed("Classifier unavailable") from None
        # A timed-out or cancelled await cannot stop native CPU work. Keep its
        # slot until the underlying worker actually exits, with no backlog.
        job.add_done_callback(lambda _: self.slots.release())
        try:
            return await asyncio.wait_for(asyncio.wrap_future(job), self.timeout)
        except TimeoutError:
            raise InspectionFailed("Classifier deadline exceeded") from None

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
