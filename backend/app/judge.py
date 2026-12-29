"""Phase 1 exposes no transport, API credentials or model implementation."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class StepContext:
    """Sanitized current action and preceding observations only."""

    task: str
    action: str
    observations: tuple[str, ...]


class Judge(Protocol):
    def classify(self, step: StepContext) -> dict[str, str]: ...


class DisabledJudge:
    def classify(self, step: StepContext) -> dict[str, str]:
        return {"status": "unjudged", "error_code": "judge_disabled"}
