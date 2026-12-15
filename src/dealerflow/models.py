"""Typed contracts shared by every module."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum


class Mode(StrEnum):
    FIXTURE = "fixture"
    DRY_RUN = "dry_run"
    AUTHORIZED_LIVE = "authorized_live"


class Stage(StrEnum):
    INITIALIZE = "INITIALIZE"
    HOMEPAGE = "HOMEPAGE"
    INVENTORY = "INVENTORY"
    VEHICLE = "VEHICLE"
    FORM = "FORM"
    AUTHORIZATION = "AUTHORIZATION"
    SUBMISSION = "SUBMISSION"
    VERIFICATION = "VERIFICATION"
    REPORT = "REPORT"


class Status(StrEnum):
    CONFIRMED = "CONFIRMED"
    SUBMITTED_UNCONFIRMED = "SUBMITTED_UNCONFIRMED"
    DRY_RUN_COMPLETE = "DRY_RUN_COMPLETE"
    AUTHORIZATION_REQUIRED = "AUTHORIZATION_REQUIRED"
    INVENTORY_NOT_FOUND = "INVENTORY_NOT_FOUND"
    VEHICLE_NOT_FOUND = "VEHICLE_NOT_FOUND"
    FORM_NOT_FOUND = "FORM_NOT_FOUND"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    BLOCKED = "BLOCKED"
    TIMEOUT = "TIMEOUT"
    ERROR = "ERROR"

    @property
    def exit_code(self) -> int:
        if self in (Status.CONFIRMED, Status.DRY_RUN_COMPLETE):
            return 0
        return 1 if self is Status.ERROR else 2


class StageStop(Exception):
    """Raised by a stage to end the run with a classified status."""

    def __init__(self, status: Status, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


@dataclass
class StageRecord:
    stage: Stage
    completed: bool
    elapsed_seconds: float
    detail: str


@dataclass
class Rejection:
    """A page that was opened during discovery and turned out to be wrong."""

    stage: Stage
    url: str
    reason: str


@dataclass
class RunResult:
    run_id: str
    mode: Mode
    homepage_url: str
    inventory_url: str | None = None
    vehicle_url: str | None = None
    stage: Stage = Stage.INITIALIZE  # last stage reached before REPORT
    status: Status = Status.ERROR
    elapsed_seconds: float = 0.0
    submission_attempted: bool = False
    consents_given: list[str] = field(default_factory=list)
    receipt_evidence: str | None = None
    failure_reason: str | None = None
    artifacts: list[str] = field(default_factory=list)
    stages: list[StageRecord] = field(default_factory=list)
    rejected_candidates: list[Rejection] = field(default_factory=list)

    @property
    def counts_toward_live_target(self) -> bool:
        return self.status is Status.CONFIRMED and self.mode is Mode.AUTHORIZED_LIVE

    def to_dict(self) -> dict:
        return asdict(self) | {"counts_toward_live_target": self.counts_toward_live_target}
