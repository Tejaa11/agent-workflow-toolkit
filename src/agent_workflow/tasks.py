"""Named, synchronous units of work."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Task:
    """Wrap a callable that accepts one value and returns one value."""

    name: str
    function: Callable[[Any], Any]

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Task name must be a non-empty string")
        if not callable(self.function):
            raise TypeError("Task function must be callable")

    def run(self, value: Any) -> Any:
        result = self.function(value)
        if inspect.isawaitable(result):
            # Dispose of fresh coroutines without disturbing work already in progress.
            if (
                inspect.iscoroutine(result)
                and inspect.getcoroutinestate(result) == inspect.CORO_CREATED
            ):
                result.close()
            raise TypeError("Tasks must be synchronous and cannot return awaitables")
        return result
