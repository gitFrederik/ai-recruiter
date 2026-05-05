"""FastAPI smoke tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health(db):
    from ai_recruiter.api.app import app

    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["llm_mode"] == "stub"


def test_create_evaluation_returns_id(db, sample_role_path, sample_resumes_dir):
    from ai_recruiter.api.app import app

    client = TestClient(app)
    r = client.post(
        "/evaluations",
        json={
            "role_yaml_path": str(sample_role_path),
            "applicants_path": str(sample_resumes_dir),
            "top_n": 3,
        },
        headers={"X-Org-Id": "test-org"},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["evaluation_id"].startswith("eval-")
    assert body["status"] == "pending"


def test_get_unknown_evaluation_404s(db):
    from ai_recruiter.api.app import app

    client = TestClient(app)
    r = client.get("/evaluations/eval-does-not-exist", headers={"X-Org-Id": "test-org"})
    assert r.status_code == 404
