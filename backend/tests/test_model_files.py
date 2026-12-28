import hashlib

import pytest

from app.detection import onnx


@pytest.fixture
def artifacts(tmp_path, monkeypatch):
    folder = tmp_path / "artifacts" / "horizon"
    folder.mkdir(parents=True)
    (folder / "tokenizer.json").write_bytes(b"tokenizer")
    (folder / "model_quantized.ort").write_bytes(b"model")
    (folder / "model_quantized.ort.sha256").write_text(hashlib.sha256(b"model").hexdigest())
    monkeypatch.setattr(onnx, "ROOT", tmp_path)
    monkeypatch.setitem(onnx.HORIZON[2], "tokenizer.json", hashlib.sha256(b"tokenizer").hexdigest())
    loaded = []
    monkeypatch.setattr(onnx, "load_logits", lambda paths: loaded.append(paths) or (lambda text: (0.0, 0.0)))
    return folder, loaded


def test_converted_model_is_preferred(artifacts):
    folder, loaded = artifacts
    onnx.load_horizon()
    assert loaded == [{".json": folder / "tokenizer.json", ".ort": folder / "model_quantized.ort"}]


@pytest.mark.parametrize("name", ["tokenizer.json", "model_quantized.ort", "model_quantized.ort.sha256"])
@pytest.mark.parametrize("damage", ["altered", "missing"])
def test_damaged_files_are_refused(artifacts, name, damage):
    folder, loaded = artifacts
    if damage == "altered":
        (folder / name).write_bytes(b"altered")
    else:
        (folder / name).unlink()
    # Without the converted model the loader needs the pinned original, which is absent too.
    with pytest.raises((ValueError, OSError)):
        onnx.load_horizon()
    assert not loaded
