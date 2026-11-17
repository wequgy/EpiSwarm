"""Behavior policy factory supporting hierarchical selection: Jev -> Local -> Rule."""

import logging
import os
import requests
from typing import Optional, Tuple

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from episwarm.behavior.policy_base import DecisionPolicy
from episwarm.behavior.policy_rules import RulePolicy
from episwarm.behavior.policy_jev import JevPolicy
from episwarm.behavior.policy_local import LocalLogprobPolicy
from episwarm.behavior.policy_gemini_decision import GeminiDecisionPolicy
from episwarm.behavior.cache import DecisionCache

logger = logging.getLogger(__name__)


VALID_BEHAVIOR_MODES = {"none", "rule", "student", "decision_model", "full_agent"}


def create_decision_policy(
    preferred_mode: str = "auto",
    cache: Optional[DecisionCache] = None,
    allow_degrade: bool = False,
) -> Tuple[DecisionPolicy, str]:
    """Select and instantiate behavioral decision policy according to explicit modes.

    Supported explicit modes:
    - none: No behavior adjustments (RulePolicy baseline)
    - rule: Deterministic demographic rule policy
    - student: Distilled student decision policy
    - decision_model: Gemini Decision 1 / Jev closed-set probability engine
    - full_agent: Deliberative reasoning agent

    Fail-fast guarantee (T1):
    If requested mode is unavailable and allow_degrade is False, raises RuntimeError immediately.
    If allow_degrade is True, logs a warning and degrades to 'rule (degraded)'.

    Returns:
        policy: instantiated DecisionPolicy
        backend_name: string identifier of selected active backend
    """
    cache = cache or DecisionCache()
    raw_mode = (preferred_mode or "rule").strip().lower()

    # Map legacy aliases
    if raw_mode in ("llm", "decision", "decision_1", "gemini_decision", "gemini"):
        mode = "decision_model"
    elif raw_mode in ("auto",):
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        jev_key = os.getenv("TYPESAFE_API_KEY", "").strip()
        if gemini_key or jev_key:
            mode = "decision_model"
        else:
            mode = "rule"
    else:
        mode = raw_mode

    if mode not in VALID_BEHAVIOR_MODES:
        raise ValueError(
            f"Invalid behavior mode '{preferred_mode}'. Must be one of: {sorted(VALID_BEHAVIOR_MODES)}."
        )

    # 1. Mode: none or rule
    if mode in ("none", "rule"):
        return RulePolicy(cache=cache), mode

    # 2. Mode: student
    if mode == "student":
        local_url = (os.getenv("LOCAL_LLM_BASE_URL", "").strip() or "http://localhost:11434").rstrip("/")
        local_reachable = False
        try:
            resp = requests.get(f"{local_url}/api/tags", timeout=1)
            if resp.status_code == 200:
                local_reachable = True
        except Exception:
            try:
                resp = requests.get(f"{local_url}/v1/models", timeout=1)
                if resp.status_code == 200:
                    local_reachable = True
            except Exception:
                pass

        if local_reachable:
            logger.info("Instantiating LocalLogprobPolicy as 'student' backend.")
            return LocalLogprobPolicy(base_url=local_url, cache=cache), "student"

        if not allow_degrade:
            raise RuntimeError(
                "Behavior backend 'student' requested, but student endpoint is unreachable "
                f"at {local_url} and allow_degrade is False."
            )
        logger.warning("Degrading behavior policy from 'student' to 'rule (degraded)'.")
        pol = RulePolicy(cache=cache)
        pol.fallback_count += 1
        return pol, "rule (degraded)"

    # 3. Mode: decision_model
    if mode == "decision_model":
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        jev_key = os.getenv("TYPESAFE_API_KEY", "").strip()

        if gemini_key:
            logger.info("Instantiating GeminiDecisionPolicy as 'decision_model (gemini)' backend.")
            return GeminiDecisionPolicy(api_key=gemini_key, cache=cache, allow_degrade=allow_degrade), "decision_model (gemini)"
        elif jev_key:
            logger.info("Instantiating JevPolicy as 'decision_model (jev)' backend.")
            return JevPolicy(api_key=jev_key, cache=cache), "decision_model (jev)"

        if not allow_degrade:
            raise RuntimeError(
                "Behavior backend 'decision_model' requested, but no valid credentials "
                "(GEMINI_API_KEY or TYPESAFE_API_KEY) are configured and allow_degrade is False. "
                "Provide GEMINI_API_KEY or set allow_degrade=True to permit fallback."
            )
        logger.warning("Degrading behavior policy from 'decision_model' to 'rule (degraded)'.")
        pol = RulePolicy(cache=cache)
        pol.fallback_count += 1
        return pol, "rule (degraded)"

    # 4. Mode: full_agent (L3 individual decisions + narrative reflections)
    if mode == "full_agent":
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        local_url = (os.getenv("LOCAL_LLM_BASE_URL", "").strip() or "http://localhost:11434").rstrip("/")
        local_reachable = False
        try:
            resp = requests.get(f"{local_url}/v1/models", timeout=1)
            if resp.status_code == 200:
                local_reachable = True
        except Exception:
            pass

        if gemini_key:
            logger.info("Instantiating GeminiDecisionPolicy as 'full_agent (gemini)' backend.")
            return GeminiDecisionPolicy(api_key=gemini_key, cache=cache, allow_degrade=allow_degrade), "full_agent (gemini)"
        elif local_reachable:
            logger.info("Instantiating LocalLogprobPolicy as 'full_agent (local)' backend.")
            return LocalLogprobPolicy(base_url=local_url, cache=cache), "full_agent (local)"

        if not allow_degrade:
            raise RuntimeError(
                "Behavior backend 'full_agent' requested, but no valid agent runtime "
                "(GEMINI_API_KEY or localhost:11434) is reachable and allow_degrade is False."
            )
        logger.warning("Degrading behavior policy from 'full_agent' to 'rule (degraded)'.")
        pol = RulePolicy(cache=cache)
        pol.fallback_count += 1
        return pol, "rule (degraded)"

    return RulePolicy(cache=cache), "rule"
