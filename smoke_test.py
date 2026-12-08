import os
import uuid
import httpx

BASE_URL = os.getenv("TALENTBRIDGE_URL", "http://127.0.0.1:8000").rstrip("/")

MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
    b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
    b"4 0 obj\n<< /Length 68 >>\nstream\n"
    b"BT /F1 12 Tf 72 720 Td (Python FastAPI PostgreSQL Docker Backend Engineer) Tj ET\n"
    b"endstream\nendobj\n"
    b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
)


def main() -> None:
    suffix = uuid.uuid4().hex[:8]
    recruiter_email = f"recruiter_{suffix}@example.com"
    seeker_email = f"seeker_{suffix}@example.com"
    password = "StrongPassword123!"

    with httpx.Client(base_url=BASE_URL, timeout=60.0) as client:
        # 1. Register unique recruiter and job_seeker
        r_reg = client.post(
            "/auth/register",
            json={
                "email": recruiter_email,
                "full_name": f"Recruiter {suffix}",
                "password": password,
                "role": "recruiter",
            },
        )
        assert r_reg.status_code == 201, f"Recruiter register failed: {r_reg.text}"

        s_reg = client.post(
            "/auth/register",
            json={
                "email": seeker_email,
                "full_name": f"Seeker {suffix}",
                "password": password,
                "role": "job_seeker",
            },
        )
        assert s_reg.status_code == 201, f"Seeker register failed: {s_reg.text}"

        # 2. Log both in
        r_login = client.post(
            "/auth/login",
            json={"email": recruiter_email, "password": password},
        )
        assert r_login.status_code == 200, f"Recruiter login failed: {r_login.text}"
        recruiter_token = r_login.json()["access_token"]
        recruiter_headers = {"Authorization": f"Bearer {recruiter_token}"}

        s_login = client.post(
            "/auth/login",
            json={"email": seeker_email, "password": password},
        )
        assert s_login.status_code == 200, f"Seeker login failed: {s_login.text}"
        seeker_token = s_login.json()["access_token"]
        seeker_headers = {"Authorization": f"Bearer {seeker_token}"}

        # 3. Create a job (recruiter)
        job_resp = client.post(
            "/jobs",
            json={
                "title": "Senior Backend Engineer",
                "description": "Design and build FastAPI microservices with Python, PostgreSQL, and Docker.",
                "requirements": "Python, FastAPI, PostgreSQL, Docker",
                "location": "Remote",
            },
            headers=recruiter_headers,
        )
        assert job_resp.status_code == 201, f"Create job failed: {job_resp.text}"
        job_id = job_resp.json()["id"]

        # 4. Upload a minimal valid %PDF-1.4 resume (job_seeker)
        upload_resp = client.post(
            "/resumes/upload",
            files={"file": ("resume.pdf", MINIMAL_PDF, "application/pdf")},
            headers=seeker_headers,
        )
        assert upload_resp.status_code == 201, f"Resume upload failed: {upload_resp.text}"
        resume_id = upload_resp.json()["id"]

        # 5. Verify fake-PDF magic-bytes rejection (400)
        fake_resp = client.post(
            "/resumes/upload",
            files={"file": ("fake.pdf", b"NOT_A_PDF_FILE", "application/pdf")},
            headers=seeker_headers,
        )
        assert fake_resp.status_code == 400, f"Expected 400 for fake PDF, got {fake_resp.status_code}: {fake_resp.text}"

        # 6. Verify IDOR / unauthorized access (403)
        idor_resume_resp = client.get(
            f"/resumes/{resume_id}",
            headers=recruiter_headers,
        )
        assert idor_resume_resp.status_code == 403, f"Expected 403 for IDOR resume access, got {idor_resume_resp.status_code}"

        idor_rank_resp = client.post(
            f"/jobs/{job_id}/rank-applicants",
            json={"blind_mode": True, "top_k": 5},
            headers=seeker_headers,
        )
        assert idor_rank_resp.status_code == 403, f"Expected 403 for seeker ranking job, got {idor_rank_resp.status_code}"

        # 7. Trigger POST /jobs/{job_id}/rank-applicants with blind_mode=True
        rank_resp = client.post(
            f"/jobs/{job_id}/rank-applicants",
            params={"blind_mode": True},
            json={"blind_mode": True, "top_k": 5},
            headers=recruiter_headers,
        )
        assert rank_resp.status_code == 200, f"Rank applicants failed: {rank_resp.text}"
        rank_data = rank_resp.json()
        assert rank_data.get("blind_mode") is True, f"Expected blind_mode=True, got {rank_data}"
        shortlist = rank_data.get("shortlist", [])
        assert len(shortlist) >= 1, f"Expected non-empty shortlist, got {rank_data}"
        match_id = shortlist[0]["id"]

        # 8. Update status via PATCH /applications/{match_id}/status
        status_resp = client.patch(
            f"/applications/{match_id}/status",
            json={"status": "shortlisted"},
            headers=recruiter_headers,
        )
        assert status_resp.status_code == 200, f"Status update failed: {status_resp.text}"
        assert status_resp.json().get("status") == "shortlisted", f"Unexpected status: {status_resp.json()}"

        # 9. Run POST /api/audit-candidate
        audit_resp = client.post(
            "/api/audit-candidate",
            json={
                "candidate_resume": "Jane Doe. Skills: Python, FastAPI, PostgreSQL, Docker. 5 years backend experience.",
                "job_description": "Senior Backend Engineer using Python, FastAPI, PostgreSQL, and Docker.",
                "blind_mode": True,
            },
            headers=recruiter_headers,
        )
        assert audit_resp.status_code == 200, f"Audit candidate failed: {audit_resp.text}"

    print("ALL SMOKE TEST CHECKS PASSED!")


if __name__ == "__main__":
    main()
