import os
import tempfile
import hmac
import time
from collections import defaultdict, deque
from threading import Lock
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from database import Base, engine, limiter
from auth import router as auth_router
from core_routes import core_router
from parser_agent import parse_resume, validate_pdf_bytes
from hybrid_matcher import HybridMatcher, get_shared_embedder, normalize_rrf_score
from explanation_agent import ExplanationAgent
from hallucination_agent import audit_experience_timeline
from bias_auditor import audit_algorithmic_bias
from logger import log_event, log_error


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    get_shared_embedder()
    yield


app = FastAPI(
    title="TalentBridge AI Engine API",
    description="Hybrid Semantic-Lexical Recruitment & Explainable AI Microservice",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(auth_router)
app.include_router(core_router)

explanation_agent = ExplanationAgent()

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
] or ["http://localhost:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


API_KEY = os.getenv("API_KEY")
RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "60"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
_rate_limit_buckets: dict[str, deque[float]] = defaultdict(deque)
_rate_limit_lock = Lock()


@app.middleware("http")
async def api_key_and_rate_limit_middleware(request: Request, call_next):
    if request.method == "OPTIONS" or request.url.path == "/health":
        return await call_next(request)

    if API_KEY and request.url.path.startswith("/api/"):
        provided_key = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(provided_key, API_KEY):
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing API key."},
            )

    client_host = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _rate_limit_lock:
        bucket = _rate_limit_buckets[client_host]
        cutoff = now - RATE_LIMIT_WINDOW_SECONDS
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again shortly."},
            )
        bucket.append(now)

    return await call_next(request)


class MatchRequest(BaseModel):
    job_description: str
    candidate_resumes: list[str]
    top_k: int = 3


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "TalentBridge AI Engine",
        "version": "1.0.0",
    }


@app.post("/api/parse-pdf")
async def parse_pdf_endpoint(file: UploadFile = File(...)):
    log_event(f"API Request: Parse PDF {file.filename}")
    content = await file.read()
    try:
        validate_pdf_bytes(content)
    except ValueError as e:
        msg = str(e)
        status_code = 413 if "exceeds" in msg.lower() else 400
        raise HTTPException(status_code=status_code, detail=msg)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(content)
            temp_path = tmp.name

        parsed_data = parse_resume(temp_path)
        timeline_audit = audit_experience_timeline(parsed_data.get("raw_text", ""))

        return {
            "status": "success",
            "parsed_data": parsed_data,
            "timeline_audit": timeline_audit,
        }
    except Exception as e:
        log_error(f"PDF Parsing API Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/match")
@limiter.limit("15/minute")
def match_candidates(request: Request, req: MatchRequest):
    log_event(
        f"API Request: Match {len(req.candidate_resumes)} candidates against job."
    )
    try:
        matcher = HybridMatcher(req.candidate_resumes)
        results = matcher.hybrid_match(req.job_description, top_k=req.top_k)

        shortlist = []
        for idx, score in results:
            cand_text = req.candidate_resumes[idx]
            norm_score = normalize_rrf_score(score)

            explanation = explanation_agent.generate_match_explanation(
                req.job_description, cand_text, norm_score
            )
            bias_audit = audit_algorithmic_bias(req.job_description, cand_text)

            shortlist.append({
                "candidate_index": idx,
                "rrf_score": round(score, 4),
                "match_score": round(norm_score, 4),
                "explanation": explanation,
                "bias_audit": bias_audit,
            })

        return {"status": "success", "shortlist": shortlist}
    except Exception as e:
        log_error(f"Match API Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
