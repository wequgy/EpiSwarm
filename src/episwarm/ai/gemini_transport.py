"""Shared dispatch accounting for Gemini SDK and REST transports."""

from collections.abc import Callable
from typing import Any

from episwarm.ai.config import BackendUnavailable
from episwarm.ai.project_quota import ProjectQuota


def dispatch(quota: ProjectQuota, estimated_tokens: int, send: Callable[[], Any], *,
             wait_timeout_sec: float = 0.0) -> Any:
    reservation = quota.reserve(estimated_tokens, wait_timeout_sec=wait_timeout_sec)
    try:
        response = send()
    except Exception:
        quota.finish(reservation, succeeded=False)
        raise

    succeeded = getattr(response, "status_code", 200) < 400
    actual = getattr(getattr(response, "usage_metadata", None), "total_token_count", None)
    if actual is None and succeeded and callable(getattr(response, "json", None)):
        try:
            actual = response.json().get("usageMetadata", {}).get("totalTokenCount")
        except (ValueError, AttributeError):
            pass
    try:
        quota.finish(reservation, succeeded=succeeded, actual=actual if isinstance(actual, int) else None)
    except Exception as exc:
        # An accounting error after a response must not trigger a transport retry.
        raise BackendUnavailable("Gemini response accounting failed", error_code="quota_accounting") from exc
    return response


def generate_content(client: Any, **kwargs: Any) -> Any:
    # Reserve a heuristic input estimate plus the configured or assumed output budget.
    config = kwargs.get("config")
    estimated_input = len(str(kwargs).encode("utf-8")) // 4
    estimated_output = getattr(config, "max_output_tokens", None) or 1024
    return dispatch(ProjectQuota.configured(), max(1, estimated_input + estimated_output),
                    lambda: client.models.generate_content(**kwargs))
