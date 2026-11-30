"""Lab 4: the application skeleton: app factory, settings from the environment, versioned routers."""

import pytest

from harness import run_in_lab

LAB = 4


def test_health_reports_app_name_from_settings(api):
    resp = api.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "app": "Task Management API", "environment": "local"}


def test_tasks_list_returns_two_dummy_tasks(api):
    resp = api.get("/api/v1/tasks")
    assert resp.status_code == 200
    tasks = resp.json()
    assert len(tasks) == 2
    assert [task["id"] for task in tasks] == [1, 2]
    for task in tasks:
        assert set(task) == {"id", "title", "description", "status", "priority", "due_date",
                             "created_at", "updated_at"}
        assert task["status"] in ("todo", "in_progress", "done")
        assert task["priority"] in ("low", "medium", "high")


def test_docs_page_is_served(api):
    assert api.get("/docs").status_code == 200


def test_openapi_has_v1_prefix(api):
    paths = api.get("/openapi.json").json()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/tasks" in paths
    assert all(path.startswith("/api/v1/") for path in paths)


def test_unprefixed_paths_do_not_exist(api):
    assert api.get("/tasks").status_code == 404
    assert api.get("/health").status_code == 404


def test_env_var_overrides_setting():
    code = "from app.config import get_settings; print(get_settings().app_name)"
    result = run_in_lab(4, ["uv", "run", "python", "-c", code], with_services=False,
                        env={"APP_NAME": "X"})
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "X"


def test_bad_value_in_environment_stops_start_up():
    code = "from app.config import get_settings; get_settings()"
    result = run_in_lab(4, ["uv", "run", "python", "-c", code], with_services=False,
                        env={"API_PORT": "not-a-number"})
    assert result.returncode != 0
    assert "api_port" in result.stderr
