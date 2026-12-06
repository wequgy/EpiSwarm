"""Centralized LLM configuration, DecisionSource enum, and strict backend exceptions (Phase R5-C)."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


DEFAULT_GEMINI_BATCH_SIZE = 80


def gemini_batch_size(default: int = DEFAULT_GEMINI_BATCH_SIZE) -> int:
    size = int(os.getenv("GEMINI_MAX_BATCH_SIZE", str(default)))
    if size < 1:
        raise ValueError("GEMINI_MAX_BATCH_SIZE must be positive")
    return size


class DecisionSource(str, Enum):
    """Provenance tag required on every behavioral decision."""

    LLM_INDIVIDUAL = "llm_individual"
    LLM_COHORT = "llm_cohort"
    CACHE_LLM = "cache_llm"
    RULE_EXPLICIT = "rule_explicit"
    DEGRADED = "degraded"
    TEST_FAKE = "TEST_FAKE"


class BackendUnavailable(RuntimeError):
    """Raised when an LLM backend fails, is unconfigured, or exhausts retries."""

    def __init__(self, message: str, error_code: str = "backend_unavailable"):
        super().__init__(message)
        self.error_code = error_code


class IncompleteResponse(BackendUnavailable):
    """Raised when an LLM backend omits one or more requested question answers."""

    def __init__(self, message: str):
        super().__init__(message, error_code="unexpected_response")


@dataclass(frozen=True)
class LLMConfig:
    """Single source of truth for all LLM environment variables."""

    gemini_api_key: str
    gemini_decision_model: str
    gemini_model: str
    gemini_base_url: Optional[str]
    typesafe_api_key: str
    typesafe_api_url: str
    typesafe_model: str
    local_llm_base_url: str
    local_llm_model: str
    openai_api_key: str
    openai_base_url: str
    openai_model: str

    @classmethod
    def from_env(cls) -> "LLMConfig":
        return cls(
            gemini_api_key=(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip(),
            gemini_decision_model=(os.environ.get("GEMINI_DECISION_MODEL") or "gemini-decision-1").strip(),
            gemini_model=(os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip(),
            gemini_base_url=(os.environ.get("GEMINI_BASE_URL") or "").strip() or None,
            typesafe_api_key=(os.environ.get("TYPESAFE_API_KEY") or "").strip(),
            typesafe_api_url=(os.environ.get("TYPESAFE_API_URL") or "https://api.typesafe.ai/v1/systemone").strip(),
            typesafe_model=(os.environ.get("TYPESAFE_MODEL") or "jev-latest").strip(),
            local_llm_base_url=(os.environ.get("LOCAL_LLM_BASE_URL") or "http://localhost:11434").strip().rstrip("/"),
            local_llm_model=(os.environ.get("LOCAL_LLM_MODEL") or "llama3.2:1b").strip(),
            openai_api_key=(os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENAI_COMPAT_API_KEY") or "").strip(),
            openai_base_url=(os.environ.get("OPENAI_COMPAT_BASE_URL") or "https://api.openai.com/v1").strip().rstrip("/"),
            openai_model=(os.environ.get("OPENAI_COMPAT_MODEL") or "gpt-4o-mini").strip(),
        )

    def redacted(self) -> Dict[str, Any]:
        """Safe, non-secret configuration view suitable for logging and API responses."""
        return {
            "gemini": {
                "key_present": bool(self.gemini_api_key),
                "decision_model": self.gemini_decision_model,
                "advisor_model": self.gemini_model,
                "base_url": self.gemini_base_url or "default",
            },
            "typesafe_jev": {
                "key_present": bool(self.typesafe_api_key),
                "model": self.typesafe_model,
                "endpoint_url": self.typesafe_api_url,
            },
            "local_llm": {
                "base_url": self.local_llm_base_url,
                "model": self.local_llm_model,
            },
            "openai_compat": {
                "key_present": bool(self.openai_api_key),
                "base_url": self.openai_base_url,
                "model": self.openai_model,
            },
        }

    def config_hash(self) -> str:
        payload = json.dumps(self.redacted(), sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
