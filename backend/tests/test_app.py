import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app


def test_health_and_cors():
    settings = Settings(_env_file=None, app_env="development", cors_origins=None)
    with TestClient(create_app(settings)) as client:
        origin = "http://localhost:5173"
        response = client.get("/health", headers={"Origin": origin})
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["access-control-allow-origin"] == origin
        other = client.get("/health", headers={"Origin": "https://example.org"})
        assert "access-control-allow-origin" not in other.headers


def test_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert Settings(_env_file=None).allowed_origins == []
    monkeypatch.setenv("CORS_ORIGINS", '["https://example.org"]')
    assert Settings(_env_file=None).allowed_origins == ["https://example.org"]


def test_invalid_environment():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="invalid")
