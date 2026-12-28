"""Local ONNX inference. Only the separate preparation command downloads files."""

import hashlib
from pathlib import Path

from app.detection.service import InputTooLong

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 2048
HORIZON = (
    "Horizon-Labs/prompt-injection-guard-small",
    "e06f9626dc214338093993e1ac7a6bc687b1a555",
    {
        "tokenizer.json": "d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1",
        "onnx/model_quantized.onnx": "5e4511b71f5010358ea714c3dd829187f3c11f3dbbf7f59bf5746b74ed804ef7",
    },
)


def verify(path, digest):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing local artifact")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Artifact integrity check failed")


def encode(tokenizer, text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Invalid or oversized input")
    if len(text) > 16384:
        raise InputTooLong("Invalid or oversized input")
    encoded = tokenizer.encode(text)
    if len(encoded.ids) > LIMIT:
        raise InputTooLong("Input outside model token limits")
    if len(encoded.ids) <= 2:
        raise ValueError("Input outside model token limits")
    return encoded


def session_options():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.log_severity_level = 4
    return options


def load_logits(paths):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    config = Tokenizer.from_file(str(paths[".json"]))
    config.truncation = None
    config.padding = None
    tokenizer = config.compile()
    if len(tokenizer.encode(" hello" * (LIMIT + 1)).ids) <= LIMIT:
        raise ValueError("Tokenizer silently truncated the length probe")
    options = session_options()
    model = paths.get(".ort")
    if model:
        # Read weights from the mapped file. Prepacking would copy them into private memory.
        for key in ("use_memory_mapped_ort_model", "use_ort_model_bytes_for_initializers", "disable_prepacking"):
            options.add_session_config_entry("session." + key, "1")
    session = ort.InferenceSession(str(model or paths[".onnx"]), options, providers=["CPUExecutionProvider"])

    def predict(text):
        tokens = encode(tokenizer, text)
        logits, = session.run(["logits"], {
            "input_ids": np.asarray([tokens.ids], dtype=np.int64),
            "attention_mask": np.asarray([tokens.attention_mask], dtype=np.int64),
        })
        if logits.shape != (1, 2) or not np.isfinite(logits).all():
            raise ValueError("Invalid logits")
        return float(logits[0, 0]), float(logits[0, 1])

    return predict


def pinned_paths():
    paths = {}
    for remote, digest in HORIZON[2].items():
        path = ROOT / "artifacts" / "horizon" / Path(remote).name
        verify(path, digest)
        paths[path.suffix] = path
    return paths


def convert():
    """Write the memory-mappable model beside the verified original. For image builds."""
    import onnxruntime as ort

    source = pinned_paths()[".onnx"]
    target = source.with_suffix(".ort")
    options = session_options()
    # Keep the saved graph portable across CPUs.
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    options.optimized_model_filepath = str(target)
    options.add_session_config_entry("session.save_model_format", "ORT")
    ort.InferenceSession(str(source), options, providers=["CPUExecutionProvider"])
    with target.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    Path(f"{target}.sha256").write_text(digest, encoding="ascii")


def mapped_paths():
    """The converted bytes differ per build, so their digest is recorded by that build."""
    folder = ROOT / "artifacts" / "horizon"
    tokenizer, model = folder / "tokenizer.json", folder / "model_quantized.ort"
    verify(tokenizer, HORIZON[2]["tokenizer.json"])
    verify(model, Path(f"{model}.sha256").read_text(encoding="ascii").strip())
    return {".json": tokenizer, ".ort": model}


def load_horizon():
    converted = (ROOT / "artifacts" / "horizon" / "model_quantized.ort").exists()
    predict = load_logits(mapped_paths() if converted else pinned_paths())
    predict("local readiness check")
    return predict


if __name__ == "__main__":
    convert()
