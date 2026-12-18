"""Provider-independent contract for a single desktop analysis."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RequestSettings:
    model: str
    reasoning_effort: str
    language: str
    timeout: int


class AnalysisError(Exception):
    """A user-visible failure without credentials, image data or API bodies."""


class AnalysisProvider(Protocol):
    def analyze(self, png: bytes, settings: RequestSettings) -> str:
        """Return a completed, nonempty answer or raise AnalysisError."""
        ...
