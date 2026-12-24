"""Bounded credential heuristics. Only span metadata leaves the scanner."""

import re
from typing import Literal, NamedTuple

from app.detection.schemas import DetectionInput, Finding


class _Rule(NamedTuple):
    category: str
    severity: Literal["high", "critical"]
    confidence: float
    pattern: re.Pattern[str]


def _token(body: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w-])(" + body + r")(?![\w-])")


_PASSWORD = (
    r"""(?i)(?<!\w)["']?(?:password|passwd|pwd)["']?[ \t]{0,16}[:=][ \t]{0,16}"""
)

# Group 1 is the finding, excluding labels and delimiters. Specific formats
# precede contextual rules so a token in a Bearer header has one primary type.
_RULES = (
    _Rule("AWS_ACCESS_KEY", "high", 0.99, _token(r"(?:AKIA|ASIA)[A-Z0-9]{16}")),
    _Rule("GITHUB_TOKEN", "critical", 0.99, _token(
        r"(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82})"
    )),
    _Rule("API_KEY", "critical", 0.98, _token(
        r"(?:sv_live_[0-9a-f]{8}_[A-Za-z0-9_-]{43}|gsk_[A-Za-z0-9]{32,64}|sk-[A-Za-z0-9_-]{20,200})"
    )),
    _Rule("PRIVATE_KEY", "critical", 0.99, re.compile(
        r"(?<!-)(-----BEGIN (?:(?:RSA|EC|DSA|OPENSSH|ENCRYPTED) )?PRIVATE KEY-----)(?!-)"
    )),
    _Rule("BEARER_TOKEN", "high", 0.90, re.compile(
        r"(?i:\bBearer)[ \t]{1,16}([A-Za-z0-9._~+/-]{8,4096}={0,2})(?![\w.~+/=-])"
    )),
    _Rule("PASSWORD", "high", 0.85, re.compile(_PASSWORD + r'"([^"\r\n]{1,256})"')),
    _Rule("PASSWORD", "high", 0.85, re.compile(_PASSWORD + r"'([^'\r\n]{1,256})'")),
    # Short bare values need a digit or punctuation, not just a prose word.
    _Rule("PASSWORD", "high", 0.75, re.compile(
        _PASSWORD + r"""(?![=$<{*])((?![a-z]{1,3}(?=$|[\s,;}\]]))[^\s"',;}\]]{1,3})(?=$|[\s,;}\]])"""
    )),
    _Rule("PASSWORD", "high", 0.80, re.compile(
        _PASSWORD + r"""(?![=$<{*]|(?:null|none|true|false)\b)([^\s"',;}\]]{4,256})(?=$|[\s,;}\]])"""
    )),
)


class CredentialDetector:
    name = "credential"
    categories = frozenset(rule.category for rule in _RULES)

    def detect(self, source: DetectionInput) -> list[Finding]:
        findings = []
        for index, message in enumerate(source.messages):
            spans = {}
            for rule in _RULES:
                for match in rule.pattern.finditer(message.get_secret_value()):
                    spans.setdefault(match.span(1), rule)
            # Keep distinct overlapping evidence, longest first at a shared start.
            for start, end in sorted(spans, key=lambda span: (span[0], -span[1])):
                rule = spans[start, end]
                findings.append(Finding(
                    detector=self.name, category=rule.category, severity=rule.severity,
                    confidence=rule.confidence, message_index=index, start=start, end=end,
                ))
        return findings
