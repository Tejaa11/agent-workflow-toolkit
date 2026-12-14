# Agent Workflow Toolkit

[![Python CI](https://github.com/shindepratish/agent-workflow-toolkit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shindepratish/agent-workflow-toolkit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A lightweight, modular Python toolkit for building and inspecting AI agent workflows without depending on a particular AI provider.

**Status:** Early development (0.1.0). Not yet production-ready or published to PyPI.

[Quick start](#quick-start) · [Execution tracking](#execution-tracking) · [Contribute](#contribute) · [Architecture](docs/architecture.md)

## Why this project?

When an application chains multiple steps together, it can be difficult to determine which step failed and how long each step took. This toolkit explores a small, explicit workflow API for Python functions, with opt-in execution reports.

- Compose named synchronous tasks and pass results between them.
- Inspect ordered task status, elapsed time, and failure metadata.
- Preserve the original exception when a task fails.
- Run locally with no AI API key and no external runtime dependencies.

This is a deliberately narrow workflow building block, not a full agent framework or an AI model integration. We welcome concrete use cases and feedback about where this approach is useful.

## Quick start

Requires Python 3.10 or newer. CI currently tests Python 3.10–3.13 on Ubuntu.

```sh
git clone https://github.com/shindepratish/agent-workflow-toolkit.git
cd agent-workflow-toolkit
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python examples/basic_workflow.py
python -m pytest
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`. Windows and macOS compatibility are not yet covered by CI.

```python
from agent_workflow import Task, Workflow

workflow = Workflow([
    Task("normalize", lambda text: text.strip().lower()),
    Task("summarize", lambda text: {"text": text, "words": len(text.split())}),
])
print(workflow.run("  Hello world  "))
# {'text': 'hello world', 'words': 2}
```

Tasks must be synchronous. Returning an awaitable (including from an `async def` task) fails the task with a `TypeError` as the cause of `TaskExecutionError`. The runner never awaits results.

Returning an unstarted native coroutine transfers responsibility for closing it to the runner. It closes the coroutine without executing its body, so tasks must not return a coroutine they intend to use later. The caller remains responsible for already-started coroutines, futures and other awaitables. The runner neither closes nor cancels them.

Each task receives the preceding task's output. An empty workflow returns its input. A task failure stops execution and raises TaskExecutionError, preserving the original exception as its cause.

```mermaid
flowchart LR
    A[Input] --> B[Named task A]
    B --> C[Named task B]
    C --> D[Output]
    B -.-> E[Optional execution report]
    C -.-> E
```

## Execution tracking

Opt in to per-run status and elapsed time:

```python
output, report = workflow.run_with_report("  Hello world  ")
print(report.status)  # succeeded
for task in report.tasks:
    print(task.index, task.name, task.status, task.elapsed_seconds)
```

On failure, the same exception behavior is preserved, with a partial execution report attached:

```python
from agent_workflow import TaskExecutionError

def fail(value):
    raise ValueError("invalid request")

broken = Workflow([Task("validate", fail), Task("later", str)])
try:
    broken.run_with_report("input")
except TaskExecutionError as error:
    print(error.report.status)  # failed
    print(error.report.tasks[0].error_type)  # ValueError
    print(error.report.tasks[1].status)  # skipped
```

Export a report as JSON-ready data, or straight to a string, with no extra dependency:

```python
output, report = workflow.run_with_report("input")
report.to_dict()   # {'status': 'succeeded', 'elapsed_seconds': 0.5, 'tasks': [...]}
report.to_json()   # the same as one JSON string; to_json(indent=2) pretty-prints
```

Each task is `{"index", "name", "status", "elapsed_seconds", "error_type"}`. A skipped task and a succeeded one both have `error_type: null`, and a skipped task has `elapsed_seconds: null`. An empty workflow exports `"tasks": []`. The export contains only what the dataclasses hold — no inputs, outputs, exception messages or tracebacks.

Reports are immutable and contain task names, positions, statuses, elapsed seconds, and exception type names for failed tasks. Skipped tasks have no elapsed time. Inputs, outputs, exception messages and tracebacks are not included in reports. Keep secrets out of task names; the original chained exception can contain sensitive data. The library does not automatically log or export reports. The original `run()` method does not collect reports.

## Contribute

Contributions from new and experienced developers are welcome. Useful work includes reproducible bug reports, regression tests, examples, documentation, and carefully scoped features.

- [Good first issues](https://github.com/shindepratish/agent-workflow-toolkit/labels/good%20first%20issue): approachable contributions.
- [Help wanted](https://github.com/shindepratish/agent-workflow-toolkit/labels/help%20wanted): development opportunities.
- [All open issues](https://github.com/shindepratish/agent-workflow-toolkit/issues): discuss a problem or propose a use case.

Read [CONTRIBUTING.md](CONTRIBUTING.md), check whether someone is already working on the issue, and comment with your proposed approach before undertaking substantial changes. Fork the repository, create a focused branch, implement and test your improvement, then open a pull request against `main`.

Please submit work that genuinely improves the project, not duplicate or artificial activity. Maintainer review and passing CI are required before merging. Follow the [code of conduct](CODE_OF_CONDUCT.md).

## Scope and roadmap

Implemented: synchronous sequential execution, error propagation, optional in-memory execution reports and JSON export of a report.

Proposed, not implemented: wider compatibility testing, retry policies, async execution, persistence, branching and model adapters. See [open issues](https://github.com/shindepratish/agent-workflow-toolkit/issues) for current priorities. New capabilities should be justified by concrete developer needs.

The synchronous runner is intended only for synchronous tasks. Do not use untrusted task functions. See [architecture](docs/architecture.md) for implementation details and [security policy](SECURITY.md) for reporting and limitations.

## License

MIT licensed. See [LICENSE](LICENSE).
