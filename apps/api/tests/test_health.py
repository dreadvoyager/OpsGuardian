from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from apps.api.app.config import Settings
from apps.api.app.main import create_app, database_is_ready


def test_liveness_exposes_no_dependency_details() -> None:
    response = TestClient(create_app()).get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live"}


def test_readiness_fails_closed_without_database() -> None:
    with patch("apps.api.app.main.database_is_ready", return_value=False):
        response = TestClient(create_app()).get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "dependencies": {"database": "unavailable"},
    }
    assert "url" not in response.text.lower()
    assert "password" not in response.text.lower()


def test_readiness_reports_ready_database() -> None:
    with patch("apps.api.app.main.database_is_ready", return_value=True):
        response = TestClient(create_app()).get("/health/ready")
    assert response.status_code == 200
    assert response.json()["dependencies"] == {"database": "ready"}


def test_database_readiness_handles_missing_and_connection_failure() -> None:
    assert database_is_ready(Settings(app_env="test", database_url="")) is False
    with patch("apps.api.app.main.create_engine", side_effect=RuntimeError("synthetic")):
        assert (
            database_is_ready(
                Settings(app_env="test", database_url="postgresql+psycopg://invalid/test")
            )
            is False
        )


def test_database_readiness_executes_probe_and_disposes_engine() -> None:
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    with patch("apps.api.app.main.create_engine", return_value=engine):
        assert (
            database_is_ready(
                Settings(app_env="test", database_url="postgresql+psycopg://local/test")
            )
            is True
        )
    connection.execute.assert_called_once()
    engine.dispose.assert_called_once()


def test_production_rejects_demo_mode() -> None:
    with pytest.raises(ValueError, match="demo mode is forbidden"):
        Settings(app_env="production", demo_mode=True)
