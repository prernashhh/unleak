"""Synthetic credential shapes only."""

from time import perf_counter

import pytest

from app.detection.credentials import CredentialDetector
from app.detection.schemas import DetectionInput
from app.detection.service import DetectionService, DetectorRegistry

GITHUB = "ghp_" + "Z" * 36
AWS = "AKIA" + "X" * 16


def inspect(*messages):
    registry = DetectorRegistry()
    registry.register(CredentialDetector())
    source = DetectionInput(direction="request", messages=messages)
    return DetectionService(registry).inspect(source, required=("credential",))


@pytest.mark.parametrize(("category", "prefix", "value", "suffix"), [
    ("API_KEY", "", "sv_live_deadbeef_" + "X" * 43, ""),
    ("API_KEY", "", "sk-" + "x" * 20, ""),
    ("API_KEY", "", "sk-proj-" + "a_B-" * 30, ""),
    ("API_KEY", "", "gsk_" + "Z" * 52, ""),
    ("AWS_ACCESS_KEY", "", AWS, ""),
    ("AWS_ACCESS_KEY", "", "ASIA" + "0" * 16, ""),
    *(("GITHUB_TOKEN", "", "gh" + kind + "_" + "X" * 36, "") for kind in "pousr"),
    ("GITHUB_TOKEN", "", "github_pat_" + "X_" * 41, ""),
    ("BEARER_TOKEN", "Authorization: bEaReR\t", "fake.jwt.signature", ""),
    ("BEARER_TOKEN", "Bearer ", "A" * 4096 + "==", ""),
    ("PRIVATE_KEY", "", "-----BEGIN PRIVATE KEY-----", ""),
    ("PRIVATE_KEY", "", "-----BEGIN OPENSSH PRIVATE KEY-----", ""),
    ("PRIVATE_KEY", "", "-----BEGIN RSA PRIVATE KEY-----", ""),
    ("PASSWORD", ' "password": "', "synthetic spaced value", '"'),
    ("PASSWORD", "PASSWD = '", "p!", "'"),
    ("PASSWORD", "pwd=", "fake!123", ";"),
    ("PASSWORD", "password=", "x" * 256, ""),
])
def test_spans_and_privacy(category, prefix, value, suffix, caplog):
    before = "🙂 " + prefix
    finding, = inspect("safe", before + value + suffix)
    assert (finding.message_index, finding.start, finding.end) == (1, len(before), len(before + value))
    assert finding.category == category
    critical = category in {"API_KEY", "GITHUB_TOKEN", "PRIVATE_KEY"}
    assert finding.severity == ("critical" if critical else "high")
    assert 0.8 <= finding.confidence <= 1
    assert value not in finding.model_dump_json() + caplog.text + repr(finding)


@pytest.mark.parametrize("text", [
    "password reset instructions", "my_password=synthetic", "password==test",
    "pwd=null", "password=$ENV_VAR", "password=******", 'password=""',
    "password=" + "x" * 257, 'password="' + "x" * 257 + '"',
    "Bearer token", "Bearer " + "x" * 4097, "notBearer abcdefghijk",
    "-----BEGIN PUBLIC KEY-----", "-----END RSA PRIVATE KEY-----",
    "x" + AWS, AWS + "X", AWS[:-1], GITHUB[:-1], GITHUB + "_",
    "sk-" + "a" * 19, "sk-" + "a" * 201, "sv_live_deadbeef_" + "A" * 42,
])
def test_negative_boundaries(text):
    assert inspect(text) == ()


def test_repeated_and_overlapping_spans():
    text = f'password="Bearer {GITHUB}" {AWS} {AWS}'
    results = inspect(text, "Bearer " + GITHUB)
    assert results == inspect(text, "Bearer " + GITHUB)
    assert [(f.message_index, f.category) for f in results] == [
        (0, "PASSWORD"), (0, "GITHUB_TOKEN"), (0, "AWS_ACCESS_KEY"),
        (0, "AWS_ACCESS_KEY"), (1, "GITHUB_TOKEN"),
    ]
    assert results[0].start < results[1].start < results[1].end == results[0].end
    assert results[2].end < results[3].start


def test_large_near_misses_are_bounded():
    text = ("Bearer " + "x" * 4097 + " password=" + "y" * 257 + " sk-" + "z" * 201 + " ") * 56
    started = perf_counter()
    assert inspect(text) == ()
    assert perf_counter() - started < 2


@pytest.mark.parametrize("label,value", [("pwd", "9"), ("password", "Q!"), ("passwd", "5z?")])
def test_short_bare_assignment(label, value):
    prefix = f"{label} = "
    finding, = inspect(prefix + value + ";")
    assert (finding.category, finding.start, finding.end) == ("PASSWORD", len(prefix), len(prefix + value))


def test_short_prose_and_placeholders():
    assert inspect("password: yes", "pwd=***", "passwd: off", "password=$X") == ()
