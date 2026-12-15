"""Writes the machine-readable result."""

import json
import time
from pathlib import Path

from dealerflow.models import RunResult, Stage, StageRecord


def to_json(result: RunResult) -> str:
    return json.dumps(result.to_dict(), indent=2)


def write_report(result: RunResult, run_dir: Path) -> None:
    started = time.monotonic()
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "result.json"
    result.artifacts.append(str(path))
    elapsed = round(time.monotonic() - started, 3)
    result.stages.append(StageRecord(Stage.REPORT, True, elapsed, "report written"))
    path.write_text(to_json(result) + "\n")
