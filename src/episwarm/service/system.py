"""System health and backend integration status service facade."""

from datetime import datetime, timezone
import requests
from typing import List

from episwarm.ai.config import LLMConfig
from episwarm.service.models import BackendItem, BackendsResponse, HealthResponse


class SystemService:
    """Service inspecting system health, operational status, and backend integrations safely."""

    def __init__(self, service_name: str = "episwarm-api", version: str = "1.0.0"):
        self.service_name = service_name
        self.version = version

    def get_health(self) -> HealthResponse:
        """Return basic uptime and operational health status."""
        return HealthResponse(
            status="ok",
            service=self.service_name,
            version=self.version,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def get_backends(self) -> BackendsResponse:
        """Inspect and report readiness of simulation and AI reasoning backends without exposing secrets."""
        backends: List[BackendItem] = []

        # 1. Native ABM Simulation Engine
        backends.append(
            BackendItem(
                name="engine_abm",
                status="available",
                configured=True,
                active_model="episwarm-vectorized-numpy",
                details={
                    "type": "native_simulation_engine",
                    "supports_replicates": True,
                    "supports_spatial": True,
                    "supports_resources": True,
                },
            )
        )

        cfg = LLMConfig.from_env()

        # 2. Google Gemini API Backend
        backends.append(
            BackendItem(
                name="gemini",
                status="available" if bool(cfg.gemini_api_key) else "unavailable",
                configured=bool(cfg.gemini_api_key),
                active_model=cfg.gemini_decision_model if cfg.gemini_api_key else None,
                details={
                    "provider": "Google GenAI",
                    "configured": bool(cfg.gemini_api_key),
                    "model": cfg.gemini_decision_model,
                    "advisor_model": cfg.gemini_model,
                    "key_present": bool(cfg.gemini_api_key),
                },
            )
        )

        # 3. TypeSafe Jev Policy Backend
        backends.append(
            BackendItem(
                name="typesafe_jev",
                status="available" if bool(cfg.typesafe_api_key) else "unavailable",
                configured=bool(cfg.typesafe_api_key),
                active_model=cfg.typesafe_model if cfg.typesafe_api_key else None,
                details={
                    "provider": "TypeSafe AI",
                    "configured": bool(cfg.typesafe_api_key),
                    "endpoint_url": cfg.typesafe_api_url,
                    "key_present": bool(cfg.typesafe_api_key),
                },
            )
        )

        # 4. Local Logprob / Ollama LLM Backend
        local_url = cfg.local_llm_base_url
        local_reachable = False
        detected_model = None
        if local_url:
            try:
                resp = requests.get(f"{local_url}/api/tags", timeout=0.5)
                if resp.status_code == 200:
                    local_reachable = True
                    models_list = resp.json().get("models", [])
                    if models_list:
                        detected_model = models_list[0].get("name")
            except Exception:
                try:
                    resp = requests.get(f"{local_url}/v1/models", timeout=0.5)
                    local_reachable = (resp.status_code == 200)
                except Exception:
                    local_reachable = False

        backends.append(
            BackendItem(
                name="local_llm",
                status="available" if local_reachable else "unavailable",
                configured=local_reachable or bool(cfg.local_llm_base_url),
                active_model=cfg.local_llm_model or detected_model or "llama3.2:1b",
                details={
                    "provider": "Ollama / Local OpenAI Compat",
                    "base_url": local_url,
                    "reachable": local_reachable,
                    "active_model": detected_model or cfg.local_llm_model,
                },
            )
        )

        # 5. OpenAI Compatible Backend
        backends.append(
            BackendItem(
                name="openai",
                status="available" if bool(cfg.openai_api_key) else "unavailable",
                configured=bool(cfg.openai_api_key),
                active_model=cfg.openai_model if cfg.openai_api_key else None,
                details={
                    "provider": "OpenAI",
                    "configured": bool(cfg.openai_api_key),
                    "base_url": cfg.openai_base_url,
                    "key_present": bool(cfg.openai_api_key),
                },
            )
        )

        # 6. SQLite Job Queue & Storage
        backends.append(
            BackendItem(
                name="sqlite_jobs",
                status="available",
                configured=True,
                details={
                    "storage": "sqlite3",
                    "persistence": "file_backed",
                    "wal_mode": True,
                },
            )
        )

        return BackendsResponse(backends=backends)
