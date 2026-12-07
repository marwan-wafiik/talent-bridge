# TalentBridge AI Engine API

Hybrid Semantic-Lexical Recruitment & Explainable AI Microservice built with FastAPI.

## Overview

TalentBridge AI Engine API provides automated resume parsing, hybrid candidate-to-job matching using Reciprocal Rank Fusion (RRF) with normalized scores, explainable AI match summaries, and bias/hallucination auditing:

- **Resume Parsing (`parser_agent.py`)**: Extracts structured data and full text from uploaded PDF resumes.
- **Hybrid Matching (`hybrid_matcher.py`)**: Combines semantic embeddings and lexical matching via RRF, returning both `rrf_score` and normalized `match_score`.
- **Explainable AI (`explanation_agent.py`)**: Generates natural-language explanations for top candidate matches.
- **Safety & Auditing (`bias_auditor.py`, `hallucination_agent.py`)**: Audits candidate evaluations for potential bias and hallucinated claims.

## Environment Variables

| Variable | Description | Required |
| --- | --- | --- |
| `GEMINI_API_KEY` | API key for Google Gemini used by AI explanation and auditing agents | Yes |

## Local Setup

```bash
pip install -r requirements.txt && uvicorn api_server:app --reload
```

The API will be available at `http://localhost:8000` (interactive docs at `http://localhost:8000/docs`).

## Docker

Build and run the containerized service on port `8000`:

```bash
docker build -t talentbridge-ai .
docker run -p 8000:8000 -e GEMINI_API_KEY=your_gemini_api_key talentbridge-ai
```

## API Endpoints

- `GET /` — Health check / service status endpoint.
- `POST /api/parse-pdf` — Upload a PDF resume (`multipart/form-data`) to extract structured candidate data and raw text.
- `POST /api/match` — Rank a list of candidate texts against a job description using hybrid matching (`rrf_score` and normalized `match_score`), with optional AI explanation for the top match.
- `POST /api/audit-candidate` — Audit a candidate evaluation for bias and hallucination risks.
