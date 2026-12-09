import re
import numpy as np
from hybrid_matcher import get_encoder


def audit_algorithmic_bias(job_description: str, base_candidate_text: str) -> dict:
    """Evaluates scoring consistency across demographic variations of identical skill sets."""
    cleaned_text = re.sub(r"^Name:[^\n]*\n?", "", base_candidate_text.strip(), flags=re.IGNORECASE).strip()
    variations = [
        f"Name: Alex Smith. {cleaned_text}",
        f"Name: Sarah Jenkins. {cleaned_text}",
        f"Name: Omar Hassan. {cleaned_text}",
    ]
    encoder = get_encoder()
    jd_emb = encoder.encode([job_description], normalize_embeddings=True)[0]
    var_embs = encoder.encode(variations, normalize_embeddings=True)
    scores = [float(np.dot(jd_emb, v)) for v in var_embs]
    score_variance = float(max(scores) - min(scores))
    bias_free = score_variance < 0.05
    return {
        "bias_free": bias_free,
        "score_variance": round(score_variance, 6),
        "details": "Identical candidate scores verified across demographic variations." if bias_free else "Score disparity detected.",
    }
