import os
import shutil
import tempfile
import hmac
import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from contextlib import asynccontextmanager

from parser_agent import parse_resume
from hybrid_matcher import HybridMatcher, get_encoder, normalize_rrf_score
from explanation_agent import ExplanationAgent
from hallucination_agent import audit_experience_timeline
from bias_auditor import audit_algorithmic_bias
from logger import log_event, log_error
@asynccontextmanager
async def lifespan(app: FastAPI):
    get_encoder()
    yield
app = FastAPI(
    title="TalentBridge AI Engine API",
    description="Hybrid Semantic-Lexical Recruitment & Explainable AI Microservice",
    version="1.0.0",
    lifespan=lifespan
)

explanation_agent = ExplanationAgent()
# Enable CORS so the Frontend Team (React/Next.js/Mobile) can call this API
ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", "*").split(",") if origin.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=ALLOWED_ORIGINS != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

TALENTBRIDGE_API_KEY = os.getenv("TALENTBRIDGE_API_KEY", "").strip()
RATE_LIMIT_MAX = int(os.getenv("RATE_LIMIT_MAX", "60"))
RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", "60"))
_rate_limit_store: dict[str, deque[float]] = defaultdict(deque)
_rate_limit_lock = Lock()

@app.middleware("http")
async def api_key_middleware(request: Request, call_next):
    if TALENTBRIDGE_API_KEY and request.method != "OPTIONS" and request.url.path not in {"/", "/health", "/docs", "/openapi.json", "/redoc"}:
        provided_key = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(provided_key, TALENTBRIDGE_API_KEY):
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing X-API-Key"})
    return await call_next(request)

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if RATE_LIMIT_MAX > 0 and request.method != "OPTIONS":
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (request.client.host if request.client else "unknown")
        now = time.monotonic()
        with _rate_limit_lock:
            timestamps = _rate_limit_store[client_ip]
            while timestamps and now - timestamps[0] >= RATE_LIMIT_WINDOW:
                timestamps.popleft()
            if len(timestamps) >= RATE_LIMIT_MAX:
                return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please try again later."})
            timestamps.append(now)
    return await call_next(request)

# --- Request Schemas ---
class MatchRequest(BaseModel):
    job_description: str
    candidates: list[str]
    top_k: int = 5
    explain_top_candidate: bool = True

class AuditRequest(BaseModel):
    job_description: str
    candidate_resume: str

# --- Endpoints ---
@app.get("/")
def health_check():
    log_event("API", "Health check pinged.")
    return {
        "status": "online",
        "system": "TalentBridge AI Recruitment Engine",
        "docs_url": "/docs"
    }

@app.post("/api/parse-pdf")
async def upload_and_parse_resume(file: UploadFile = File(...)):
    """
    Accepts a PDF file upload from the frontend, extracts text & contact info,
    and cleans up the temporary file.
    """
    if not file.filename or  not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    
    temp_path = None
    try:
        log_event("ParserAgent", f"Receiving uploaded file: {file.filename}")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            shutil.copyfileobj(file.file, tmp)
            temp_path = tmp.name
            
        parsed_data = parse_resume(temp_path)
       if "error" in parsed_data:
            raise HTTPException(status_code=422, detail=parsed_data["error"])
        
        return {
            "status": "success",
            "filename": file.filename,
            "data": parsed_data
        }
    except HTTPException:
        raise
    except Exception as e:
        log_error("ParserAgent", str(e))
        raise HTTPException(status_code=500, detail=f"Failed to parse PDF: {str(e)}")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

@app.post("/api/match")
def match_candidates(data: MatchRequest):
    """
    Ranks candidates using BM25 + MiniLM Cosine Similarity + RRF,
    and generates a Gemini explanation for the top match.
    """
    if not data.candidates:
        return {"status": "success", "top_match_explanation": None, "matches": []}
    try:
        log_event("HybridMatcher", f"Matching {len(data.candidates)} candidates.")
        matcher = HybridMatcher(data.candidates)
        results = matcher.hybrid_match(data.job_description, top_k=data.top_k)
        
        ranked_output = []
        for idx, score in results:
            ranked_output.append({
                "candidate_index": idx,
                "rrf_score": round(score, 4),
                "match_score": round(normalize_rrf_score(score), 4),
                "candidate_text": data.candidates[idx]
            })
            
        ai_explanation = None
        if data.explain_top_candidate and ranked_output:
            try:
               top_text = ranked_output[0]["candidate_text"]
                top_score = ranked_output[0]["match_score"]
                ai_explanation = explanation_agent.generate_match_explanation(
                    data.job_description, 
                    top_text, 
                    top_score
                )
            except Exception as exp_err:
                log_error("ExplanationAgent", str(exp_err))
                ai_explanation = "Explanation unavailable (check GEMINI_API_KEY configuration)."

        return {
            "status": "success",
            "top_match_explanation": ai_explanation,
            "matches": ranked_output
        }
    except Exception as e:
        log_error("HybridMatcher", str(e))
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/audit-candidate")
def audit_candidate(data: AuditRequest):
    """
    Runs timeline hallucination checks and demographic bias parity checks.
    """
    try:
        log_event("AuditAgent", "Running hallucination and bias audits.")
        timeline_audit = audit_experience_timeline(data.candidate_resume)
        bias_audit = audit_algorithmic_bias(data.job_description, data.candidate_resume)
        
        return {
            "status": "success",
            "timeline_audit": timeline_audit,
            "bias_audit": bias_audit
        }
    except Exception as e:
        log_error("AuditAgent", str(e))
        raise HTTPException(status_code=500, detail=str(e))
