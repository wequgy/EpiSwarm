"""TypeSafe AI Jev (SystemOne) decision policy implementation (strict, no silent fallback)."""

from typing import Dict, Optional
import requests

from episwarm.ai.config import BackendUnavailable, DecisionSource, LLMConfig
from episwarm.packs.behavior import DecisionQuestion
from episwarm.behavior.buckets import AgentBucket, SituationBucket
from episwarm.behavior.policy_base import DecisionPolicy


class JevPolicy(DecisionPolicy):
    """TypeSafe AI Jev decision model predicting probabilistic policy choices."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
        cache=None,
    ):
        super().__init__(cache)
        cfg = LLMConfig.from_env()
        self.api_key = (api_key if api_key is not None else cfg.typesafe_api_key).strip()
        self.api_url = (api_url or cfg.typesafe_api_url).strip()
        self.model = model or cfg.typesafe_model

    def decide(
        self,
        question: DecisionQuestion,
        situation: SituationBucket,
        bucket: AgentBucket,
        context: str = "",
    ) -> Dict[str, float]:
        self.total_queries += 1
        sit_hash = situation.to_hash()
        buck_hash = bucket.to_hash()

        cached = self.cache.get("jev", question.id, sit_hash, buck_hash, source=DecisionSource.LLM_INDIVIDUAL.value)
        if cached:
            return cached

        if not self.api_key:
            raise BackendUnavailable(
                "TYPESAFE_API_KEY is not configured for JevPolicy.",
                error_code="missing_key",
            )

        prompt_text = (
            f"Context: {context}\n"
            f"Individual Profile: Age group {bucket.age_band}, occupation {bucket.occupation_class}, "
            f"chronic condition: {'yes' if bucket.has_comorbidity else 'no'}, trust level: {bucket.trust_band}, risk tolerance: {bucket.risk_tolerance_band}.\n"
            f"Current Situation: Health status: {situation.health_state_group}, local outbreak level: {situation.local_risk_level}, "
            f"active public health measures: {situation.active_measures}, household member ill: {'yes' if situation.household_member_sick else 'no'}.\n"
            f"Decision Instruction: {question.plain_instructions}"
        )

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "question": prompt_text,
            "options": question.options,
        }

        try:
            resp = requests.post(self.api_url, json=payload, headers=headers, timeout=8)
        except requests.Timeout as exc:
            raise BackendUnavailable(f"Jev endpoint timed out: {exc}", error_code="timeout") from exc
        except requests.RequestException as exc:
            raise BackendUnavailable(f"Jev network request failed: {exc}", error_code="network") from exc

        if resp.status_code == 401:
            raise BackendUnavailable("Jev API authentication failed (HTTP 401).", error_code="auth_failed")
        if resp.status_code == 404:
            raise BackendUnavailable(f"Jev model or endpoint not found (HTTP 404): {self.api_url}", error_code="model_not_found")
        if resp.status_code == 429:
            raise BackendUnavailable("Jev API rate limit exceeded (HTTP 429).", error_code="rate_limited")
        if resp.status_code != 200:
            raise BackendUnavailable(f"Jev API returned HTTP {resp.status_code}: {resp.text[:200]}", error_code="unexpected_response")

        try:
            data = resp.json()
        except Exception as exc:
            raise BackendUnavailable(f"Jev API returned malformed JSON: {exc}", error_code="unexpected_response") from exc

        probs_raw = data.get("probabilities", {})
        if not isinstance(probs_raw, dict) or not all(opt in probs_raw for opt in question.options):
            raise BackendUnavailable(
                f"Jev API response missing required option probabilities for '{question.id}'.",
                error_code="unexpected_response",
            )

        probs = {opt: float(probs_raw[opt]) for opt in question.options}
        tot = sum(probs.values())
        if tot <= 0:
            raise BackendUnavailable("Jev API returned zero-sum probabilities.", error_code="unexpected_response")
        probs = {k: v / tot for k, v in probs.items()}

        src = DecisionSource.TEST_FAKE.value if data.get("source") == "TEST_FAKE" else DecisionSource.LLM_INDIVIDUAL.value
        self.cache.put("jev", question.id, sit_hash, buck_hash, probs, source=src)
        return probs
