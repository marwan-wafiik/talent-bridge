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

def _register_and_login(role: str) -> tuple[str, dict[str, str]]:
    import uuid

    suffix = uuid.uuid4().hex[:8]
    email = f"{role}_{suffix}@example.com"
    password = "StrongPassword123!"

    reg_resp = client.post(
        "/auth/register",
        json={
            "email": email,
            "full_name": f"Test {role} {suffix}",
            "password": password,
            "role": role,
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text

    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200, login_resp.text
    token = login_resp.json()["access_token"]
    return token, {"Authorization": f"Bearer {token}"}


def test_security_response_headers():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"


def test_auth_rbac_idor_and_magic_bytes():
    _, recruiter_headers = _register_and_login("recruiter")
    _, seeker_headers = _register_and_login("job_seeker")

    # RBAC: job_seeker cannot create a job (403)
    forbidden_job = client.post(
        "/jobs",
        json={
            "title": "Unauthorized Job",
            "description": "Should be blocked by RBAC.",
            "requirements": "Python",
            "location": "Remote",
        },
        headers=seeker_headers,
    )
    assert forbidden_job.status_code == 403

    # Recruiter can create a job (201)
    job_resp = client.post(
        "/jobs",
        json={
            "title": "Backend Engineer",
            "description": "FastAPI, Python, PostgreSQL, Docker.",
            "requirements": "Python, FastAPI",
            "location": "Remote",
        },
        headers=recruiter_headers,
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    # Fake-PDF magic-bytes rejection (400)
    fake_pdf_resp = client.post(
        "/resumes/upload",
        files={"file": ("fake.pdf", b"NOT_A_PDF_MAGIC_BYTES", "application/pdf")},
        headers=seeker_headers,
    )
    assert fake_pdf_resp.status_code == 400

    # Valid minimal %PDF-1.4 upload (201)
    minimal_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    )
    valid_pdf_resp = client.post(
        "/resumes/upload",
        files={"file": ("resume.pdf", minimal_pdf, "application/pdf")},
        headers=seeker_headers,
    )
    assert valid_pdf_resp.status_code == 201
    resume_id = valid_pdf_resp.json()["id"]

    # IDOR: unauthorized recruiter cannot access unmatched resume (403)
    idor_resume = client.get(f"/resumes/{resume_id}", headers=recruiter_headers)
    assert idor_resume.status_code == 403

    # IDOR / RBAC: job_seeker cannot rank applicants on recruiter's job (403)
    idor_rank = client.post(
        f"/jobs/{job_id}/rank-applicants",
        json={"blind_mode": True, "top_k": 5},
        headers=seeker_headers,
    )
    assert idor_rank.status_code == 403
