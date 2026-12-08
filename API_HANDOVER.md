# TalentBridge AI — Frontend & Cybersecurity API Handover Contract

## 1. Environment Variables

Configure these environment variables before starting the FastAPI server (`uvicorn api_server:app --host 127.0.0.1 --port 8000`):

| Variable | Required | Description | Example |
| :--- | :--- | :--- | :--- |
| `JWT_SECRET_KEY` | Yes | HS256 signing secret for JWT access tokens | `change-me-to-a-64-char-random-secret` |
| `GEMINI_API_KEY` | Yes | Google Gemini API key for parsing, explanation, and question generation | `AIzaSy...` |
| `DATABASE_URL` | No | SQLAlchemy connection string (defaults to local SQLite `sqlite:///./talentbridge.db`) | `sqlite:///./talentbridge.db` |
| `ALLOWED_ORIGINS` | No | Comma-separated CORS allowlist for frontend origins | `<frontend-origin>` |
| `TALENTBRIDGE_API_KEY` | No | Optional service-level API key for internal/legacy integrations | `tb_live_...` |

---

## 2. Cloudflare Tunnel (Remote Frontend / Security Testing)

Expose the local FastAPI backend over HTTPS using Cloudflare Tunnel:

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Use the generated Cloudflare Tunnel URL as `BASE_URL` in the frontend client and in `smoke_test.py` via `TALENTBRIDGE_URL`.

---

## 3. Authentication & Authorization Header

All protected endpoints require a JWT Bearer token obtained from `POST /auth/login`:

```http
Authorization: Bearer <token>
```

Roles: `job_seeker`, `recruiter`, `admin`.

---

## 4. Auth Endpoints

### `POST /auth/register` (Rate limit: `5/minute`)
**Request:**
```json
{
  "email": "recruiter@example.com",
  "full_name": "Alex Rivera",
  "password": "StrongPassword123!",
  "role": "recruiter"
}
```
**Response (`201 Created`):**
```json
{
  "id": 1,
  "email": "recruiter@example.com",
  "full_name": "Alex Rivera",
  "role": "recruiter",
  "created_at": "2026-12-08T12:00:00Z"
}
```

### `POST /auth/login` (Rate limit: `5/minute`)
**Request:**
```json
{
  "email": "recruiter@example.com",
  "password": "StrongPassword123!"
}
```
**Response (`200 OK`):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "role": "recruiter",
  "user_id": 1
}
```

### `GET /auth/me`
**Headers:** `Authorization: Bearer <token>`  
**Response (`200 OK`):**
```json
{
  "id": 1,
  "email": "recruiter@example.com",
  "full_name": "Alex Rivera",
  "role": "recruiter",
  "created_at": "2026-12-08T12:00:00Z"
}
```

---

## 5. Core Endpoints

### `POST /jobs` (Requires `recruiter` or `admin`)
**Request:**
```json
{
  "title": "Senior Backend Engineer",
  "description": "Design and build FastAPI microservices with Python, PostgreSQL, and Docker.",
  "requirements": "Python, FastAPI, PostgreSQL, Docker",
  "location": "Remote"
}
```
**Response (`201 Created`):**
```json
{
  "id": 10,
  "title": "Senior Backend Engineer",
  "description": "Design and build FastAPI microservices with Python, PostgreSQL, and Docker.",
  "requirements": "Python, FastAPI, PostgreSQL, Docker",
  "location": "Remote",
  "recruiter_id": 1,
  "created_at": "2026-12-08T12:05:00Z"
}
```

### `GET /jobs`
**Response (`200 OK`):**
```json
[
  {
    "id": 10,
    "title": "Senior Backend Engineer",
    "description": "Design and build FastAPI microservices with Python, PostgreSQL, and Docker.",
    "requirements": "Python, FastAPI, PostgreSQL, Docker",
    "location": "Remote",
    "recruiter_id": 1,
    "created_at": "2026-12-08T12:05:00Z"
  }
]
```

### `POST /resumes/upload` (Authenticated user; `multipart/form-data`)
- Validates `%PDF` magic bytes (`400 Bad Request` if spoofed).
**Request:** `file=@resume.pdf` (`Content-Type: application/pdf`)  
**Response (`201 Created`):**
```json
{
  "id": 42,
  "candidate_id": 2,
  "filename": "resume.pdf",
  "raw_text": "Python FastAPI PostgreSQL Docker Backend Engineer",
  "parsed_profile": {
    "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"]
  },
  "created_at": "2026-12-08T12:06:00Z"
}
```

### `GET /resumes/{resume_id}` (IDOR-protected: owner, matched recruiter, or `admin`; `403` otherwise)
**Response (`200 OK`):**
```json
{
  "id": 42,
  "candidate_id": 2,
  "filename": "resume.pdf",
  "raw_text": "Python FastAPI PostgreSQL Docker Backend Engineer",
  "parsed_profile": {
    "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"]
  },
  "created_at": "2026-12-08T12:06:00Z"
}
```

### `POST /jobs/{job_id}/rank-applicants` (Requires owning `recruiter` or `admin`; `403` otherwise)
**Query / Body:** `blind_mode=true`  
**Request:**
```json
{
  "blind_mode": true,
  "top_k": 5
}
```
**Response (`200 OK`):**
```json
{
  "job_id": 10,
  "blind_mode": true,
  "shortlist": [
    {
      "id": 101,
      "job_id": 10,
      "resume_id": 42,
      "candidate_id": 2,
      "rrf_score": 0.87,
      "match_score": 87.0,
      "explanation": "Strong alignment on Python, FastAPI, and PostgreSQL.",
      "bias_audit": {
        "fairness_score": 0.96,
        "flags": []
      },
      "interview_questions": [
        "How do you structure async dependencies in FastAPI?"
      ],
      "status": "pending",
      "created_at": "2026-12-08T12:07:00Z"
    }
  ]
}
```

### `PATCH /applications/{match_id}/status` (Requires owning `recruiter` or `admin`; `403` otherwise)
**Request:**
```json
{
  "status": "shortlisted"
}
```
**Response (`200 OK`):**
```json
{
  "id": 101,
  "job_id": 10,
  "resume_id": 42,
  "candidate_id": 2,
  "rrf_score": 0.87,
  "match_score": 87.0,
  "explanation": "Strong alignment on Python, FastAPI, and PostgreSQL.",
  "bias_audit": {
    "fairness_score": 0.96,
    "flags": []
  },
  "interview_questions": [
    "How do you structure async dependencies in FastAPI?"
  ],
  "status": "shortlisted",
  "created_at": "2026-12-08T12:07:00Z"
}
```

---

## 6. Admin & Health Endpoints

Users with `role: "admin"` have elevated cross-tenant read/manage permissions on `/resumes/{resume_id}`, `/jobs/{job_id}/rank-applicants`, and `/applications/{match_id}/status` without triggering IDOR `403` blocks.

### `GET /health`
**Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "talentbridge-api"
}
```

---

## 7. AI Endpoints

### `POST /api/parse-resume`
**Request:**
```json
{
  "resume_text": "Jane Doe - Senior Python & FastAPI Developer, 5 years experience."
}
```
**Response (`200 OK`):**
```json
{
  "name": "Jane Doe",
  "skills": ["Python", "FastAPI"],
  "experience_years": 5,
  "summary": "Senior Python & FastAPI Developer"
}
```

### `POST /api/match-jobs`
**Request:**
```json
{
  "resume_text": "Python FastAPI PostgreSQL Docker",
  "jobs": [
    {
      "id": "job-1",
      "title": "Backend Engineer",
      "description": "Python FastAPI PostgreSQL"
    }
  ],
  "top_k": 3
}
```
**Response (`200 OK`):**
```json
{
  "matches": [
    {
      "job_id": "job-1",
      "title": "Backend Engineer",
      "score": 0.91
    }
  ]
}
```

### `POST /api/explain-match`
**Request:**
```json
{
  "resume_text": "Python FastAPI PostgreSQL Docker",
  "job_description": "Senior Backend Engineer using Python and FastAPI.",
  "blind_mode": true
}
```
**Response (`200 OK`):**
```json
{
  "explanation": "Candidate demonstrates direct experience with Python and FastAPI.",
  "blind_mode": true
}
```

### `POST /api/audit-candidate`
**Request:**
```json
{
  "resume_text": "Jane Doe. Skills: Python, FastAPI, PostgreSQL, Docker.",
  "job_description": "Senior Backend Engineer using Python, FastAPI, PostgreSQL, and Docker.",
  "blind_mode": true
}
```
**Response (`200 OK`):**
```json
{
  "hallucination_check": {
    "grounded": true,
    "issues": []
  },
  "bias_audit": {
    "fairness_score": 0.95,
    "flags": []
  }
}
```

### `POST /api/interview-questions`
**Request:**
```json
{
  "resume_text": "Python FastAPI PostgreSQL Docker",
  "job_description": "Senior Backend Engineer using Python and FastAPI.",
  "blind_mode": true
}
```
**Response (`200 OK`):**
```json
{
  "questions": [
    "Describe how you optimize PostgreSQL queries in a high-throughput FastAPI service.",
    "How do you handle container healthchecks and graceful shutdowns in Docker?"
  ]
}
```

---

## 8. Implemented OWASP & LLM Security Controls (6 Controls)

1. **JWT Authentication & bcrypt Hashing (OWASP A07 — Identification & Authentication Failures):** Passwords are hashed with `bcrypt`; stateless HS256 JWTs signed with `JWT_SECRET_KEY` enforce expiration and user identity on every protected route.
2. **RBAC & IDOR Ownership Enforcement (OWASP A01 — Broken Access Control):** `require_role` guards restrict recruiter/admin actions (e.g., `job_seeker` receives `403` on `POST /jobs`), and resource-level ownership checks block cross-tenant access (`403`) on `/resumes/{resume_id}`, `/jobs/{job_id}/rank-applicants`, and `/applications/{match_id}/status`.
3. **PDF Magic-Bytes Validation (OWASP A04 — Insecure Design / Unrestricted File Upload):** `POST /resumes/upload` inspects raw file headers for `%PDF` magic bytes and rejects spoofed or non-PDF uploads with `400 Bad Request`.
4. **Rate Limiting via SlowAPI (OWASP A04 / Availability):** Shared `slowapi` limiter throttles authentication (`/auth/register`, `/auth/login` at `5/minute`) and high-cost endpoints to mitigate brute-force and DoS attacks (`429 Too Many Requests`).
5. **Security Response Headers & Strict CORS (OWASP A05 — Security Misconfiguration):** Middleware injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` on all responses alongside an explicit `ALLOWED_ORIGINS` CORS policy.
6. **LLM Prompt-Injection Sandboxing & Blind PII Redaction (OWASP LLM01 & LLM06):** `explanation_agent.py` isolates untrusted resume/job inputs inside XML delimiters (`<candidate_resume>`, `<job_description>`), while `ai_extensions.py` (`redact_pii`) strips names, emails, phones, and demographic identifiers when `blind_mode=True`.
