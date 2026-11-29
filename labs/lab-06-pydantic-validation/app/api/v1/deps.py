from itertools import count
from typing import Any

TaskStore = dict[int, dict[str, Any]]

_store: TaskStore = {}
_ids = count(1)


def get_task_store() -> TaskStore:
    return _store


def get_next_task_id() -> int:
    return next(_ids)
