"""Branch protocol and shared result contract for verification branches."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class BranchResult:
    """Standardized internal prediction result emitted by any branch."""

    score: float
    status: str
    summary: str
    features: dict[str, Any] = field(default_factory=dict)


class Branch(Protocol):
    """Protocol that every independent verification branch must satisfy."""

    def predict(self, inputs: dict[str, Any]) -> BranchResult:
        """Compute branch prediction from normalized request inputs."""
        ...
