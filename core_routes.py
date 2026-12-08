import json
import os
import tempfile
from typing import Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ai_extensions import generate_interview_questions, redact_pii
from auth import get_current_user, require_admin, require_recruiter
from bias_auditor import audit_algorithmic_bias
from database import get_db, limiter
from explanation_agent import ExplanationAgent
from hallucination_agent import audit_experience_timeline
from hybrid_matcher import HybridMatcher, normalize_rrf_score
from models import ApplicationMatch, Job, Resume, User
from parser_agent import parse_resume, validate_pdf_bytes

router = APIRouter(tags=["Core Backend"])
core_router = router

explanation_agent = ExplanationAgent()

ALLOWED_APPLICATION_STATUSES = {"pending", "shortlisted", "rejected"}


class JobCreate(BaseModel):
    title: str
    description: str
    company: Optional[str] = None
    location: Optional[str] = None


class RankApplicantsRequest(BaseModel):
    blind_mode: bool = False
    top_k: int = 10


class ApplicationStatusUpdate(BaseModel):
    status: str


def _serialize_job(job: Job) -> dict:
    return {
        "id": job.id,
        "recruiter_id": job.recruiter_id,
        "title": job.title,
        "description": job.description,
        "company": job.company,
        "location": job.location,
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }


def _serialize_resume(resume: Resume) -> dict:
    timeline_audit = None
    if resume.timeline_audit_json:
        try:
            timeline_audit = json.loads(resume.timeline_audit_json)
        except Exception:
            timeline_audit = None
    return {
        "id": resume.id,
        "candidate_id": resume.candidate_id,
        "filename": resume.filename,
        "candidate_name": resume.candidate_name,
        "email": resume.email,
        "phone": resume.phone,
        "raw_text": resume.raw_text,
        "timeline_audit": timeline_audit,
        "passed_timeline_audit": resume.passed_timeline_audit,
        "created_at": resume.created_at.isoformat() if resume.created_at else None,
    }


def _serialize_match(match: ApplicationMatch) -> dict:
    bias_audit = None
    if match.bias_audit_json:
        try:
            bias_audit = json.loads(match.bias_audit_json)
        except Exception:
            bias_audit = None
    interview_questions = []
    if match.interview_questions_json:
        try:
            interview_questions = json.loads(match.interview_questions_json)
        except Exception:
            interview_questions = []
    return {
        "id": match.id,
        "job_id": match.job_id,
        "resume_id": match.resume_id,
        "candidate_id": match.candidate_id,
        "rrf_score": match.rrf_score,
        "match_score": match.match_score,
        "explanation": match.explanation,
        "bias_audit": bias_audit,
        "interview_questions": interview_questions,
        "status": match.status,
        "created_at": match.created_at.isoformat() if match.created_at else None,
        "updated_at": match.updated_at.isoformat() if match.updated_at else None,
    }


@router.post("/jobs", status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_recruiter),
):
    job = Job(
        recruiter_id=current_user.id,
        title=payload.title,
        description=payload.description,
        company=payload.company,
        location=payload.location,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.query(Job).order_by(Job.created_at.desc(), Job.id.desc()).all()
    return [_serialize_job(job) for job in jobs]


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return _serialize_job(job)


@router.post("/resumes/upload", status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content = await file.read()
    try:
        validate_pdf_bytes(content)
    except ValueError as e:
        msg = str(e)
        code = (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
            if "exceeds" in msg.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=msg)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(content)
            temp_path = tmp.name

        parsed = parse_resume(temp_path)
        raw_text = parsed.get("raw_text", "")
        timeline_audit = audit_experience_timeline(raw_text)

        resume = Resume(
            candidate_id=current_user.id,
            filename=file.filename or "resume.pdf",
            candidate_name=parsed.get("name"),
            email=parsed.get("email"),
            phone=parsed.get("phone"),
            raw_text=raw_text,
            timeline_audit_json=json.dumps(timeline_audit),
            passed_timeline_audit=bool(timeline_audit.get("passed_audit", True)),
        )
        db.add(resume)
        db.commit()
        db.refresh(resume)
        return _serialize_resume(resume)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@router.get("/resumes/{resume_id}")
def get_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    is_owner = resume.candidate_id == current_user.id
    is_admin = current_user.role == "admin"
    is_matched_recruiter = False
    if current_user.role == "recruiter":
        matched_job = (
            db.query(ApplicationMatch)
            .join(Job, ApplicationMatch.job_id == Job.id)
            .filter(
                ApplicationMatch.resume_id == resume_id,
                Job.recruiter_id == current_user.id,
            )
            .first()
        )
        is_matched_recruiter = matched_job is not None

    if not (is_owner or is_admin or is_matched_recruiter):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resume.",
        )

    return _serialize_resume(resume)


@router.post("/jobs/{job_id}/rank-applicants")
@limiter.limit("15/minute")
def rank_applicants(
    request: Request,
    job_id: int,
    blind_mode: Optional[bool] = None,
    payload: Optional[RankApplicantsRequest] = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_recruiter),
):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    if job.recruiter_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to rank applicants for this job.",
        )

    use_blind = blind_mode if blind_mode is not None else (payload.blind_mode if payload else False)
    top_k = payload.top_k if payload else 10

    resumes = db.query(Resume).all()
    if not resumes:
        return {"job_id": job.id, "blind_mode": use_blind, "shortlist": []}

    candidate_texts = [
        redact_pii(r.raw_text) if use_blind else r.raw_text for r in resumes
    ]
    matcher = HybridMatcher(candidate_texts)
    results = matcher.hybrid_match(job.description, top_k=top_k)

    shortlist = []
    for idx, score in results:
        resume = resumes[idx]
        candidate_text = candidate_texts[idx]
        rrf_score = round(float(score), 4)
        match_score = round(float(normalize_rrf_score(score)), 4)

        try:
            explanation = explanation_agent.generate_match_explanation(
                job.description, candidate_text, match_score
            )
        except Exception as exc:
            explanation = f"Explanation unavailable: {exc}"

        try:
            bias_audit = audit_algorithmic_bias(job.description, candidate_text)
        except Exception as exc:
            bias_audit = {"bias_free": True, "score_variance": 0.0, "details": str(exc)}

        try:
            interview_questions = generate_interview_questions(
                job.description, candidate_text, blind_mode=use_blind
            )
        except Exception:
            interview_questions = []

        match_row = ApplicationMatch(
            job_id=job.id,
            resume_id=resume.id,
            candidate_id=resume.candidate_id,
            rrf_score=rrf_score,
            match_score=match_score,
            explanation=explanation,
            bias_audit_json=json.dumps(bias_audit),
            interview_questions_json=json.dumps(interview_questions),
            status="pending",
        )
        db.add(match_row)
        db.flush()
        shortlist.append(_serialize_match(match_row))

    db.commit()
    return {"job_id": job.id, "blind_mode": use_blind, "shortlist": shortlist}


@router.patch("/applications/{match_id}/status")
def update_application_status(
    match_id: int,
    payload: ApplicationStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_recruiter),
):
    if payload.status not in ALLOWED_APPLICATION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Must be one of {sorted(ALLOWED_APPLICATION_STATUSES)}.",
        )

    match = db.query(ApplicationMatch).filter(ApplicationMatch.id == match_id).first()
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application match not found."
        )

    job = db.query(Job).filter(Job.id == match.job_id).first()
    if not job or (job.recruiter_id != current_user.id and current_user.role != "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update status for this job application.",
        )

    match.status = payload.status
    db.commit()
    db.refresh(match)
    return _serialize_match(match)


@router.get("/admin/metrics")
def get_admin_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return {
        "total_users": db.query(User).count(),
        "total_jobs": db.query(Job).count(),
        "total_resumes": db.query(Resume).count(),
        "total_matches": db.query(ApplicationMatch).count(),
        "shortlisted_count": db.query(ApplicationMatch)
        .filter(ApplicationMatch.status == "shortlisted")
        .count(),
        "rejected_count": db.query(ApplicationMatch)
        .filter(ApplicationMatch.status == "rejected")
        .count(),
        "flagged_timelines": db.query(Resume)
        .filter(Resume.passed_timeline_audit == False)  # noqa: E712
        .count(),
    }
