"""Real LLM preflight verification through production client paths (Phase R5-C / C2)."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import requests

from episwarm.ai.config import BackendUnavailable, LLMConfig
from episwarm.ai.gemini_decision import GeminiDecisionClient

_CACHE_LOCK = threading.Lock()
_PREFLIGHT_CACHE: Dict[str, Dict[str, Any]] = {}
_CACHE_TTL_SEC = 60.0


def _classify_error(exc: Exception) -> tuple[str, str, str]:
    """Map an exception into (error_code, student_message, powershell_remediation)."""
    msg = str(exc)
    low = msg.lower()

    if isinstance(exc, BackendUnavailable) and exc.error_code in (
        "missing_key",
        "sdk_missing",
        "sdk_incompatible",
        "auth_failed",
        "model_not_found",
        "rate_limited",
        "quota_exceeded",
        "timeout",
        "network",
        "unexpected_response",
    ):
        code = exc.error_code
    elif "api key" in low or "unauthorized" in low or "401" in low or "permission_denied" in low or "invalid_argument" in low and "key" in low:
        code = "auth_failed"
    elif "404" in low or "not found" in low or "model_not_found" in low:
        code = "model_not_found"
    elif "429" in low or "rate" in low and "limit" in low:
        code = "rate_limited"
    elif "quota" in low or "resource_exhausted" in low:
        code = "quota_exceeded"
    elif "timeout" in low or "timed out" in low:
        code = "timeout"
    elif "no module named" in low or "importerror" in low:
        code = "sdk_missing"
    elif "unexpected" in low or "malformed" in low or "incomplete" in low or "json" in low:
        code = "unexpected_response"
    else:
        code = "network"

    remediations = {
        "missing_key": ("No API key is configured for this LLM backend.", "Run `python scripts/setup_keys.py` in PowerShell to save your key in `.env`."),
        "sdk_missing": ("Required Python SDK package (`google-genai`) is not installed.", "Run `pip install -e .` in PowerShell."),
        "sdk_incompatible": (f"Installed `google-genai` version is incompatible: {msg}", "Run `pip install \"google-genai>=1.0,<2.0\"` in PowerShell."),
        "auth_failed": ("Your API key was rejected by the server (authentication failed).", "Check your key and run `python scripts/setup_keys.py` in PowerShell."),
        "model_not_found": ("The configured model name was not found on the server.", "Check `GEMINI_DECISION_MODEL` / `GEMINI_MODEL` in `.env` (default: `gemini-decision-1`)."),
        "rate_limited": ("The API rate limit was reached (HTTP 429).", "Wait 30 seconds and click Re-check, or reduce `llm_deep_agents`."),
        "quota_exceeded": ("Your API quota or billing limit has been exceeded.", "Check your provider billing/quota dashboard or switch to Rule-based mode."),
        "timeout": ("The LLM endpoint timed out before responding.", "Check your internet connection or local server and click Re-check."),
        "network": (f"Could not reach the LLM endpoint: {msg}", "Check your internet connection / proxy / base URL and click Re-check."),
        "unexpected_response": (f"The LLM endpoint returned an unexpected or incomplete response: {msg}", "Verify the endpoint URL and model name in `.env`."),
    }
    student_msg, remediation = remediations.get(code, (msg, "Check `.env` and click Re-check."))
    return code, student_msg, remediation


def _check_gemini_decision(cfg: LLMConfig) -> Dict[str, Any]:
    checked_at = datetime.now(timezone.utc).isoformat()
    key_present = bool(cfg.gemini_api_key)
    model = cfg.gemini_decision_model

    if not key_present:
        return {
            "backend": "gemini_decision",
            "ok": False,
            "latency_ms": 0.0,
            "model": model,
            "error_code": "missing_key",
            "message": "GEMINI_API_KEY is missing.",
            "remediation": "Run `python scripts/setup_keys.py` in PowerShell to set `GEMINI_API_KEY` in `.env`.",
            "checked_at": checked_at,
            "key_present": False,
        }

    t0 = time.perf_counter()
    try:
        client = GeminiDecisionClient(
            api_key=cfg.gemini_api_key,
            model=model,
            base_url=cfg.gemini_base_url,
            timeout_sec=8.0,
            max_attempts=1,
            allow_degrade=False,
        )
        res_map = client.make_decisions(
            input_context="Preflight connectivity verification.",
            questions={
                "preflight_ping": {
                    "type": "choice",
                    "instructions": "Choose whether a citizen wears a mask.",
                    "options": ["yes", "no"],
                }
            },
            use_cache=False,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        res = res_map.get("preflight_ping")
        if res is None or res.fallback or not res.probabilities:
            raise BackendUnavailable("Preflight received fallback or empty probabilities.", error_code="unexpected_response")
        prob_sum = sum(float(v) for v in res.probabilities.values())
        if abs(prob_sum - 1.0) > 0.05:
            raise BackendUnavailable(f"Probabilities did not sum to 1.0 (sum={prob_sum:.3f}).", error_code="unexpected_response")

        return {
            "backend": "gemini_decision",
            "ok": True,
            "latency_ms": latency_ms,
            "model": model,
            "error_code": None,
            "message": f"Verified {model} in {latency_ms} ms.",
            "remediation": "",
            "checked_at": checked_at,
            "key_present": True,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        code, msg, rem = _classify_error(exc)
        return {
            "backend": "gemini_decision",
            "ok": False,
            "latency_ms": latency_ms,
            "model": model,
            "error_code": code,
            "message": msg,
            "remediation": rem,
            "checked_at": checked_at,
            "key_present": True,
        }


def _check_local_llm(cfg: LLMConfig) -> Dict[str, Any]:
    checked_at = datetime.now(timezone.utc).isoformat()
    url = cfg.local_llm_base_url
    model = cfg.local_llm_model
    t0 = time.perf_counter()
    try:
        resp = requests.get(f"{url}/api/tags", timeout=3.0)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if resp.status_code == 200:
            return {
                "backend": "local_llm",
                "ok": True,
                "latency_ms": latency_ms,
                "model": model,
                "error_code": None,
                "message": f"Local LLM reachable at {url} ({latency_ms} ms).",
                "remediation": "",
                "checked_at": checked_at,
                "key_present": True,
            }
        raise BackendUnavailable(f"HTTP {resp.status_code}", error_code="unexpected_response")
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "backend": "local_llm",
            "ok": False,
            "latency_ms": latency_ms,
            "model": model,
            "error_code": "network",
            "message": f"Local LLM server not reachable at {url}: {exc}",
            "remediation": "Start Ollama (`ollama serve`) or choose Gemini / Rule-based mode.",
            "checked_at": checked_at,
            "key_present": False,
        }


def run_preflight(mode: str = "decision_model", refresh: bool = False) -> Dict[str, Any]:
    """Run real minimal preflight for the requested behavior_mode, cached for 60s."""
    cfg = LLMConfig.from_env()
    norm_mode = (mode or "rule").strip().lower()
    cache_key = f"{norm_mode}:{cfg.config_hash()}"

    if not refresh:
        with _CACHE_LOCK:
            cached = _PREFLIGHT_CACHE.get(cache_key)
            if cached and (time.monotonic() - cached["_ts"]) < _CACHE_TTL_SEC:
                return {k: v for k, v in cached.items() if k != "_ts"}

    if norm_mode in ("rule", "none"):
        result = {
            "ok": True,
            "mode": norm_mode,
            "latency_ms": 0.0,
            "model": "rule",
            "error_code": None,
            "message": "Rule-based mode requires no LLM connection.",
            "remediation": "",
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "key_present": False,
            "backends": {},
        }
    elif norm_mode == "student":
        local_res = _check_local_llm(cfg)
        result = {
            **local_res,
            "mode": norm_mode,
            "backends": {"local_llm": local_res},
        }
    else:
        # decision_model or full_agent
        gem_res = _check_gemini_decision(cfg)
        result = {
            **gem_res,
            "mode": norm_mode,
            "backends": {"gemini_decision": gem_res},
        }

    with _CACHE_LOCK:
        _PREFLIGHT_CACHE[cache_key] = {**result, "_ts": time.monotonic()}
    return result
