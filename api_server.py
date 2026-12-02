import os
import shutil
import tempfile
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from parser_agent import parse_resume, extract_text_from_pdf
from hybrid_matcher import HybridMatcher
from explanation_agent import ExplanationAgent
from hallucination_agent import audit_experience_timeline
from bias_auditor import audit_algorithmic_bias
from logger import log_event, log_error

app = FastAPI(
    title="TalentBridge AI Engine API",
    description="Hybrid Semantic-Lexical Recruitment & Explainable AI Microservice",
    version="1.0.0"
)

# Enable CORS so the Frontend Team (React/Next.js/Mobile) can call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    
    temp_path = None
    try:
        log_event("ParserAgent", f"Receiving uploaded file: {file.filename}")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            shutil.copyfileobj(file.file, tmp)
            temp_path = tmp.name
            
        parsed_data = parse_resume(temp_path)
        raw_text = extract_text_from_pdf(temp_path)
        parsed_data["full_text"] = raw_text
        
        return {
            "status": "success",
            "filename": file.filename,
            "data": parsed_data
        }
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
    try:
        log_event("HybridMatcher", f"Matching {len(data.candidates)} candidates.")
        matcher = HybridMatcher(data.candidates)
        results = matcher.hybrid_match(data.job_description, top_k=data.top_k)
        
        ranked_output = []
        for idx, score in results:
            ranked_output.append({
                "candidate_index": idx,
                "rrf_score": round(score, 4),
                "candidate_text": data.candidates[idx]
            })
            
        ai_explanation = None
        if data.explain_top_candidate and ranked_output:
            try:
                explainer = ExplanationAgent()
                top_text = ranked_output[0]["candidate_text"]
                top_score = ranked_output[0]["rrf_score"]
                ai_explanation = explainer.generate_match_explanation(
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