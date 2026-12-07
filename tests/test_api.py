import pytest
from fastapi.testclient import TestClient

from api_server import app
from hallucination_agent import audit_experience_timeline
from parser_agent import extract_contact_info

client = TestClient(app)


def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"


def test_parse_pdf_rejects_non_pdf():
    response = client.post(
        "/api/parse-pdf",
        files={"file": ("resume.txt", b"Plain text resume", "text/plain")},
    )
    assert response.status_code == 400


def test_match_empty_candidates():
    response = client.post(
        "/api/match",
        json={
            "job_description": "Python FastAPI backend engineer",
            "candidates": [],
            "top_k": 5,
            "explain_top_candidate": False,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["matches"] == []


def test_match_valid_candidates_enforces_top_k_and_scores():
    candidates = [
        "Senior Python developer with 5 years of FastAPI and PostgreSQL experience.",
        "Frontend React developer with TypeScript and CSS skills.",
        "Machine learning engineer experienced in PyTorch, NLP, and FastAPI APIs.",
    ]
    response = client.post(
        "/api/match",
        json={
            "job_description": "Looking for a Python backend developer with FastAPI experience.",
            "candidates": candidates,
            "top_k": 2,
            "explain_top_candidate": False,
        },
    )
    assert response.status_code == 200
    data = response.json()
    matches = data["matches"]
    assert len(matches) == 2
    for match in matches:
        assert 0.0 <= match["match_score"] <= 1.0
        assert "rrf_score" in match


def test_audit_candidate_detects_impossible_timeline_and_returns_bias_audit():
    response = client.post(
        "/api/audit-candidate",
        json={
            "job_description": "Backend engineer with Python and FastAPI experience.",
            "candidate_resume": "Software engineer with 15 years of experience in FastAPI.",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["timeline_audit"]["passed_audit"] is False
    assert len(data["timeline_audit"]["flagged_issues"]) > 0
    assert "bias_audit" in data
    assert "score_variance" in data["bias_audit"]


def test_extract_contact_info_valid_and_no_stray_matches():
    resume_text = "John Doe | R | Contact: john.doe@example.com | +1 (555) 234-5678 | R"
    contact = extract_contact_info(resume_text)
    assert contact["email"] == "john.doe@example.com"
    assert contact["phone"] == "+1 (555) 234-5678"

    no_contact_text = "Experienced engineer | R | Python | FastAPI"
    empty_contact = extract_contact_info(no_contact_text)
    assert empty_contact["email"] is None
    assert empty_contact["phone"] is None


def test_audit_experience_timeline_unit():
    anomalous = audit_experience_timeline("Built APIs with 15 years of experience in FastAPI.")
    assert anomalous["passed_audit"] is False
    assert len(anomalous["flagged_issues"]) == 1

    valid = audit_experience_timeline("Built APIs with 3 years of experience in FastAPI.")
    assert valid["passed_audit"] is True
    assert valid["flagged_issues"] == []
