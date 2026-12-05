"""Reproduction test R-4: LLM silent fallbacks and cache poisoning (Phase R5-A)."""

from pathlib import Path
import pytest

from episwarm.ai.gemini_decision import GeminiDecisionClient
from episwarm.behavior.buckets import AgentBucket, SituationBucket
from episwarm.behavior.cache import DecisionCache
from episwarm.behavior.policy_gemini_decision import GeminiDecisionPolicy
from episwarm.behavior.policy_jev import JevPolicy
from episwarm.packs.behavior import DecisionQuestion
from tests.fakes.fake_decision_server import FakeDecisionServer


def _sample_question() -> DecisionQuestion:
    from episwarm.packs.behavior import QuestionEffect
    return DecisionQuestion(
        id="mask_wearing",
        plain_instructions="Choose mask behavior.",
        options=["always", "sometimes", "never"],
        trigger="state_change",
        effect=QuestionEffect(target="mask_protection", option_values={"always": 1.0, "sometimes": 0.5, "never": 0.0}),
    )


def _sample_bucket() -> AgentBucket:
    return AgentBucket(
        age_band="30-49",
        occupation_class="office",
        has_comorbidity=False,
        trust_band="medium",
        risk_tolerance_band="medium",
    )


def _sample_situation() -> SituationBucket:
    return SituationBucket(
        health_state_group="susceptible",
        local_risk_level="medium",
        active_measures="none",
        household_member_sick=False,
    )


def test_r4_no_cache_poisoning_from_degraded_to_strict(tmp_path: Path):
    """Run allow_degrade=True against dead/missing key, then strict allow_degrade=False must NOT get cached fallback."""
    cache_dir = tmp_path / "disk_cache"
    q_spec = {"q1": {"type": "choice", "instructions": "Pick", "options": ["yes", "no"]}}

    # Step 1: Degraded client runs with no key -> produces fallback
    degraded_client = GeminiDecisionClient(api_key=None, cache_dir=cache_dir, allow_degrade=True)
    res_deg = degraded_client.make_decisions("context_poison_test", q_spec, use_cache=True)
    assert res_deg["q1"].fallback is True

    # Step 2: Strict client runs same prompt with allow_degrade=False -> MUST raise, never silently return fallback
    strict_client = GeminiDecisionClient(api_key=None, cache_dir=cache_dir, allow_degrade=False)
    with pytest.raises(RuntimeError):
        strict_client.make_decisions("context_poison_test", q_spec, use_cache=True)


def test_r4_jev_policy_does_not_silently_fallback_to_rule(tmp_path: Path):
    """JevPolicy with missing key or 500 server must raise, not silently delegate to RulePolicy."""
    cache = DecisionCache(db_path=tmp_path / "jev_cache.db")
    with FakeDecisionServer(mode="500") as srv:
        policy = JevPolicy(api_key="fake-key", api_url=f"{srv.base_url}/v1/systemone", cache=cache)
        with pytest.raises(Exception):
            policy.decide(_sample_question(), _sample_situation(), _sample_bucket(), context="test")


def test_r4_decide_individual_batch_raises_on_missing_answer(tmp_path: Path, monkeypatch):
    """decide_individual_batch must raise when API response omits a question, not assign uniform 1/N."""
    cache = DecisionCache(db_path=tmp_path / "ind_cache.db")
    policy = GeminiDecisionPolicy(api_key="fake-key", cache=cache, allow_degrade=False)
    # Force client.make_decisions to return empty dict (missing answer)
    monkeypatch.setattr(policy.client, "make_decisions", lambda *a, **kw: {})

    with pytest.raises(Exception):
        policy.decide_individual_batch(
            day=0,
            questions=[_sample_question()],
            agent_contexts=[{"agent_id": 1, "persona": "Adult", "memory": "None", "trigger": "init"}],
            shared_situation="Day 0",
        )


def test_r4_client_init_does_not_swallow_sdk_errors(monkeypatch):
    """If SDK client creation fails, reason must surface (auth_failed / init error), not swallowed _client=None."""
    from google import genai

    def _boom(*args, **kwargs):
        raise ValueError("Invalid API key format: auth_failed")

    monkeypatch.setattr(genai, "Client", _boom)
    client = GeminiDecisionClient(api_key="bad-key", allow_degrade=False)
    with pytest.raises(Exception, match="auth_failed"):
        client.make_decisions("ctx", {"q1": {"type": "choice", "instructions": "x", "options": ["a", "b"]}})


def test_r4_parse_api_response_raises_on_missing_question():
    """_parse_api_response must raise when an answer is missing, not silently fall back per question."""
    client = GeminiDecisionClient(api_key="fake", allow_degrade=False)

    class _EmptyResp:
        answers = {}
        results = {}

    with pytest.raises(Exception):
        client._parse_api_response(_EmptyResp(), {"q_missing": {"type": "choice", "options": ["a", "b"]}})
