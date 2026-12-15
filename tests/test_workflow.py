import pytest

from agent_workflow import Task, TaskExecutionError, Workflow


def test_sequential_execution():
    workflow = Workflow([
        Task("increment", lambda value: value + 1),
        Task("double", lambda value: value * 2),
    ])
    assert workflow.run(3) == 8


def test_empty_workflow_returns_input():
    value = object()
    assert Workflow([]).run(value) is value


def test_failure_stops_execution_and_preserves_cause():
    visited = []

    def fail(value):
        raise ValueError("invalid input")

    workflow = Workflow([
        Task("fail", fail),
        Task("not reached", lambda value: visited.append(value)),
    ])
    with pytest.raises(TaskExecutionError) as caught:
        workflow.run(1)
    assert caught.value.task_name == "fail"
    assert isinstance(caught.value.__cause__, ValueError)
    assert visited == []


@pytest.mark.parametrize("name", ["", "  ", None])
def test_invalid_task_name(name):
    with pytest.raises(ValueError):
        Task(name, lambda value: value)


def test_invalid_task_function():
    with pytest.raises(TypeError):
        Task("invalid", None)


def test_invalid_workflow_member():
    with pytest.raises(TypeError):
        Workflow([object()])


def test_workflow_can_be_reused():
    workflow = Workflow([Task("double", lambda value: value * 2)])
    assert workflow.run(2) == 4
    assert workflow.run(5) == 10


def test_run_first_task_failure_skips_remaining_tasks():
    called = False

    def fail(_value):
        raise ValueError("boom")

    def second(value):
        nonlocal called
        called = True
        return value + 1

    workflow = Workflow([Task("first", fail), Task("second", second)])
    with pytest.raises(TaskExecutionError) as exc_info:
        workflow.run(1)

    assert not called
    assert exc_info.value.task_name == "first"
    assert exc_info.value.report is None
    assert isinstance(exc_info.value.__cause__, ValueError)


def test_run_last_task_failure():
    def fail(_value):
        raise RuntimeError("end")

    workflow = Workflow([Task("first", lambda v: v + 1), Task("last", fail)])
    with pytest.raises(TaskExecutionError) as exc_info:
        workflow.run(1)

    assert exc_info.value.task_name == "last"
    assert exc_info.value.report is None
    assert isinstance(exc_info.value.__cause__, RuntimeError)


def test_workflow_can_be_reused_after_failure():
    def positive_double(value):
        if value < 0:
            raise ValueError("negative")
        return value * 2

    workflow = Workflow([Task("positive_double", positive_double)])
    with pytest.raises(TaskExecutionError):
        workflow.run(-1)

    assert workflow.run(4) == 8
