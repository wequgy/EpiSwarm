"""Gemini Decision 1 behavioral policy implementation (Stage R3.3).

Executes behavioral decision queries through the Gemini Decision 1 API (gemini-decision-1)
with zero output tokens, calibrated probabilities, prompt-hash caching, and offline fallback.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import numpy as np

from episwarm.ai.config import BackendUnavailable, DecisionSource, IncompleteResponse, LLMConfig
from episwarm.packs.behavior import DecisionQuestion
from episwarm.behavior.buckets import AgentBucket, SituationBucket
from episwarm.behavior.cache import DecisionCache
from episwarm.behavior.policy_base import DecisionPolicy
from episwarm.ai.gemini_decision import GeminiDecisionClient, log_decision_to_disk, sample_action


class GeminiDecisionPolicy(DecisionPolicy):
    """Behavioral policy driven by Gemini Decision 1 (gemini-decision-1)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        cache: Optional[DecisionCache] = None,
        model: Optional[str] = None,
        allow_degrade: bool = False,
        budget_cap_usd: Optional[float] = None,
    ):
        super().__init__(cache=cache)
        cfg = LLMConfig.from_env()
        self.allow_degrade = allow_degrade
        self.budget_cap_usd = budget_cap_usd
        self.model_name = model or cfg.gemini_decision_model
        self.client = GeminiDecisionClient(
            api_key=api_key if api_key is not None else cfg.gemini_api_key,
            model=self.model_name,
            allow_degrade=allow_degrade,
            budget_cap_usd=budget_cap_usd,
        )

    def decide(
        self,
        question: DecisionQuestion,
        situation: SituationBucket,
        bucket: AgentBucket,
        context: str = "",
    ) -> Dict[str, float]:
        """Compute probability distribution over question options using gemini-decision-1."""
        self.total_queries += 1

        # Check in-memory / persistent DecisionCache first
        sit_hash = situation.to_hash()
        bkt_hash = bucket.to_hash()
        cached = self.cache.get(self.model_name, question.id, sit_hash, bkt_hash)
        if cached is not None:
            return cached

        # Shared input context describes current epidemiological situation
        input_ctx = (
            f"Epidemiological Situation:\n"
            f"- Health state: {situation.health_state_group}\n"
            f"- Local risk level: {situation.local_risk_level}\n"
            f"- Active measures: {situation.active_measures}\n"
            f"- Household sick: {situation.household_member_sick}\n"
            f"- Additional context: {context}\n"
        )

        # Question specifies agent citizen cohort and choices
        opt_names = [opt if isinstance(opt, str) else getattr(opt, "name", str(opt)) for opt in question.options]
        qid = f"{question.id}_{situation.to_hash()}_{bucket.to_hash()}"

        q_spec = {
            qid: {
                "type": "choice",
                "instructions": (
                    f"Citizen Profile: Age band={bucket.age_band}, Occupation={bucket.occupation_class}, "
                    f"Comorbidity={bucket.has_comorbidity}, Trust={bucket.trust_band}, Risk tolerance={bucket.risk_tolerance_band}. "
                    f"Choose the behavioral action for this citizen under current conditions."
                ),
                "options": opt_names,
            }
        }

        decisions = self.client.make_decisions(input_context=input_ctx, questions=q_spec)
        result = decisions.get(qid)

        if result and not result.fallback and result.probabilities:
            probs = {opt: float(result.probabilities.get(opt, 1e-4)) for opt in opt_names}
            total = sum(probs.values())
            probs = {k: v / total for k, v in probs.items()}
            self.cache.put(
                self.model_name,
                question.id,
                sit_hash,
                bkt_hash,
                probs,
                source=result.source.value if hasattr(result, "source") else DecisionSource.LLM_INDIVIDUAL.value,
                fallback=False,
            )
            return probs

        if not self.allow_degrade:
            raise BackendUnavailable(
                f"Gemini Decision backend failed to produce live probability distribution "
                f"for question '{question.id}' and allow_degrade is False."
            )
        self.fallback_count += 1
        return self._calibrated_fallback_probs(question, situation, bucket)

    def _calibrated_fallback_probs(
        self,
        question: DecisionQuestion,
        situation: SituationBucket,
        bucket: AgentBucket,
    ) -> Dict[str, float]:
        """Empirical fallback prior based on threat level and economic vulnerability."""
        opt_names = [opt if isinstance(opt, str) else getattr(opt, "name", str(opt)) for opt in question.options]
        n_opts = len(opt_names)
        if n_opts == 0:
            return {}
        if n_opts == 1:
            return {opt_names[0]: 1.0}

        # Higher threat and higher vulnerability increase protective choices
        risk_score = 0.8 if situation.local_risk_level in ("high", "critical") else (0.4 if situation.local_risk_level == "medium" else 0.1)
        age_score = 0.7 if "65" in bucket.age_band else 0.3
        protective_weight = min(0.90, max(0.10, 0.5 * risk_score + 0.5 * age_score))

        probs = {}
        for idx, opt in enumerate(opt_names):
            if "isolate" in opt or "stay_home" in opt or "strict" in opt:
                probs[opt] = protective_weight
            elif "routine" in opt or "no" in opt or "maintain" in opt:
                probs[opt] = (1.0 - protective_weight) * 0.7
            else:
                probs[opt] = (1.0 - protective_weight) * 0.3

        total = sum(probs.values())
        if total > 0:
            return {k: v / total for k, v in probs.items()}
        return {opt: 1.0 / n_opts for opt in opt_names}

    def decide_individual_batch(
        self,
        day: int,
        questions: List[DecisionQuestion],
        agent_contexts: List[Dict[str, Any]],
        shared_situation: str,
        job_id: Optional[str] = None,
        storage_dir: Optional[Union[str, Path]] = None,
        rng: Optional[np.random.Generator] = None,
    ) -> Dict[int, Dict[str, str]]:
        """Batch evaluate decisions for triggered agents using individual context and Gemini Decision 1."""
        results: Dict[int, Dict[str, str]] = {}
        pending_questions: Dict[str, Dict[str, Any]] = {}
        lookup_map: Dict[str, Tuple[int, DecisionQuestion, str, Dict[str, Any]]] = {}

        records_to_log: List[Dict[str, Any]] = []

        for ctx in agent_contexts:
            ag_id = ctx["agent_id"]
            results[ag_id] = {}
            for q in questions:
                opt_names = [opt if isinstance(opt, str) else getattr(opt, "name", str(opt)) for opt in q.options]
                ctx_hash = hashlib.sha256(
                    f"{ctx['persona']}_{ctx['memory']}_{shared_situation}_{q.id}".encode("utf-8")
                ).hexdigest()[:16]

                # Check cache
                cached = self.cache.get(self.model_name, q.id, ctx_hash, str(ag_id))
                if cached is not None:
                    action = sample_action(cached, rng)
                    results[ag_id][q.id] = action
                    if storage_dir:
                        records_to_log.append({
                            "agent_id": ag_id,
                            "day": day,
                            "trigger": ctx.get("trigger", "unspecified"),
                            "question": q.id,
                            "context_hash": ctx_hash,
                            "option_probabilities": cached,
                            "sampled_action": action,
                            "backend": f"cache:{self.model_name}",
                        })
                else:
                    qid = f"ag_{ag_id}_{q.id}_{ctx_hash}"
                    pending_questions[qid] = {
                        "type": "choice",
                        "instructions": (
                            f"{ctx['persona']}\n"
                            f"Recent Events: {ctx['memory']}\n"
                            f"Decision Required: {q.plain_instructions}"
                        ),
                        "options": opt_names,
                    }
                    lookup_map[qid] = (ag_id, q, ctx_hash, ctx)

        if pending_questions:
            api_results = self.client.make_decisions(
                input_context=shared_situation,
                questions=pending_questions,
            )
            for qid, (ag_id, q, ctx_hash, ctx) in lookup_map.items():
                res = api_results.get(qid)
                opt_names = [opt if isinstance(opt, str) else getattr(opt, "name", str(opt)) for opt in q.options]

                if res and not res.fallback and res.probabilities:
                    probs = {opt: float(res.probabilities.get(opt, 1e-4)) for opt in opt_names}
                    total = sum(probs.values())
                    probs = {k: v / total for k, v in probs.items()}
                    src_tag = res.source.value if hasattr(res, "source") else DecisionSource.LLM_INDIVIDUAL.value
                    self.cache.put(self.model_name, q.id, ctx_hash, str(ag_id), probs, source=src_tag, fallback=False)
                else:
                    if not self.allow_degrade:
                        raise IncompleteResponse(
                            f"Missing or fallback response for question '{qid}' in decide_individual_batch."
                        )
                    probs = {opt: 1.0 / len(opt_names) for opt in opt_names}
                    src_tag = DecisionSource.DEGRADED.value

                action = sample_action(probs, rng)
                results[ag_id][q.id] = action

                if storage_dir:
                    records_to_log.append({
                        "agent_id": ag_id,
                        "day": day,
                        "trigger": ctx.get("trigger", "unspecified"),
                        "question": q.id,
                        "context_hash": ctx_hash,
                        "option_probabilities": probs,
                        "sampled_action": action,
                        "backend": res.provenance if res else self.model_name,
                        "source": src_tag,
                    })

        if storage_dir and records_to_log:
            from episwarm.ai.gemini_decision import log_decisions_batch_to_disk
            log_decisions_batch_to_disk(storage_dir, day, records_to_log)

        return results
