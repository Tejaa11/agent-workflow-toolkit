import json
from dataclasses import FrozenInstanceError, asdict

import pytest

from agent_workflow import ExecutionReport, Task, TaskExecutionError, Workflow
import agent_workflow.workflow as workflow_module


def set_clock(monkeypatch, *values):
    ticks = iter(values)
    monkeypatch.setattr(workflow_module, "perf_counter", lambda: next(ticks))


def test_success_report_preserves_output_order_and_timing(monkeypatch):
    set_clock(monkeypatch, 0.0, 1.0, 3.0, 4.0, 7.0, 8.0)
    workflow = Workflow([
        Task("increment", lambda value: value + 1),
        Task("double", lambda value: value * 2),
    ])

    output, report = workflow.run_with_report(3)

    assert output == 8
    assert isinstance(report, ExecutionReport)
    assert report.status == "succeeded"
    assert report.elapsed_seconds == 8.0
    assert [(t.index, t.name, t.status, t.elapsed_seconds, t.error_type)
            for t in report.tasks] == [
        (0, "increment", "succeeded", 2.0, None),
        (1, "double", "succeeded", 3.0, None),
    ]


def test_failure_report_tracks_skipped_tasks_and_preserves_cause(monkeypatch):
    set_clock(monkeypatch, 0.0, 1.0, 3.0, 4.0, 5.0, 6.0)
    visited = []

    def fail(value):
        raise ValueError("private error detail")

    workflow = Workflow([
        Task("first", lambda value: value + 1),
        Task("fail", fail),
        Task("later", lambda value: visited.append(value)),
    ])

    with pytest.raises(TaskExecutionError) as caught:
        workflow.run_with_report(2)

    error = caught.value
    assert error.task_name == "fail"
    assert isinstance(error.__cause__, ValueError)
    report = error.report
    assert report.status == "failed"
    assert report.elapsed_seconds == 6.0
    assert [(t.index, t.status, t.elapsed_seconds, t.error_type)
            for t in report.tasks] == [
        (0, "succeeded", 2.0, None),
        (1, "failed", 1.0, "ValueError"),
        (2, "skipped", None, None),
    ]
    assert visited == []
    assert "private error detail" not in repr(asdict(report))


def test_empty_report(monkeypatch):
    set_clock(monkeypatch, 0.0, 0.5)
    value = object()
    output, report = Workflow([]).run_with_report(value)
    assert output is value
    assert report == ExecutionReport("succeeded", 0.5, ())


def test_reports_do_not_capture_payloads_or_mutate_previous_runs():
    workflow = Workflow([Task("identity", lambda value: value)])
    first, report1 = workflow.run_with_report("secret-first-payload")
    second, report2 = workflow.run_with_report("secret-second-payload")
    assert first == "secret-first-payload"
    assert second == "secret-second-payload"
    assert report1 is not report2
    assert len(report1.tasks) == len(report2.tasks) == 1
    assert "secret-" not in repr(asdict(report1))
    assert "secret-" not in repr(asdict(report2))


def test_report_metadata_is_immutable():
    _, report = Workflow([Task("identity", lambda value: value)]).run_with_report(1)
    with pytest.raises(FrozenInstanceError):
        report.status = "failed"
    with pytest.raises(FrozenInstanceError):
        report.tasks[0].name = "changed"
    assert isinstance(report.tasks, tuple)


def test_duplicate_names_distinguished_by_index():
    workflow = Workflow([
        Task("same", lambda value: value + 1),
        Task("same", lambda value: value + 1),
    ])
    output, report = workflow.run_with_report(0)
    assert output == 2
    assert [(t.index, t.name) for t in report.tasks] == [(0, "same"), (1, "same")]


def test_regular_run_does_not_collect_metadata(monkeypatch):
    def unexpected_clock():
        raise AssertionError("regular run should not read the clock")

    monkeypatch.setattr(workflow_module, "perf_counter", unexpected_clock)
    assert Workflow([Task("identity", lambda value: value)]).run(7) == 7

    def fail(value):
        raise ValueError("failure")

    with pytest.raises(TaskExecutionError) as caught:
        Workflow([Task("fail", fail)]).run(7)
    assert caught.value.report is None
    assert isinstance(caught.value.__cause__, ValueError)


def test_interrupt_is_not_converted_to_task_failure():
    def interrupt(value):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        Workflow([Task("interrupt", interrupt)]).run_with_report(None)


def test_export_successful_report_as_json_ready_data():
    _, report = Workflow([Task("identity", lambda value: value)]).run_with_report(1)

    assert report.to_dict() == {
        "status": "succeeded",
        "elapsed_seconds": report.elapsed_seconds,
        "tasks": [{
            "index": 0,
            "name": "identity",
            "status": "succeeded",
            "elapsed_seconds": report.tasks[0].elapsed_seconds,
            "error_type": None,
        }],
    }
    assert json.loads(report.to_json()) == report.to_dict()


def test_export_failed_report_marks_skipped_tasks_as_null():
    def fail(value):
        raise ValueError("private error detail")

    workflow = Workflow([Task("ok", lambda value: value), Task("fail", fail), Task("later", fail)])
    with pytest.raises(TaskExecutionError) as caught:
        workflow.run_with_report(1)

    exported = caught.value.report.to_dict()
    assert exported["status"] == "failed"
    assert [(t["index"], t["status"], t["error_type"]) for t in exported["tasks"]] == [
        (0, "succeeded", None),
        (1, "failed", "ValueError"),
        (2, "skipped", None),
    ]
    assert exported["tasks"][2]["elapsed_seconds"] is None


def test_export_empty_report_has_no_tasks():
    _, report = Workflow([]).run_with_report(1)

    assert report.to_dict() == {
        "status": "succeeded",
        "elapsed_seconds": report.elapsed_seconds,
        "tasks": [],
    }


def test_export_carries_no_payloads_messages_or_tracebacks():
    def fail(value):
        raise ValueError("secret-message")

    with pytest.raises(TaskExecutionError) as caught:
        Workflow([Task("secret-task-name", fail)]).run_with_report("secret-payload")

    dumped = caught.value.report.to_json()
    assert "secret-payload" not in dumped
    assert "secret-message" not in dumped
    assert "Traceback" not in dumped
    assert "secret-task-name" in dumped  # task names are documented as exported


def test_export_pretty_json_round_trips():
    _, report = Workflow([Task("identity", lambda value: value)]).run_with_report(1)

    pretty = report.to_json(indent=2)
    assert "\n" in pretty
    assert json.loads(pretty) == report.to_dict()
