"""The safety rule of the suite: it never runs against a database that is not a *_test one."""

import pytest

from tests.environment import TEST_DATABASE_URL, require_test_database


@pytest.mark.parametrize("name", ["taskapi", "taskapi_testing", "postgres", ""])
def test_a_database_that_is_not_a_test_database_is_refused(name: str):
    with pytest.raises(RuntimeError, match="_test"):
        require_test_database(f"postgresql+asyncpg://taskapi:taskapi@localhost:5432/{name}")


def test_the_suite_works_in_taskapi_test():
    require_test_database(TEST_DATABASE_URL)  # does not raise
    assert TEST_DATABASE_URL.endswith("/taskapi_test")
