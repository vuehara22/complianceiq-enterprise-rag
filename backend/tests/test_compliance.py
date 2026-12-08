"""Exercise the complete synthetic assessment and governance contracts."""

from copy import deepcopy

import pytest
from app.compliance import assess, detect_conflicts, report, seed_documents, transition

ASSESSMENT_DATE = "2026-12-08"


@pytest.fixture(scope="module")
def documents():
    return seed_documents()


def test_seed_corpus_retains_metadata_from_all_four_formats(documents):
    assert len(documents) == 36
    assert {record["filename"].rsplit(".", 1)[-1] for record in documents} == {"docx", "md", "pdf", "txt"}
    by_id = {record["id"]: record for record in documents}
    assert by_id["access-management-v1"]["status"] == "superseded"
    assert by_id["access-management-v2"]["supersedes"] == "access-management-v1"
    assert by_id["privileged-access-register"]["roles"] == ["security"]
    assert all(document["chunks"] for document in documents)


def test_assessment_reports_gaps_approvals_expiration_and_complete_evidence(documents):
    result = assess(documents, ASSESSMENT_DATE)
    by_id = {control["id"]: control for control in result["controls"]}
    assert by_id["CTL-SEC-02"]["status"] == "Evidence Missing"
    assert by_id["CTL-VND-01"]["status"] == "Partial Evidence"
    assert by_id["CTL-VND-01"]["missing"] == ["vendor-assessment-meridian"]
    assert by_id["CTL-IR-01"]["status"] == "Review Required"
    assert by_id["CTL-ENC-01"]["status"] == "Evidence Available"
    assert by_id["CTL-BKP-01"]["missing"] == ["backup-restoration-test"]
    assert by_id["CTL-AST-02"]["status"] == "Not Applicable"
    findings = {(item["control_id"], item["category"]) for item in result["findings"]}
    assert ("CTL-PEO-01", "Missing approval") in findings
    assert ("CTL-AST-01", "Expired evidence") in findings
    assert ("CTL-SEC-02", "Missing control owner") in findings
    assert (None, "Outdated policy") in findings
    assert (None, "Suspicious document content") in findings
    assert len(result["steps"]) == 6
    assert result["steps"][3]["node"] == "Policy Consistency"


def test_conflicts_are_scoped_current_and_grounded(documents):
    conflicts = detect_conflicts(documents, ASSESSMENT_DATE)
    by_key = {conflict["key"]: conflict for conflict in conflicts}
    assert set(by_key) == {"customer-records.retention-days", "change.executive-approval-threshold-minutes"}
    retention = by_key["customer-records.retention-days"]
    assert retention["scope"] == "US customer production records"
    assert {retention["value_a"], retention["value_b"]} == {"365", "730"}
    assert retention["source_a"]["chunk_id"]
    assert retention["source_b"]["chunk_id"]
    assert not detect_conflicts(documents, "2024-05-01")


def test_invalid_excerpt_and_non_overlapping_active_periods_are_ignored(documents):
    relevant = deepcopy([document for document in documents if document["id"] in {
        "data-retention-v2", "customer-records-disposal",
    }])
    assert len(detect_conflicts(relevant, ASSESSMENT_DATE)) == 1
    relevant[0]["requirements"][0]["excerpt"] = "Fabricated retention language."
    assert not detect_conflicts(relevant, ASSESSMENT_DATE)
    relevant = deepcopy([document for document in documents if document["id"] in {
        "data-retention-v2", "customer-records-disposal",
    }])
    relevant[0]["valid_until"] = "2026-07-01"
    relevant[1]["effective_date"] = "2026-07-02"
    assert not detect_conflicts(relevant, "2026-07-01")
    assert not detect_conflicts(relevant, "2026-07-02")


def test_detects_multiple_active_versions(documents):
    relevant = deepcopy([document for document in documents if document["id"].startswith("access-management")])
    old = next(document for document in relevant if document["id"].endswith("v1"))
    old["status"] = "active"
    old["valid_until"] = None
    result = assess(relevant, ASSESSMENT_DATE)
    duplicates = [finding for finding in result["findings"] if finding["category"] == "Multiple active versions"]
    assert len(duplicates) == 1
    assert set(duplicates[0]["evidence"]) == {"access-management-v1", "access-management-v2"}


def test_flags_conflicting_lineage_only_when_predecessor_is_visible(documents):
    relevant = deepcopy([document for document in documents if document["id"].startswith("access-management")])
    current = next(document for document in relevant if document["id"].endswith("v2"))
    current["effective_date"] = "2023-12-31"
    result = assess(relevant, ASSESSMENT_DATE)
    assert any(finding["category"] == "Conflicting version metadata" for finding in result["findings"])
    limited = assess([current], ASSESSMENT_DATE)
    assert not any(finding["category"] == "Conflicting version metadata" for finding in limited["findings"])


def test_sensitive_transitions_require_reason_and_remediation_details():
    review = {"id": "demo", "status": "Open"}
    review = transition(review, {"status": "in_review"})
    with pytest.raises(ValueError, match="reason"):
        transition(review, {"status": "Confirmed"})
    with pytest.raises(ValueError, match="owner and due date"):
        transition(review, {"status": "Remediation Required", "reason": "Owner should validate coverage."})
    review = transition(review, {
        "status": "Remediation Required",
        "reason": "Obtain a signed artifact.",
        "owner": "Reliability Engineering",
        "due_date": "2027-01-01",
    })
    review = transition(review, {"status": "Resolved", "reason": "Verified the reviewer signature."})
    assert review["due_date"] == "2027-01-01"
    assert [entry["from"] for entry in review["history"]] == ["Open", "In Review", "Remediation Required"]
    with pytest.raises(ValueError, match="cannot move"):
        transition(review, {"status": "Rejected", "reason": "Invalid transition."})


def test_report_filters_domains_and_preserves_review_history_status(documents):
    result = assess(documents, ASSESSMENT_DATE)
    finding = next(item for item in result["findings"] if item["control_id"] == "CTL-BKP-01")
    audit_report = report(result, [{"finding_id": finding["id"], "status": "Resolved"}], ["Backup and recovery"])
    assert [control["id"] for control in audit_report["controls"]] == ["CTL-BKP-01"]
    assert {item["evidence_type"] for item in audit_report["checklist"]} == {
        "backup-policy", "backup-job-log", "backup-restoration-test",
    }
    assert audit_report["findings"][0]["review_status"] == "Resolved"
    assert not audit_report["open_findings"]
    assert audit_report["coverage"]["coverage_percent"] == 0
