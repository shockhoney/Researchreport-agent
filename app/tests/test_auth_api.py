from __future__ import annotations

from fastapi.testclient import TestClient


def test_auth_register_login_me_and_logout(app):
    with TestClient(app) as client:
        unauthenticated = client.get("/api/auth/me")
        assert unauthenticated.status_code == 401

        register_response = client.post(
            "/api/auth/register",
            json={
                "email": "owner@example.com",
                "password": "strong-password",
                "display_name": "Owner",
            },
        )
        assert register_response.status_code == 201
        assert register_response.json()["user"]["email"] == "owner@example.com"
        assert "research_worker_session" in register_response.cookies

        me_response = client.get("/api/auth/me")
        assert me_response.status_code == 200
        assert me_response.json()["display_name"] == "Owner"

        logout_response = client.post("/api/auth/logout")
        assert logout_response.status_code == 204

        login_response = client.post(
            "/api/auth/login",
            json={"email": "owner@example.com", "password": "strong-password"},
        )
        assert login_response.status_code == 200
        assert client.get("/api/auth/me").status_code == 200


def test_jobs_require_authentication(app):
    with TestClient(app) as client:
        response = client.get("/api/jobs")
        assert response.status_code == 401
