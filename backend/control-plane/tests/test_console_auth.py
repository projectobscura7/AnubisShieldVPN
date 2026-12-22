from __future__ import annotations

import base64

from fastapi.testclient import TestClient

from app import main


def _basic_auth_header(username: str, password: str) -> dict[str, str]:
    encoded = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {encoded}"}


def test_dashboard_requires_admin_basic_auth(monkeypatch) -> None:
    monkeypatch.setattr(main.settings, "api_admin_bearer_token", "test-admin-secret")
    client = TestClient(main.app)

    response = client.get("/dashboard")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == 'Basic realm="AnubisShield Control Plane"'


def test_dashboard_accepts_valid_admin_basic_auth(monkeypatch) -> None:
    monkeypatch.setattr(main.settings, "api_admin_bearer_token", "test-admin-secret")
    client = TestClient(main.app)

    response = client.get("/dashboard", headers=_basic_auth_header("admin", "test-admin-secret"))

    assert response.status_code == 200
    assert "AnubisShield Control Plane" in response.text


def test_openapi_requires_admin_basic_auth(monkeypatch) -> None:
    monkeypatch.setattr(main.settings, "api_admin_bearer_token", "test-admin-secret")
    client = TestClient(main.app)

    response = client.get("/openapi.json")

    assert response.status_code == 401

    auth_response = client.get(
        "/openapi.json",
        headers=_basic_auth_header("admin", "test-admin-secret"),
    )

    assert auth_response.status_code == 200
    assert auth_response.json()["info"]["title"] == "AnubisShield Control Plane"
