"""Atomic provider reservations shared by local API workers. Contains counts only."""
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from episwarm.ai.config import BackendUnavailable


class ProjectQuota:
    def __init__(self, path: Path, rpm: int, tpm: int, rpd: int):
        self.path = path
        self.rpm, self.tpm, self.rpd = rpm, tpm, rpd
        if min(rpm, tpm, rpd) <= 0:
            raise ValueError("Provider quotas must be positive")

    @classmethod
    def configured(cls):
        from episwarm.service.config import RUNS_DIR
        return cls(RUNS_DIR / "decision_quota.sqlite", int(os.getenv("GEMINI_RPM_LIMIT", "160")),
                   int(os.getenv("GEMINI_TPM_LIMIT", "40000")), int(os.getenv("GEMINI_RPD_LIMIT", "8000")))

    def reserve(self, tokens: int, now=None, wait_timeout_sec: float = 0.0) -> int:
        if tokens <= 0:
            raise ValueError("Token reservation must be positive")
        if tokens > self.tpm:
            raise BackendUnavailable("Request exceeds the configured token window", error_code="quota_exceeded")
        deadline = time.time() + max(0.0, float(wait_timeout_sec))
        while True:
            timestamp = time.time() if now is None else now
            wait_for = 0.0
            with closing(sqlite3.connect(self.path, timeout=15)) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("CREATE TABLE IF NOT EXISTS reservations(id INTEGER PRIMARY KEY, moment REAL, tokens INTEGER)")
                columns = {row[1] for row in conn.execute("PRAGMA table_info(reservations)")}
                if "outcome" not in columns:
                    conn.execute("ALTER TABLE reservations ADD COLUMN outcome TEXT")
                conn.execute("CREATE INDEX IF NOT EXISTS reservation_time ON reservations(moment)")
                conn.execute("DELETE FROM reservations WHERE moment <= ?", (timestamp - 86400,))
                daily = conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
                if daily >= self.rpd:
                    raise BackendUnavailable(
                        "Configured Gemini project daily request limit (RPD) exhausted",
                        error_code="quota_exceeded",
                    )
                minute, used = conn.execute(
                    "SELECT COUNT(*), COALESCE(SUM(tokens),0) FROM reservations WHERE moment > ?",
                    (timestamp - 60,),
                ).fetchone()
                if minute < self.rpm and used + tokens <= self.tpm:
                    return conn.execute(
                        "INSERT INTO reservations(moment, tokens) VALUES (?, ?)",
                        (timestamp, tokens),
                    ).lastrowid
                oldest = conn.execute(
                    "SELECT MIN(moment) FROM reservations WHERE moment > ?",
                    (timestamp - 60,),
                ).fetchone()[0]
                wait_for = max(0.25, (oldest + 60.25) - timestamp) if oldest is not None else 1.0
            if now is not None or time.time() >= deadline:
                raise BackendUnavailable(
                    "Waiting for the configured Gemini project quota window",
                    error_code="quota_exceeded",
                )
            time.sleep(min(wait_for, max(0.05, deadline - time.time()), 5.0))

    def finish(self, reservation: int, *, succeeded: bool, actual: int | None = None) -> None:
        with closing(sqlite3.connect(self.path, timeout=15)) as conn, conn:
            conn.execute(
                "UPDATE reservations SET outcome=?, tokens=COALESCE(?, tokens) WHERE id=?",
                ("succeeded" if succeeded else "failed", actual if actual is not None and actual >= 0 else None, reservation),
            )

    def status(self, now: float | None = None) -> dict:
        timestamp = time.time() if now is None else now
        counts = {"requests_last_minute": 0, "tokens_last_minute": 0, "requests_last_day": 0,
                  "succeeded_last_day": 0, "failed_last_day": 0, "unresolved_last_day": 0}
        if self.path.exists():
            with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)) as conn:
                conn.execute("BEGIN")
                columns = {row[1] for row in conn.execute("PRAGMA table_info(reservations)")}
                if columns:
                    minute, tokens = conn.execute(
                        "SELECT COUNT(*), COALESCE(SUM(tokens),0) FROM reservations WHERE moment > ?",
                        (timestamp - 60,),
                    ).fetchone()
                    outcome = "outcome" if "outcome" in columns else "NULL"
                    day, succeeded, failed = conn.execute(
                        f"""SELECT COUNT(*), COALESCE(SUM({outcome}='succeeded'),0),
                            COALESCE(SUM({outcome}='failed'),0) FROM reservations WHERE moment > ?""",
                        (timestamp - 86400,),
                    ).fetchone()
                    counts.update(requests_last_minute=minute, tokens_last_minute=tokens, requests_last_day=day,
                                  succeeded_last_day=succeeded, failed_last_day=failed,
                                  unresolved_last_day=day - succeeded - failed)
        return {"configured_limits": {"rpm": self.rpm, "tpm": self.tpm, "rpd": self.rpd}, **counts}

    def reconcile(self, reservation: int, actual: int):
        if actual >= 0:
            with closing(sqlite3.connect(self.path, timeout=15)) as conn, conn:
                conn.execute("UPDATE reservations SET tokens=? WHERE id=?", (actual, reservation))
