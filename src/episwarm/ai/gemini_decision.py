"""Gemini Decision 1 (gemini-decision-1) Integration Adapter for EpiSwarm.

Provides high-throughput closed-set decision evaluation with zero output tokens,
calibrated probabilities, batching up to 1,000 questions per request, prompt-hash caching,
exponential backoff, and transparent deterministic fallback when unkeyed (Stage R3.3).
"""

from __future__ import annotations

import os
import random
import json
import hashlib
import math
import tempfile
from urllib.parse import urlsplit
import time
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Any, Union

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import numpy as np


from episwarm.ai.project_quota import ProjectQuota
from episwarm.ai.gemini_transport import dispatch
from episwarm.ai.config import (
    BackendUnavailable,
    DecisionSource,
    IncompleteResponse,
    LLMConfig,
    gemini_batch_size,
)


@dataclass
class DecisionResult:
    """Outcome of a decision question."""
    question_id: str
    decision_type: str  # "choice" | "noul" | "score"
    chosen_value: Any
    confidence: float
    probabilities: Dict[str, float] = field(default_factory=dict)
    provenance: str = "gemini-decision-1"
    fallback: bool = False
    source: DecisionSource = DecisionSource.LLM_INDIVIDUAL


class AdaptiveRateLimiter:
    """Adaptive rate limiter with sliding-window TPM pacing and backoff on rate limits."""

    def __init__(self, max_concurrent: int = 2, min_interval_sec: float = 0.25, tpm_limit: int = 40000):
        self.max_concurrent = max_concurrent
        self.min_interval_sec = min_interval_sec
        self.tpm_limit = int(os.getenv("GEMINI_TPM_LIMIT", str(tpm_limit)))
        self.in_flight = threading.BoundedSemaphore(max_concurrent)
        self._lock = threading.Lock()
        self._last_call_time: float = 0.0
        self._current_backoff: float = 0.0
        self._consecutive_success: int = 0
        self._token_window: deque = deque()

    def acquire(self, est_tokens: int = 0) -> None:
        """Throttle requests according to TPM window, backoff state, and minimum interval."""
        while True:
            sleep_for = 0.0
            with self._lock:
                now = time.time()
                # Prune tokens older than 61s
                while self._token_window and (now - self._token_window[0][0]) > 61.0:
                    self._token_window.popleft()

                used_tokens = sum(t for _, t in self._token_window)
                if self.tpm_limit > 0 and est_tokens > 0 and self._token_window and (used_tokens + est_tokens > self.tpm_limit):
                    oldest_ts = self._token_window[0][0]
                    sleep_for = max(0.5, 61.5 - (now - oldest_ts))
                else:
                    elapsed = now - self._last_call_time
                    wait_time = max(0.0, self.min_interval_sec + self._current_backoff - elapsed)
                    if wait_time > 0:
                        sleep_for = wait_time
                    else:
                        self._last_call_time = now
                        if est_tokens > 0:
                            self._token_window.append((now, est_tokens))
                        return
            time.sleep(min(sleep_for, 10.0))

    def record_success(self) -> None:
        """Gradually decrease backoff on consecutive successes."""
        with self._lock:
            self._consecutive_success += 1
            if self._consecutive_success >= 5 and self._current_backoff > 0.0:
                self._current_backoff = max(0.0, self._current_backoff * 0.75 - 0.05)
                self._consecutive_success = 0

    def record_throttle(self, is_rate_limit: bool = False) -> None:
        """Increase backoff when throttling or rate limiting (429) occurs."""
        with self._lock:
            self._consecutive_success = 0
            if is_rate_limit:
                self._current_backoff = min(15.0, max(2.0, self._current_backoff * 2.0 + 2.0))
            else:
                self._current_backoff = min(2.0, max(0.2, (self._current_backoff + 0.1) * 2.0))


_gateway_lock = threading.Lock()
_gateways: Dict[str, AdaptiveRateLimiter] = {}
_request_locks = [threading.Lock() for _ in range(128)]


_SENTINEL = object()


class GeminiDecisionClient:
    """Client for Google's Gemini Decision 1 API (gemini-decision-1) via google-genai."""

    def __init__(
        self,
        api_key: Any = _SENTINEL,
        cache_dir: Optional[Path] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout_sec: float = 10.0,
        allow_degrade: bool = False,
        budget_cap_usd: Optional[float] = None,
        max_batch_size: int = 80,
        max_concurrency: int = 2,
        max_attempts: Optional[int] = None,
    ):
        cfg = LLMConfig.from_env()
        if api_key is _SENTINEL:
            self.api_key = cfg.gemini_api_key
        else:
            self.api_key = api_key
        self.model = model or cfg.gemini_decision_model
        self.base_url = base_url if base_url is not None else cfg.gemini_base_url
        self.timeout_sec = timeout_sec
        self.allow_degrade = allow_degrade
        self.budget_cap_usd = budget_cap_usd
        self.max_batch_size = gemini_batch_size(max_batch_size)
        self.max_concurrency = max_concurrency
        is_local_test = urlsplit(self.base_url or "").hostname == "127.0.0.1"
        endpoint = self.base_url or "google"
        with _gateway_lock:
            if endpoint not in _gateways:
                _gateways[endpoint] = AdaptiveRateLimiter(max_concurrent=max_concurrency,
                    min_interval_sec=0.0 if is_local_test else 0.25, tpm_limit=0 if is_local_test else 40000)
            self.rate_limiter = _gateways[endpoint]
        self.project_quota = None if is_local_test else ProjectQuota.configured()
        self.cache_dir = cache_dir or (Path(__file__).resolve().parent.parent.parent.parent / "runs" / "decision_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.total_input_tokens: int = 0
        self.total_cost_usd: float = 0.0
        self.total_queries: int = 0
        self.fallback_count: int = 0
        self.last_latency_ms: float = 0.0
        self._consecutive_failures: int = 0
        self._init_error: Optional[Exception] = None
        self._max_attempts = max_attempts

        self._client = None
        if self.api_key:
            try:
                from google import genai
                http_opts: Dict[str, Any] = {"api_version": "v1beta"}
                if self.base_url:
                    http_opts["base_url"] = self.base_url
                self._client = genai.Client(
                    api_key=self.api_key,
                    http_options=http_opts,
                )
            except Exception as exc:
                self._client = None
                self._init_error = exc

    def _hash_request(self, input_text: str, questions: Dict[str, Any]) -> str:
        payload = json.dumps(
            {"model": self.model, "endpoint": self.base_url or "google", "prompt_version": "v3", "source": "llm", "input": input_text, "questions": questions},
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def make_decisions(
        self,
        input_context: str,
        questions: Dict[str, Dict[str, Any]],
        use_cache: bool = True,
    ) -> Dict[str, DecisionResult]:
        """Evaluate a batch of closed-set questions against a shared input context.

        Batches up to 1,000 questions per request with zero output tokens and calibrated probabilities.
        Splits batches exceeding max_batch_size into chunks.
        """
        if not questions:
            return {}

        # If question count exceeds max_batch_size, chunk and evaluate concurrently
        if len(questions) > self.max_batch_size:
            all_results: Dict[str, DecisionResult] = {}
            q_items = list(questions.items())
            chunks = [
                dict(q_items[i:i + self.max_batch_size])
                for i in range(0, len(q_items), self.max_batch_size)
            ]
            if len(chunks) == 1:
                return self.make_decisions(input_context, chunks[0], use_cache=use_cache)

            # Concurrent chunk execution with adaptive rate-limiting
            n_workers = min(self.max_concurrency, len(chunks))
            with ThreadPoolExecutor(max_workers=n_workers) as executor:
                futures = {
                    executor.submit(self.make_decisions, input_context, chunk, use_cache): idx
                    for idx, chunk in enumerate(chunks)
                }
                for fut in as_completed(futures):
                    chunk_res = fut.result()
                    all_results.update(chunk_res)
            return all_results

        digest = self._hash_request(input_context, questions)
        with _request_locks[int(digest[:8], 16) % len(_request_locks)]:
            return self._evaluate_batch(input_context, questions, use_cache, digest)

    def _evaluate_batch(self, input_context, questions, use_cache, req_hash):
        cache_file = self.cache_dir / f"{req_hash}.json"

        if use_cache and cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    cached_data = json.load(f)
                # C4: Reject poisoned/fallback/test-fake entries on load
                is_poisoned = any(
                    v.get("fallback", False)
                    or str(v.get("provenance", "")).startswith("deterministic")
                    or v.get("source") in (DecisionSource.DEGRADED.value, DecisionSource.TEST_FAKE.value)
                    for v in cached_data.values()
                )
                if not is_poisoned and set(cached_data) == set(questions):
                    return {
                        qid: DecisionResult(
                            question_id=qid,
                            decision_type=v["decision_type"],
                            chosen_value=v["chosen_value"],
                            confidence=v["confidence"],
                            probabilities=v.get("probabilities", {}),
                            provenance="cache:" + v.get("provenance", self.model),
                            fallback=False,
                            source=DecisionSource.CACHE_LLM,
                        )
                        for qid, v in cached_data.items()
                    }
            except Exception:
                pass

        self.total_queries += len(questions)

        # Estimate and track input tokens & cost ($0.10 per 1M input tokens)
        ctx_tokens = int(len(input_context.split()) * 1.33)
        q_tokens = sum(int(len(q.get("instructions", "").split()) * 1.33) for q in questions.values())
        est_tokens = max(1, ctx_tokens + q_tokens)
        cost_for_call = (est_tokens / 1_000_000.0) * 0.10

        if self.budget_cap_usd is not None and (self.total_cost_usd + cost_for_call) > self.budget_cap_usd:
            raise RuntimeError(
                f"Gemini Decision budget cap exceeded: accumulated ${self.total_cost_usd + cost_for_call:.4f} "
                f"exceeds limit ${self.budget_cap_usd:.4f}. Execution halted."
            )

        self.total_input_tokens += est_tokens
        self.total_cost_usd += cost_for_call

        # Circuit breaker check
        if self._consecutive_failures >= 3 and not self.allow_degrade:
            raise BackendUnavailable(
                "Gemini Decision circuit breaker open after repeated failures.",
                error_code="network",
            )

        # If real client exists and API key is present, execute live API call
        if self._client is not None:
            try:
                t0_call = time.perf_counter()
                raw_response = self._call_live_api(input_context, questions)
                self.last_latency_ms = round((time.perf_counter() - t0_call) * 1000.0, 2)
                self._consecutive_failures = 0
                results = self._parse_api_response(raw_response, questions)
                if use_cache:
                    self._save_cache(cache_file, results)
                return results
            except BackendUnavailable:
                raise
            except Exception as e:
                self._consecutive_failures += 1
                if not self.allow_degrade:
                    err_low = str(e).lower()
                    if isinstance(e, IncompleteResponse):
                        ecode = "unexpected_response"
                    elif "401" in err_low or "unauthorized" in err_low or "api key" in err_low:
                        ecode = "auth_failed"
                    elif "404" in err_low or "not found" in err_low:
                        ecode = "model_not_found"
                    elif "429" in err_low or "rate" in err_low:
                        ecode = "rate_limited"
                    elif "quota" in err_low or "resource_exhausted" in err_low:
                        ecode = "quota_exceeded"
                    elif "timeout" in err_low or "timed out" in err_low:
                        ecode = "timeout"
                    elif isinstance(e, (IncompleteResponse, json.JSONDecodeError)) or any(tok in err_low for tok in ("json", "malformed", "incomplete", "expecting", "decode", "response validation", "key must be")):
                        ecode = "unexpected_response"
                    else:
                        ecode = "network"
                    raise BackendUnavailable(
                        f"Gemini Decision request failed ({ecode}).",
                        error_code=ecode,
                    ) from e
                self.fallback_count += len(questions)

        # If client is None and allow_degrade is False, surface real init_error or missing_key
        if self._client is None and not self.allow_degrade:
            if self._init_error is not None:
                raise BackendUnavailable(
                    "Gemini Decision SDK initialization failed (auth_failed).",
                    error_code="auth_failed",
                ) from self._init_error
            raise BackendUnavailable(
                "Gemini Decision API key missing (GEMINI_API_KEY) and allow_degrade=False.",
                error_code="missing_key",
            )

        # Deterministic offline fallback (clearly labeled DEGRADED, NEVER cached!)
        self.fallback_count += len(questions)
        results = self._deterministic_fallback(input_context, questions)
        return results

    def _call_live_api(self, input_context: str, questions: Dict[str, Dict[str, Any]]) -> Any:
        """Call client.decisions.create with backoff retry."""
        try:
            import google.genai._gaos.types.decisions as dt
        except ImportError as exc:
            try:
                import google.genai as _gg
                ver = getattr(_gg, "__version__", "unknown")
            except Exception:
                ver = "not-installed"
            raise BackendUnavailable(
                f"Installed google-genai ({ver}) lacks _gaos.types.decisions; supported >=1.0,<4.0.",
                error_code="sdk_incompatible",
            ) from exc

        sdk_questions = {}
        for qid, q_spec in questions.items():
            q_type = q_spec.get("type", "choice").lower()
            instr = q_spec.get("instructions", "")
            if q_type == "choice":
                opts = q_spec.get("options", ["option_a", "option_b"])
                criteria = {opt: f"Select if {opt}" for opt in opts}
                sdk_questions[qid] = dt.ChoiceQuestion(
                    instructions=instr,
                    criteria=criteria,
                    type="choice",
                )
            elif q_type in ("noul", "bool", "boolean"):
                sdk_questions[qid] = dt.NoulQuestion(
                    instructions=instr,
                    criteria=dt.NoulCriteria(
                        true_description=q_spec.get("true_description", "Evaluate true"),
                        false_description=q_spec.get("false_description", "Evaluate false"),
                    ),
                    type="noul",
                )
            elif q_type == "score":
                legend = q_spec.get("legend", ["Low", "Medium", "High"])
                sdk_questions[qid] = dt.ScoreQuestion(
                    instructions=instr,
                    criteria=legend,
                    type="score",
                )

        est_tokens = max(1, (len(input_context) + sum(len(q.get("instructions", "")) for q in questions.values())) // 4 + 25 * len(questions))
        is_local_test = urlsplit(self.base_url or "").hostname == "127.0.0.1"
        retries = max(1, self._max_attempts) if self._max_attempts is not None else (3 if is_local_test else 6)
        backoff = 0.25
        for attempt in range(retries):
            t_att = time.perf_counter()
            try:
                with self.rate_limiter.in_flight:
                    self.rate_limiter.acquire(est_tokens=est_tokens)
                    request = {
                        "model": self.model, "input": input_context, "questions": sdk_questions,
                        "timeout": self.timeout_sec,
                    }
                    if self.project_quota is None:
                        response = self._client.decisions.create(**request)
                    else:
                        response = dispatch(self.project_quota, est_tokens,
                                            lambda: self._client.decisions.create(**request), wait_timeout_sec=65.0)
            except BackendUnavailable:
                raise
            except Exception as e:
                err_low = str(e).lower()
                is_rate_limit = ("429" in err_low) or ("rate limit" in err_low) or ("too_many_requests" in err_low)
                self.rate_limiter.record_throttle(is_rate_limit=is_rate_limit)
                # Do not retry permanent client/auth/404/malformed errors, or calls already retried internally by SDK
                if isinstance(e, json.JSONDecodeError) or any(tok in err_low for tok in ("401", "403", "404", "unauthorized", "not found", "api key", "expecting", "response validation", "key must be")):
                    raise e
                if attempt == retries - 1:
                    raise e
                if is_rate_limit and not is_local_test:
                    wait_s = min(60.0, 15.0 * (attempt + 1))
                    time.sleep(wait_s + random.uniform(0.0, 0.25))
                else:
                    if (time.perf_counter() - t_att) > 4.0:
                        raise e
                    time.sleep(backoff + random.uniform(0.0, 0.25))
                    backoff = min(backoff * 2.0, 8.0)
            else:
                self.rate_limiter.record_success()
                return response

    def _parse_api_response(self, resp: Any, questions: Dict[str, Dict[str, Any]]) -> Dict[str, DecisionResult]:
        out = {}
        answers_map = getattr(resp, "answers", {}) or getattr(resp, "results", {}) or {}
        is_fake = (getattr(resp, "source", None) == "TEST_FAKE") or urlsplit(self.base_url or "").hostname == "127.0.0.1"
        src = DecisionSource.TEST_FAKE if is_fake else DecisionSource.LLM_INDIVIDUAL
        for qid, q_spec in questions.items():
            ans = answers_map.get(qid)
            q_type = q_spec.get("type", "choice")
            if ans is not None:
                val = getattr(ans, "choice", getattr(ans, "value", None))
                conf = float(getattr(ans, "confidence", 0.90))
                probs = getattr(ans, "probabilities", {}) or {}
                if val is None or not math.isfinite(conf) or not 0 <= conf <= 1:
                    raise IncompleteResponse(f"Invalid answer for {qid}")
                if probs and (any(not math.isfinite(p) or p < 0 for p in probs.values()) or sum(probs.values()) <= 0):
                    raise IncompleteResponse(f"Invalid probability distribution for {qid}")
                if not probs and val is not None:
                    probs = {str(val): 1.0}
                out[qid] = DecisionResult(
                    question_id=qid,
                    decision_type=q_type,
                    chosen_value=val,
                    confidence=conf,
                    probabilities=probs,
                    provenance=self.model,
                    fallback=False,
                    source=src,
                )
            else:
                raise IncompleteResponse(f"Missing answer for question '{qid}' in decision response.")
        return out

    def _deterministic_fallback(self, input_context: str, questions: Dict[str, Dict[str, Any]]) -> Dict[str, DecisionResult]:
        ctx_lower = input_context.lower()
        out = {}
        for qid, q_spec in questions.items():
            out[qid] = self._fallback_single(qid, q_spec, ctx_lower)
        return out

    def _fallback_single(self, qid: str, q_spec: Dict[str, Any], input_context: str) -> DecisionResult:
        q_type = q_spec.get("type", "choice").lower()
        instr_q = (q_spec.get("instructions", "") + " " + qid).lower()

        synonyms = {
            "area_id": ["area", "region", "borough", "district", "p_code", "gss_code", "code"],
            "age": ["age", "years", "dob"],
            "household_id": ["household", "hh", "house", "residence"],
            "workplace_id": ["work", "workplace", "job", "employer"],
            "school_id": ["school", "education", "class"],
            "mask_mandate": ["mask", "face", "n95", "covering", "respirator"],
            "school_closure": ["school", "kindergarten", "classes", "university"],
            "workplace_reduction": ["wfh", "workplace", "telework", "remote", "office"],
            "isolation_order": ["isolate", "quarantine", "stay_at_home", "lockdown", "curfew"],
            "unclear_ambiguous": ["unclear", "unspecified", "guidance", "ambiguous", "other"],
        }

        if q_type == "choice":
            options = q_spec.get("options", ["option_a", "option_b"])
            best_opt = options[0]
            best_score = -1

            for opt in options:
                opt_lower = opt.lower()
                syns = synonyms.get(opt_lower, [])
                score = 0
                if opt_lower in instr_q:
                    score += 20
                for s in syns:
                    if s in instr_q:
                        score += 8
                if opt_lower in input_context:
                    score += 2

                if score > best_score:
                    best_score = score
                    best_opt = opt

            probs = {opt: 0.10 / max(1, len(options) - 1) for opt in options}
            probs[best_opt] = 0.90
            return DecisionResult(
                question_id=qid,
                decision_type="choice",
                chosen_value=best_opt,
                confidence=0.90 if best_score > 0 else 0.50,
                probabilities=probs,
                provenance="deterministic_calibrated_fallback",
                fallback=True,
                source=DecisionSource.DEGRADED,
            )
        elif q_type in ("noul", "bool", "boolean"):
            pos_words = ("substantiate", "yes", "true", "confirm", "verified", "valid", "state")
            neg_words = ("not", "contradict", "unsupported", "false", "disagree")
            pos_score = sum(1 for w in pos_words if w in instr_q)
            neg_score = sum(1 for w in neg_words if w in instr_q)
            val = pos_score >= neg_score
            prob = 0.85 if val else 0.15
            return DecisionResult(
                question_id=qid,
                decision_type="noul",
                chosen_value=val,
                confidence=0.85,
                probabilities={"true": prob, "false": 1.0 - prob},
                provenance="deterministic_calibrated_fallback",
                fallback=True,
                source=DecisionSource.DEGRADED,
            )
        else:
            # Score / rubric
            legend = q_spec.get("legend", ["Low", "Medium", "High"])
            chosen = legend[0] if "low" in instr_q else (legend[-1] if "high" in instr_q else legend[len(legend) // 2])
            probs = {item: 1.0 / len(legend) for item in legend}
            probs[chosen] = 0.70
            norm = sum(probs.values())
            probs = {k: v / norm for k, v in probs.items()}
            return DecisionResult(
                question_id=qid,
                decision_type="score",
                chosen_value=chosen,
                confidence=0.75,
                probabilities=probs,
                provenance="deterministic_calibrated_fallback",
                fallback=True,
                source=DecisionSource.DEGRADED,
            )

    def _save_cache(self, path: Path, results: Dict[str, DecisionResult]) -> None:
        # C4: Never write fallback, degraded, or TEST_FAKE entries to disk cache
        if any(
            r.fallback
            or r.source in (DecisionSource.DEGRADED, DecisionSource.TEST_FAKE)
            or str(r.provenance).startswith("deterministic")
            for r in results.values()
        ):
            return
        temporary = None
        try:
            data = {
                qid: {
                    "decision_type": r.decision_type,
                    "chosen_value": r.chosen_value,
                    "confidence": r.confidence,
                    "probabilities": r.probabilities,
                    "provenance": r.provenance,
                    "source": r.source.value if isinstance(r.source, DecisionSource) else str(r.source),
                    "fallback": False,
                }
                for qid, r in results.items()
            }
            with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
                temporary = Path(f.name)
                json.dump(data, f, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, path)
        except OSError as exc:
            raise BackendUnavailable("Validated Gemini result could not be persisted",
                                     error_code="decision_persistence") from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# The 5 Specialized Domain Use Cases (Stage R3.3)
# ---------------------------------------------------------------------------

def evaluate_teacher_bucket_decisions(
    situation_text: str,
    bucket_contexts: Dict[str, str],
    client: Optional[GeminiDecisionClient] = None,
) -> Dict[str, Dict[str, float]]:
    """Evaluate teacher behavioral compliance probabilities across buckets in a single batch request."""
    client = client or GeminiDecisionClient()
    questions = {}
    for bucket_id, b_text in bucket_contexts.items():
        questions[bucket_id] = {
            "type": "choice",
            "instructions": f"Given citizen cohort: {b_text}. Decide compliance action.",
            "options": ["isolate_strict", "mask_and_reduce", "minor_caution", "no_compliance"],
        }
    decisions = client.make_decisions(input_context=situation_text, questions=questions)
    return {qid: d.probabilities for qid, d in decisions.items()}


def map_import_columns(
    column_names: List[str],
    sample_rows: List[Dict[str, Any]],
    client: Optional[GeminiDecisionClient] = None,
    confidence_threshold: float = 0.60,
) -> Dict[str, Dict[str, Any]]:
    """Classify user-uploaded tabular columns into simulation schema targets with confidence gating."""
    client = client or GeminiDecisionClient()
    schema_targets = [
        "age", "area_id", "household_id", "workplace_id", "school_id",
        "compliance", "vulnerability", "comorbidity", "ignore_unmapped"
    ]
    input_ctx = f"Sample rows preview:\n{json.dumps(sample_rows[:3], indent=1)}"
    questions = {}
    for col in column_names:
        questions[col] = {
            "type": "choice",
            "instructions": f"Classify CSV header '{col}' into schema field.",
            "options": schema_targets,
        }
    decisions = client.make_decisions(input_context=input_ctx, questions=questions)
    out = {}
    for col, d in decisions.items():
        conf = d.confidence
        needs_confirm = conf < confidence_threshold
        out[col] = {
            "target_field": d.chosen_value,
            "confidence": conf,
            "requires_user_confirmation": needs_confirm,
            "fallback": d.fallback,
        }
    return out


def verify_ledger_parameter_claim(
    source_excerpt: str,
    parameter_name: str,
    claimed_value: Any,
    client: Optional[GeminiDecisionClient] = None,
    confidence_threshold: float = 0.70,
) -> Dict[str, Any]:
    """Verify whether a source text excerpt substantiates a specific parameter value."""
    client = client or GeminiDecisionClient()
    q = {
        "verify_param": {
            "type": "noul",
            "instructions": f"Does the document excerpt confirm parameter '{parameter_name}' has value {claimed_value}?",
        }
    }
    decisions = client.make_decisions(input_context=source_excerpt, questions=q)
    res = decisions.get("verify_param")
    prob_true = res.probabilities.get("true", 0.5) if res else 0.5
    verified = bool(res.chosen_value) if res else False
    route_review = (prob_true < confidence_threshold)
    return {
        "parameter": parameter_name,
        "claimed_value": claimed_value,
        "verified": verified,
        "probability": round(prob_true, 3),
        "route_to_human_review": route_review,
        "fallback": res.fallback if res else True,
    }


def triage_scenario_measures(
    measures: List[str],
    client: Optional[GeminiDecisionClient] = None,
) -> List[Dict[str, Any]]:
    """Triage policy measures into engine categories and flag ambiguities."""
    client = client or GeminiDecisionClient()
    categories = [
        "school_closure", "workplace_reduction", "curfew", "gathering_ban",
        "mask_mandate", "isolation_order", "unclear_ambiguous"
    ]
    questions = {}
    for idx, m_text in enumerate(measures):
        qid = f"measure_{idx}"
        questions[qid] = {
            "type": "choice",
            "instructions": f"Classify policy action text: '{m_text}'",
            "options": categories,
        }
    decisions = client.make_decisions(input_context="Policy Brief Measure Extraction", questions=questions)
    out = []
    for idx, m_text in enumerate(measures):
        qid = f"measure_{idx}"
        d = decisions.get(qid)
        cat = d.chosen_value if d else "unclear_ambiguous"
        conf = d.confidence if d else 0.5
        is_ambiguous = (cat == "unclear_ambiguous") or (conf < 0.65)
        out.append({
            "original_text": m_text,
            "category": cat,
            "confidence": conf,
            "is_ambiguous": is_ambiguous,
            "clarifying_question": f"Did you mean a full closure or capacity reduction for '{m_text}'?" if is_ambiguous else None,
            "fallback": d.fallback if d else True,
        })
    return out


def check_report_numerical_claims(
    report_sentences: List[str],
    ledger_metrics: Dict[str, Any],
    client: Optional[GeminiDecisionClient] = None,
) -> List[Dict[str, Any]]:
    """Audit report text sentences against simulation ledger ground truth metrics."""
    client = client or GeminiDecisionClient()
    input_ctx = f"Simulation Ground Truth Metrics: {json.dumps(ledger_metrics)}"
    questions = {}
    for idx, s in enumerate(report_sentences):
        qid = f"claim_{idx}"
        questions[qid] = {
            "type": "noul",
            "instructions": f"Is this report sentence factual and mathematically consistent with the metrics? Sentence: '{s}'",
        }
    decisions = client.make_decisions(input_context=input_ctx, questions=questions)
    out = []
    for idx, s in enumerate(report_sentences):
        qid = f"claim_{idx}"
        d = decisions.get(qid)
        is_factual = bool(d.chosen_value) if d else True
        out.append({
            "sentence": s,
            "consistent_with_ledger": is_factual,
            "confidence": d.confidence if d else 0.5,
            "flag": None if is_factual else "Deviates from simulation ledger data",
            "fallback": d.fallback if d else True,
        })
    return out


def sample_action(
    probabilities: Dict[str, float],
    rng: Optional[np.random.Generator] = None,
) -> str:
    """Sample an action categorically from calibrated probabilities (never argmax)."""
    if not probabilities:
        return "none"
    options = list(probabilities.keys())
    probs = np.array(list(probabilities.values()), dtype=np.float64)
    total = np.sum(probs)
    if total <= 0:
        probs = np.ones(len(options)) / len(options)
    else:
        probs /= total

    if rng is not None:
        idx = rng.choice(len(options), p=probs)
    else:
        idx = np.random.choice(len(options), p=probs)
    return str(options[idx])


def _json_serializable(val: Any) -> Any:
    if isinstance(val, (np.bool_,)):
        return bool(val)
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return float(val)
    if isinstance(val, np.ndarray):
        return val.tolist()
    if hasattr(val, "item"):
        return val.item()
    return str(val)


def log_decisions_batch_to_disk(
    storage_dir: Union[str, Path],
    day: int,
    records: List[Dict[str, Any]],
) -> None:
    """Append per-agent decision records in batch to disk in runs/{job_id}/decisions/day_{day}.jsonl."""
    if not records:
        return
    dir_path = Path(storage_dir) / "decisions"
    dir_path.mkdir(parents=True, exist_ok=True)
    file_path = dir_path / f"day_{day}.jsonl"
    lines = [json.dumps(r, default=_json_serializable) for r in records]
    with open(file_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def log_decision_to_disk(
    storage_dir: Union[str, Path],
    day: int,
    record: Dict[str, Any],
) -> None:
    """Append per-agent decision record to disk in runs/{job_id}/decisions/day_{day}.jsonl."""
    log_decisions_batch_to_disk(storage_dir, day, [record])



