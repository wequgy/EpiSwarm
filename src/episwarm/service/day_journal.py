"""Transactional history for snapshot-backed runs. Legacy artifacts stay read-only."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path


class DayCommitError(ValueError):
    pass


class StaleRunWriter(DayCommitError):
    pass


class RunDayJournal:
    FILE_NAME = "committed_days.sqlite"

    def __init__(self, directory: Path, job_id: str, manifest_hash: str):
        self.path = directory / self.FILE_NAME
        self.job_id = job_id
        self.manifest_hash = manifest_hash

    def _connect(self, read_only=False):
        if read_only:
            conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)
        else:
            conn = sqlite3.connect(self.path, timeout=15)
            conn.execute("PRAGMA synchronous=FULL")
        conn.row_factory = sqlite3.Row
        return conn

    def _identity(self, conn):
        metadata = conn.execute("SELECT * FROM run WHERE singleton=1").fetchone()
        if metadata is None or (metadata["job_id"], metadata["manifest_hash"]) != (self.job_id, self.manifest_hash):
            raise DayCommitError("Day journal identity does not match the run manifest")
        return metadata

    def claim(self) -> int:
        """Fence previous writers before reading a recovery snapshot."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS run (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), job_id TEXT NOT NULL,
                manifest_hash TEXT NOT NULL, generation INTEGER NOT NULL,
                committed_day INTEGER NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS days (
                day INTEGER PRIMARY KEY, predecessor INTEGER NOT NULL,
                generation INTEGER NOT NULL, frame BLOB NOT NULL, frame_hash TEXT NOT NULL,
                checkpoint BLOB NOT NULL, checkpoint_hash TEXT NOT NULL,
                decisions BLOB NOT NULL, decisions_hash TEXT NOT NULL,
                state_version INTEGER NOT NULL DEFAULT 1,
                committed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            conn.execute("INSERT OR IGNORE INTO run VALUES (1, ?, ?, 0, -1)", (self.job_id, self.manifest_hash))
            metadata = self._identity(conn)
            generation = metadata["generation"] + 1
            conn.execute("UPDATE run SET generation=? WHERE singleton=1", (generation,))
            return generation

    def commit(self, generation: int, day: int, frame: bytes, checkpoint: bytes, decisions: bytes) -> None:
        info = json.loads(frame)
        if (info.get("job_id"), info.get("day")) != (self.job_id, day) or day < 0 or not checkpoint:
            raise DayCommitError("Invalid day artifacts")
        digests = tuple(hashlib.sha256(payload).hexdigest() for payload in (frame, checkpoint, decisions))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            metadata = self._identity(conn)
            if metadata["generation"] != generation:
                raise StaleRunWriter("A newer worker owns the run")
            if day <= metadata["committed_day"]:
                row = conn.execute("SELECT frame_hash,checkpoint_hash,decisions_hash FROM days WHERE day=?", (day,)).fetchone()
                if row is not None and tuple(row) == digests:
                    return
                raise DayCommitError("Conflicting replay of a committed day")
            if day != metadata["committed_day"] + 1:
                raise DayCommitError("Unexpected day predecessor")
            conn.execute("""INSERT INTO days(day,predecessor,generation,frame,frame_hash,checkpoint,
                         checkpoint_hash,decisions,decisions_hash) VALUES (?,?,?,?,?,?,?,?,?)""",
                         (day, day - 1, generation, frame, digests[0], checkpoint, digests[1], decisions, digests[2]))
            conn.execute("UPDATE run SET committed_day=? WHERE singleton=1", (day,))

    @staticmethod
    def _verified(row, artifact):
        payload = row[artifact]
        if hashlib.sha256(payload).hexdigest() != row[f"{artifact}_hash"]:
            raise DayCommitError(f"Checksum mismatch in committed {artifact}")
        return payload

    def head(self) -> int:
        with closing(self._connect(read_only=True)) as conn:
            return self._identity(conn)["committed_day"]

    def recover(self):
        with closing(self._connect(read_only=True)) as conn:
            conn.execute("BEGIN")
            day = self._identity(conn)["committed_day"]
            frames = self._frames(conn, day, 0)
            if day == -1:
                return frames, None
            row = conn.execute("SELECT day,checkpoint,checkpoint_hash,decisions,decisions_hash,state_version FROM days WHERE day=?", (day,)).fetchone()
            if not row or row["state_version"] != 1:
                raise DayCommitError("Missing or unsupported committed checkpoint")
            self._verified(row, "decisions")
            return frames, self._verified(row, "checkpoint")

    def frame_bytes(self, since=0):
        with closing(self._connect(read_only=True)) as conn:
            conn.execute("BEGIN")
            day = self._identity(conn)["committed_day"]
            return self._frames(conn, day, since)

    def _frames(self, conn, day, since):
        rows = conn.execute(
            "SELECT day,predecessor,frame,frame_hash FROM days WHERE day BETWEEN ? AND ? ORDER BY day", (since, day)
        ).fetchall()
        if len(rows) != max(0, day - since + 1):
            raise DayCommitError("Missing committed frame")
        frames = []
        for expected, row in enumerate(rows, since):
            payload = self._verified(row, "frame")
            info = json.loads(payload)
            if (row["day"], row["predecessor"], info.get("job_id"), info.get("day")) != (
                expected, expected - 1, self.job_id, expected
            ):
                raise DayCommitError("Invalid committed frame sequence")
            frames.append(payload)
        return frames

    def decisions_through(self, day: int):
        with closing(self._connect(read_only=True)) as conn:
            conn.execute("BEGIN")
            head = self._identity(conn)["committed_day"]
            for row in conn.execute("SELECT decisions,decisions_hash FROM days WHERE day<=? ORDER BY day", (min(day, head),)):
                yield self._verified(row, "decisions")
