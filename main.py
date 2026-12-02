# main.py
from parser_agent import parse_resume
from hybrid_matcher import HybridMatcher
from explanation_agent import ExplanationAgent

def run_talent_bridge_pipeline():
    print("=== Starting TalentBridge AI Pipeline Simulation ===")
    
    # 1. Define a Target Job Description
    job_description = "Looking for a backend cloud developer with experience in Python 3.11 and AWS Lambda serverless deployments."
    print(f"\n[Target Job]: {job_description}")

    # 2. Simulate candidate corpus (In full production, these strings come from your parser_agent output)
    candidate_corpus = [
        "Experienced software engineer skilled in Python 3.11, Docker, and AWS Lambda serverless deployments.",
        "Frontend developer specialized in React, TypeScript, Tailwind CSS, and user experience design.",
        "Data scientist with expertise in machine learning, PyTorch, pandas, and semantic search architectures."
    ]

    # 3. Run the Hybrid Matcher (BM25 + FAISS + RRF)
    print("\n[*] Initializing Hybrid Matching Engine...")
    matcher = HybridMatcher(candidate_corpus)
    
    matches = matcher.hybrid_match(job_description, top_k=2)
    print("\n[+] Hybrid Match Results (Candidate Index, RRF Score):")
    for idx, score in matches:
        print(f"    -> Candidate [{idx}] Match Score: {score:.4f} | Text: {candidate_corpus[idx][:50]}...")

    # 4. Select top candidate and trigger the Explanation Agent (Gemini API)
    top_candidate_idx = matches[0][0]
    top_candidate_text = candidate_corpus[top_candidate_idx]
    top_score = matches[0][1]

    print(f"\n[*] Triggering Explanation Agent for Top Candidate [{top_candidate_idx}]...")
    explainer = ExplanationAgent()
    
    # Uncomment below once your GEMINI_API_KEY environment variable is configured:
    # explanation = explainer.generate_match_explanation(job_description, top_candidate_text, top_score)
    # print("\n--- AI Explanation Output ---\n", explanation)
    
    print("\n=== TalentBridge Pipeline Execution Complete ===")

if __name__ == "__main__":
    run_talent_bridge_pipeline()