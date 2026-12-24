"""Offline evaluator guardrails. No model downloads or dataset access."""

import hashlib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.detection.onnx import LIMIT, encode, verify


def test_token_limit_counts_special_tokens():
    tokenizer = Mock()
    tokenizer.encode.return_value = SimpleNamespace(ids=range(LIMIT))
    assert len(encode(tokenizer, "sample").ids) == LIMIT
    for length in (LIMIT + 1, 2, 0):
        tokenizer.encode.return_value = SimpleNamespace(ids=range(length))
        with pytest.raises(ValueError, match="token limits"):
            encode(tokenizer, "sample")


@pytest.mark.parametrize("value", ["", "  ", None, "a" * 16385])
def test_reject_invalid_input_before_tokenization(value):
    tokenizer = Mock()
    with pytest.raises(ValueError, match="Invalid or oversized"):
        encode(tokenizer, value)
    tokenizer.encode.assert_not_called()


def test_missing_or_changed_file_fails_before_loading(tmp_path):
    path = tmp_path / "fixture"
    digest = hashlib.sha256(b"fixture").hexdigest()
    with pytest.raises(ValueError, match="Missing"):
        verify(path, digest)
    path.write_bytes(b"fixture")
    verify(path, digest)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        verify(path, digest)
