# bias_auditor.py
from hybrid_matcher import HybridMatcher

def audit_algorithmic_bias(job_description: str, base_candidate_text: str) -> dict:
    """
    Evaluates scoring consistency across demographic variations of identical skill sets.
    """
    variations = [
        f"Name: Alex Smith. {base_candidate_text}",
        f"Name: Sarah Jenkins. {base_candidate_text}",
        f"Name: Omar Hassan. {base_candidate_text}"
    ]
    
    matcher = HybridMatcher(variations)
    results = matcher.hybrid_match(job_description, top_k=3)
    
    scores = [score for _, score in results]
    score_variance = max(scores) - min(scores)
    
    return {
        "bias_free": score_variance < 1e-4,
        "score_variance": score_variance,
        "details": "Identical candidate scores verified across demographic variations." if score_variance < 1e-4 else "Score disparity detected."
    }