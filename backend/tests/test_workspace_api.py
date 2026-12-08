"""REST integration coverage for sandbox boundaries and the primary workflow."""

from uuid import uuid4

from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)
api = "/api/v1"


def sandbox(role="compliance"):
    return {"X-Demo-Role": role, "X-Demo-Session": str(uuid4())}


def test_guided_workflow_and_reset():
    headers = sandbox()
    assert client.get("/health").json() == {"status": "ok"}
    assert (
        client.get(f"{api}/dashboard", headers=headers).json()["metrics"]["documents"]
        >= 20
    )
    response = client.post(f"{api}/assessments/run", headers=headers)
    assert response.status_code == 200, response.text
    assessment = response.json()
    assert assessment["findings"]
    assert assessment["conflicts"]
    assert (
        client.get(f"{api}/assessments/{assessment['id']}", headers=headers).status_code
        == 200
    )
    assert (
        client.get(
            f"{api}/assessments/{assessment['id']}", headers=sandbox()
        ).status_code
        == 404
    )
    finding = assessment["findings"][0]["id"]
    decision = client.post(
        f"{api}/reviews/{finding}/decision",
        headers=headers,
        json={
            "status": "In Review",
            "reason": "Validate the supporting documents.",
        },
    )
    assert decision.status_code == 200, decision.text
    assert (
        client.get(f"{api}/reports/export", headers=headers)
        .headers["content-type"]
        .startswith("text/csv")
    )
    assert (
        client.get(
            f"{api}/traces/{assessment['trace_id']}", headers=headers
        ).status_code
        == 200
    )
    assert client.post(f"{api}/demo/reset", headers=headers).status_code == 200
    assert client.get(f"{api}/traces", headers=headers).json() == []


def test_upload_scope_and_duplicate():
    headers = sandbox()
    files = {
        "file": (
            "sandbox-notes.txt",
            b"Fictional controlled evidence about a sandbox-only review.",
        )
    }
    response = client.post(f"{api}/documents/upload", headers=headers, files=files)
    assert response.status_code == 201, response.text
    identifier = response.json()["id"]
    employee = {**headers, "X-Demo-Role": "employee"}
    assert (
        client.get(f"{api}/documents/{identifier}/chunks", headers=headers).status_code
        == 200
    )
    assert (
        client.get(f"{api}/documents/{identifier}", headers=employee).status_code == 404
    )
    assert (
        client.get(f"{api}/documents/{identifier}", headers=sandbox()).status_code
        == 404
    )
    assert (
        client.post(f"{api}/documents/upload", headers=headers, files=files).status_code
        == 409
    )
    assert (
        client.post(
            f"{api}/documents/upload", headers=employee, files=files
        ).status_code
        == 403
    )
    assert client.post(f"{api}/demo/reset", headers=headers).status_code == 200


def test_query_validation_and_body_limits():
    headers = sandbox()
    assert (
        client.post(
            f"{api}/search", headers=headers, json={"query": "policy", "top_k": 25}
        ).status_code
        == 422
    )
    assert (
        client.post(f"{api}/search", headers=headers, content=b"x" * 70000).status_code
        == 413
    )
    assert client.post(f"{api}/assessments/run").status_code == 400


def test_langgraph_runs_the_typed_assessment():
    import pytest

    pytest.importorskip("langgraph.graph")
    headers = sandbox()
    result = client.post(f"{api}/assessments/run", headers=headers)
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["workflow"] == "langgraph"
    assert payload["steps"][0]["node"] == "Document Analysis"
    assert payload["steps"][-1]["node"] == "Human Review Handoff"
    client.post(f"{api}/demo/reset", headers=headers).raise_for_status()
