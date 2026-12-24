"""Local ONNX inference. Only the separate preparation command downloads files."""

import hashlib
from pathlib import Path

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
    if not isinstance(text, str) or not text.strip() or len(text) > 16384:
        raise ValueError("Invalid or oversized input")
    encoded = tokenizer.encode(text)
    if not 2 < len(encoded.ids) <= LIMIT:
        raise ValueError("Input outside model token limits")
    return encoded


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
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.log_severity_level = 4
    session = ort.InferenceSession(str(paths[".onnx"]), options, providers=["CPUExecutionProvider"])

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


def load_horizon():
    paths = {}
    for remote, digest in HORIZON[2].items():
        path = ROOT / "artifacts" / "horizon" / Path(remote).name
        verify(path, digest)
        paths[path.suffix] = path
    predict = load_logits(paths)
    predict("local readiness check")
    return predict
