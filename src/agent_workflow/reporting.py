"""Immutable, payload-free metadata for a single workflow execution."""

import json
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class TaskReport:
    """A task's outcome; index is its zero-based position in the workflow."""

    index: int
    name: str
    status: Literal["succeeded", "failed", "skipped"]
    elapsed_seconds: float | None
    error_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """This task's metadata as JSON-ready values; missing ones are None."""
        return {
            "index": self.index,
            "name": self.name,
            "status": self.status,
            "elapsed_seconds": self.elapsed_seconds,
            "error_type": self.error_type,
        }


@dataclass(frozen=True)
class ExecutionReport:
    """Timing and ordered task outcomes, without inputs or outputs."""

    status: Literal["succeeded", "failed"]
    elapsed_seconds: float
    tasks: tuple[TaskReport, ...]

    def to_dict(self) -> dict[str, Any]:
        """The report as JSON-ready values, with tasks in execution order.

        Only what the dataclasses hold: no inputs, outputs, exception messages
        or tracebacks. An empty report gives an empty task list.
        """
        return {
            "status": self.status,
            "elapsed_seconds": self.elapsed_seconds,
            "tasks": [task.to_dict() for task in self.tasks],
        }

    def to_json(self, indent: int | None = None) -> str:
        """`to_dict()` as a JSON string, for dashboards and log files."""
        return json.dumps(self.to_dict(), indent=indent)
