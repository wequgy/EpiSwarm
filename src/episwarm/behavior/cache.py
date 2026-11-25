"""Persistent SQLite cache for behavioral policy decisions with provenance guard (Phase R5-C / C4)."""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Dict, Optional, Union, Any

from episwarm.ai.config import DecisionSource

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v2"


class DecisionCache:
    """Thread-safe SQLite persistent cache for (policy, question_id, situation, bucket, source, prompt_version) -> probabilities."""

    def __init__(self, db_path: Optional[Union[Path, str]] = None):
        if db_path is None:
            db_path = Path(".cache/behavior_decisions.sqlite")
        self.is_memory = (str(db_path) == ":memory:")
        self.db_path = ":memory:" if self.is_memory else Path(db_path)
        if not self.is_memory:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
            try:
                self._conn.execute("PRAGMA journal_mode=WAL;")
                self._conn.execute("PRAGMA synchronous=NORMAL;")
            except Exception:
                pass
        else:
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)

        self._mem_cache: Dict[str, Any] = {}
        self.hits: int = 0
        self._init_db()
        self._warn_if_poisoned()

    def _init_db(self):
        try:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS decision_cache (
                    key TEXT PRIMARY KEY,
                    policy TEXT,
                    question_id TEXT,
                    probabilities_json TEXT,
                    source TEXT DEFAULT 'llm_individual',
                    prompt_version TEXT DEFAULT 'v2',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Migrate older tables missing source/prompt_version columns
            cols = {row[1] for row in self._conn.execute("PRAGMA table_info(decision_cache)").fetchall()}
            if "source" not in cols:
                self._conn.execute("ALTER TABLE decision_cache ADD COLUMN source TEXT DEFAULT 'legacy'")
            if "prompt_version" not in cols:
                self._conn.execute("ALTER TABLE decision_cache ADD COLUMN prompt_version TEXT DEFAULT 'v1'")
            self._conn.commit()
        except Exception:
            pass

    def _warn_if_poisoned(self) -> None:
        try:
            cur = self._conn.execute(
                "SELECT COUNT(*) FROM decision_cache WHERE source IN ('degraded', 'deterministic', 'fallback') "
                "OR probabilities_json LIKE '%\"fallback\": true%'"
            )
            cnt = cur.fetchone()[0]
            if cnt > 0:
                logger.warning(
                    "DecisionCache contains %d legacy/poisoned entries; run 'python scripts/purge_decision_cache.py' to clean.",
                    cnt,
                )
        except Exception:
            pass

    def _make_key(
        self,
        policy: str,
        question_id: str,
        sit_hash: str,
        bucket_hash: str,
        source: str = "llm",
        prompt_version: str = PROMPT_VERSION,
    ) -> str:
        return f"{policy}::{question_id}::{sit_hash}::{bucket_hash}::{source}::{prompt_version}"

    def get(
        self,
        policy: str,
        question_id: str,
        sit_hash: str,
        bucket_hash: str,
        source: str = "llm",
        prompt_version: str = PROMPT_VERSION,
    ) -> Optional[Dict[str, float]]:
        key = self._make_key(policy, question_id, sit_hash, bucket_hash, source, prompt_version)
        if key in self._mem_cache:
            val = self._mem_cache[key]
            if val is not False:
                self.hits += 1
                return val
            return None

        try:
            cursor = self._conn.cursor()
            cursor.execute(
                "SELECT probabilities_json, source FROM decision_cache WHERE key = ?",
                (key,),
            )
            row = cursor.fetchone()
            if row:
                raw_json, row_src = row[0], (row[1] or "")
                if row_src in (DecisionSource.DEGRADED.value, "fallback") or str(row_src).startswith("deterministic"):
                    return None
                res = json.loads(raw_json)
                if isinstance(res, dict) and res.get("fallback") is True:
                    return None
                self._mem_cache[key] = res
                self.hits += 1
                return res
        except Exception:
            pass

        self._mem_cache[key] = False
        return None

    def put(
        self,
        policy: str,
        question_id: str,
        sit_hash: str,
        bucket_hash: str,
        probabilities: Dict[str, float],
        source: str = DecisionSource.LLM_INDIVIDUAL.value,
        prompt_version: str = PROMPT_VERSION,
        fallback: bool = False,
    ) -> None:
        # C4: NEVER write fallback or degraded results to cache
        if fallback or source == DecisionSource.DEGRADED.value or str(source).startswith("deterministic"):
            return
        key = self._make_key(policy, question_id, sit_hash, bucket_hash, source, prompt_version)
        self._mem_cache[key] = probabilities
        prob_str = json.dumps(probabilities)
        try:
            self._conn.execute(
                "INSERT OR REPLACE INTO decision_cache (key, policy, question_id, probabilities_json, source, prompt_version) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (key, policy, question_id, prob_str, source, prompt_version),
            )
            self._conn.commit()
        except Exception:
            pass

    def purge_poisoned(self) -> int:
        """Delete any degraded/fallback/legacy poisoned rows from SQLite cache."""
        try:
            cur = self._conn.execute(
                "DELETE FROM decision_cache WHERE source IN ('degraded', 'fallback', 'legacy') "
                "OR source LIKE 'deterministic%' OR probabilities_json LIKE '%\"fallback\": true%'"
            )
            self._conn.commit()
            self._mem_cache.clear()
            return int(cur.rowcount or 0)
        except Exception:
            return 0
