import asyncio
import inspect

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


@pytest.mark.parametrize("tracked", [False, True])
def test_awaitable_result_stops_workflow(tracked):
    visited = []

    async def async_task(value):
        visited.append(value)

    class AsyncCallable:
        async def __call__(self, value):
            visited.append(value)

    coroutine = async_task(1)
    try:
        for function in (async_task, AsyncCallable(), lambda value: coroutine):
            workflow = Workflow([
                Task("async", function),
                Task("later", visited.append),
            ])
            run = workflow.run_with_report if tracked else workflow.run
            with pytest.raises(TaskExecutionError) as caught:
                run(1)
            error = caught.value
            assert error.task_name == "async"
            assert isinstance(error.__cause__, TypeError)
            assert "synchronous" in str(error.__cause__)
            assert visited == []
            if tracked:
                assert error.report.status == "failed"
                failed, skipped = error.report.tasks
                assert (failed.status, failed.error_type) == ("failed", "TypeError")
                assert skipped.status == "skipped"
            else:
                assert error.report is None
        assert inspect.getcoroutinestate(coroutine) == inspect.CORO_CLOSED
    finally:
        coroutine.close()


def test_rejecting_a_future_leaves_it_pending():
    loop = asyncio.new_event_loop()
    try:
        future = loop.create_future()
        with pytest.raises(TypeError, match="synchronous"):
            Task("future", lambda value: future).run(None)
        assert not future.done()
    finally:
        loop.close()


def test_custom_awaitable_is_rejected_without_awaiting_or_closing():
    class Awaitable:
        def __await__(self):
            pytest.fail("the runner must not await the result")

        def close(self):
            pytest.fail("the runner must not close a caller-owned awaitable")

    with pytest.raises(TypeError, match="synchronous"):
        Task("custom", lambda value: Awaitable()).run(None)


def test_suspended_coroutine_remains_owned_by_the_caller():
    class Pause:
        def __await__(self):
            yield

    async def work():
        await Pause()

    coroutine = work()
    try:
        coroutine.send(None)
        assert inspect.getcoroutinestate(coroutine) == inspect.CORO_SUSPENDED
        with pytest.raises(TypeError, match="synchronous"):
            Task("suspended", lambda value: coroutine).run(None)
        assert inspect.getcoroutinestate(coroutine) == inspect.CORO_SUSPENDED
    finally:
        coroutine.close()
    assert inspect.getcoroutinestate(coroutine) == inspect.CORO_CLOSED
