from uuid import uuid4

from app.main import app
from fastapi.testclient import TestClient

API = "/api/v1"


def sandbox(role="compliance"):
    return {"X-Demo-Session": str(uuid4()), "X-Demo-Role": role}


def test_document_access_retrieval_and_citation():
    with TestClient(app) as client:
        document = "privileged-access-register"
        employee = sandbox("employee")
        security = {**employee, "X-Demo-Role": "security"}
        assert (
            client.get(f"{API}/documents/{document}", headers=employee).status_code
            == 404
        )
        assert (
            client.get(
                f"{API}/documents/{document}/chunks", headers=employee
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"{API}/documents/{document}/versions", headers=employee
            ).status_code
            == 404
        )
        assert (
            client.get(f"{API}/documents/{document}", headers=security).status_code
            == 200
        )
        payload = {
            "query": "What is the emergency activation reference AV-GLASS-WISTERIA?",
            "mode": "lexical",
            "filters": {"document_id": document},
        }
        restricted = client.post(
            f"{API}/assistant/query", json=payload, headers=employee
        )
        assert restricted.status_code == 200
        assert not restricted.json()["sufficient"]
        assert not restricted.json()["hits"]
        assert "WISTERIA" not in restricted.text
        privileged = client.post(
            f"{API}/assistant/query", json=payload, headers=security
        )
        assert privileged.status_code == 200
        assert any(
            citation["document_id"] == document
            for citation in privileged.json()["citations"]
        )
        assert client.get(f"{API}/traces", headers=employee).json() == [] or all(
            item["role"] == "employee"
            for item in client.get(f"{API}/traces", headers=employee).json()
        )


def test_upload_validation_duplicate_isolation_and_reset():
    with TestClient(app) as client:
        donor, stranger = sandbox(), sandbox()
        upload = {
            "file": (
                "demo.txt",
                b"# Orchid Control\n\nSynthetic document for sandbox tests.",
            )
        }
        invalid = {"file": ("demo.exe", b"unsupported")}
        assert (
            client.post(
                f"{API}/documents/upload", files=invalid, headers=donor
            ).status_code
            == 422
        )
        response = client.post(f"{API}/documents/upload", files=upload, headers=donor)
        assert response.status_code == 201, response.text
        identifier = response.json()["id"]
        assert (
            client.post(
                f"{API}/documents/upload", files=upload, headers=donor
            ).status_code
            == 409
        )
        assert (
            client.get(f"{API}/documents/{identifier}", headers=stranger).status_code
            == 404
        )
        assert (
            client.get(f"{API}/documents/{identifier}", headers=donor).status_code
            == 200
        )
        assert client.post(f"{API}/demo/reset", headers=donor).is_success
        assert (
            client.get(f"{API}/documents/{identifier}", headers=donor).status_code
            == 404
        )


def test_api_validates_input_and_role():
    with TestClient(app) as client:
        assert client.get("/openapi.json").status_code == 200
        route = f"{API}/search"
        assert (
            client.post(route, json={"query": "Retention", "top_k": 99}).status_code
            == 422
        )
        assert client.post(route, json={"query": " " * 4}).status_code == 422
        assert (
            client.post(route, json={"query": "Retention", "mode": "bogus"}).status_code
            == 422
        )
        assert (
            client.get(f"{API}/documents", headers={"X-Demo-Role": "root"}).status_code
            == 422
        )
        assert (
            client.post(
                f"{API}/assessments/run", headers=sandbox("employee")
            ).status_code
            == 403
        )


def test_primary_assessment_conflict_review_and_export():
    with TestClient(app) as client:
        headers = sandbox()
        result = client.post(f"{API}/assessments/run", headers=headers)
        assert result.status_code == 200, result.text
        assessment = result.json()
        assert assessment["id"]
        assert any(
            control["id"] == "CTL-BKP-01" and control["status"] == "Partial Evidence"
            for control in assessment["controls"]
        )
        assert any(
            {conflict["policy_a"], conflict["policy_b"]}
            == {
                "data-retention-v2",
                "customer-records-disposal",
            }
            for conflict in assessment["conflicts"]
        )
        assert (
            client.get(
                f"{API}/assessments/{assessment['id']}", headers=sandbox()
            ).status_code
            == 404
        )
        queue = client.get(f"{API}/reviews", headers=headers).json()
        assert queue
        target = queue[0]["id"]
        change = client.post(
            f"{API}/reviews/{target}/decision",
            headers=headers,
            json={
                "status": "In Review",
                "reason": "Compare approved source evidence.",
            },
        )
        assert change.status_code == 200, change.text
        report = client.get(f"{API}/reports/export", headers=headers)
        assert (
            report.status_code == 200 and "text/csv" in report.headers["content-type"]
        )
        assert "CTL-BKP-01" in report.text
