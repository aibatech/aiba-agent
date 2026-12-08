"""Cooperative cancellation/fencing at provider and tool boundaries."""
from contextvars import ContextVar
from contextlib import contextmanager

_probe = ContextVar('aiba_execution_probe', default=None)
_parent_task = ContextVar('aiba_parent_task', default=None)

class ExecutionStopped(RuntimeError):
    pass

def checkpoint():
    probe = _probe.get()
    if probe is not None and not probe():
        raise ExecutionStopped('Execution cancelled or worker claim lost; in-flight effects require reconciliation')

@contextmanager
def execution_scope(probe):
    token = _probe.set(probe)
    try:
        checkpoint()
        yield
    finally:
        _probe.reset(token)


def current_parent_task():
    return _parent_task.get()


@contextmanager
def parent_task_scope(task_id):
    identity = _parent_task.set(task_id)
    try:
        yield
    finally:
        _parent_task.reset(identity)
