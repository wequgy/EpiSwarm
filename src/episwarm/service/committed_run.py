"""Snapshot reader shared by the committed run inspection endpoints."""

import json
import pickle
from pathlib import Path

from episwarm.engine.sim import SimulationCheckpoint
from episwarm.population.build import build_synthetic_population
from episwarm.service.day_journal import DayCommitError, RunDayJournal
from episwarm.service.run_inputs import read_inputs


def load_committed_run(directory: Path, job_id: str, digest: str):
    frozen, manifest = read_inputs(digest)
    journal = RunDayJournal(directory, job_id, digest)
    frames, blob = journal.recover()
    if not frames or blob is None:
        raise DayCommitError("No committed day is available for inspection")
    checkpoint = pickle.loads(blob)
    if not isinstance(checkpoint, SimulationCheckpoint) or checkpoint.day != json.loads(frames[-1])["day"]:
        raise DayCommitError("Committed checkpoint and frame do not agree")
    scenario = manifest["effective"]["scenario"]
    population = build_synthetic_population(
        region_dir=frozen / "region", scale_agents=manifest["scale_agents"], random_seed=scenario["random_seed"]
    )
    states = [state["name"] for state in manifest["effective"]["disease"]["states"]]
    return population, checkpoint, states
