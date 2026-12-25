"""Deterministic policy decisions over synthetic metadata only."""

from datetime import UTC, datetime, timedelta
from itertools import permutations, product
from uuid import UUID

import pytest

from app.detection.schemas import Finding
from app.policies.evaluation import evaluate_policies
from app.policies.schemas import PolicyConfig, StoredPolicy

WORKSPACE = UUID(int=100)
NOW = datetime(2026, 1, 1, tzinfo=UTC)
PII = Finding(detector="pii", category="PERSON", severity="medium", confidence=0.8,
              message_index=1, start=0, end=4)
KEY = Finding(detector="credential", category="API_KEY", severity="critical", confidence=0.98,
              message_index=0, start=3, end=30)
THREAT = Finding(detector="injection", category="PROMPT_INJECTION", severity="high",
                 confidence=0.5, message_index=1)


def policy(i=1, workspace=WORKSPACE, created=NOW, **config):
    return StoredPolicy(id=UUID(int=i), workspace_id=workspace, created_at=created,
                        config=PolicyConfig(name=f"policy-{i}", **config))


@pytest.mark.parametrize("actions", list(product(("allow", "redact", "block"), repeat=3)))
def test_all_three_policy_conflicts(actions):
    policies = [policy(i, priority=i, pii={"action": action}) for i, action in enumerate(actions, 1)]
    expected = "block" if "block" in actions else "redact" if "redact" in actions else "allow"
    for ordering in permutations(policies):
        result = evaluate_policies(WORKSPACE, ordering, [PII, PII])
        assert result.action == expected
        assert result.matched_policy_ids == tuple(p.id for p in policies)
        assert result.reason_codes == tuple(dict.fromkeys(f"pii_{a}" for a in actions))
        assert result.redaction_findings == ((PII,) if expected == "redact" else ())


def test_attribution_order_and_mixed_categories():
    early = policy(4, priority=0, pii={"action": "allow"}, injection={"action": "allow"})
    first = policy(1)
    second = policy(2)
    later = policy(3, created=NOW + timedelta(seconds=1))
    for order in permutations([first, second, later, early]):
        result = evaluate_policies(WORKSPACE, order, [THREAT, PII, KEY])
        assert result.action == "block"
        assert result.matched_policy_ids == (early.id, first.id, second.id, later.id)
        assert result.reason_codes == ("credential_block", "pii_allow", "injection_allow",
                                       "pii_redact", "injection_block")
        assert result.redaction_findings == ()


@pytest.mark.parametrize(("threshold", "confidence", "expected"), [
    (0.0, 0.0, "block"), (0.5, 0.499999, "allow"), (0.5, 0.5, "block"),
    (0.5, 0.500001, "block"), (1.0, 0.99, "allow"), (1.0, 1.0, "block"),
])
def test_inclusive_threshold(threshold, confidence, expected):
    finding = THREAT.model_copy(update={"confidence": confidence})
    result = evaluate_policies(WORKSPACE, [policy(injection={"threshold": threshold})], [finding])
    assert result.action == expected
    assert result.reason_codes == (("injection_block",) if expected == "block" else ("no_match",))


def test_default_threshold_and_conflicting_allow():
    permissive = policy(2, priority=0, injection={"action": "allow"})
    result = evaluate_policies(WORKSPACE, [permissive, policy()], [THREAT])
    assert result.action == "block"
    assert result.reason_codes == ("injection_allow", "injection_block")


def test_redaction_only_includes_applicable_spans():
    rules = policy(credential={"action": "redact"}, pii={"action": "allow"})
    result = evaluate_policies(WORKSPACE, [rules], [PII, KEY, KEY])
    assert result.redaction_findings == (KEY,)
    assert result.action == "redact"
    both = policy(2, credential={"action": "redact"})
    result = evaluate_policies(WORKSPACE, [rules, both], [PII, KEY])
    assert result.redaction_findings == (KEY, PII)


def test_disabled_rules_and_clean_input():
    active = policy(credential={"enabled": False}, injection={"enabled": False})
    inactive = policy(2, is_enabled=False)
    for findings in ([], [KEY, THREAT]):
        result = evaluate_policies(WORKSPACE, [inactive, active], findings)
        assert result.action == "allow"
        assert result.reason_codes == ("no_match",)
        assert not result.matched_policy_ids


def test_only_response_policies_apply_to_output():
    ignored = policy(inspect_response=False)
    active = policy(2, credential={"action": "redact"})
    result = evaluate_policies(WORKSPACE, [ignored, active], [KEY], direction="response")
    assert result.action == "redact"
    assert result.matched_policy_ids == (active.id,)
    assert evaluate_policies(WORKSPACE, [ignored], [], direction="response").action == "block"


@pytest.mark.parametrize("policies", [
    None, [], [policy(is_enabled=False)], [policy(), policy()], [None],
    [policy(workspace=UUID(int=101))], [policy(), policy(2, workspace=UUID(int=101))],
    [policy().model_copy(update={"config": PolicyConfig(name="bad").model_copy(update={"priority": -1})})],
])
def test_unusable_policy_sets_block_even_clean_requests(policies):
    result = evaluate_policies(WORKSPACE, policies, [])
    assert result.action == "block"
    assert not result.matched_policy_ids and not result.redaction_findings
    assert result.reason_codes in (("invalid_policy",), ("no_enabled_policy",))


@pytest.mark.parametrize("findings", [
    None, [None], [PII.model_copy(update={"category": "API_KEY"})],
    [THREAT.model_copy(update={"confidence": float("nan")})],
    [KEY.model_copy(update={"start": None, "end": None})],
])
def test_unusable_findings_never_return_allow(findings):
    result = evaluate_policies(WORKSPACE, [policy()], findings)
    assert result.action == "block"
    assert result.reason_codes == ("invalid_findings",)
