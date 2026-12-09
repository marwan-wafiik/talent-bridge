# bias_auditor.py
from hybrid_matcher import get_encoder
import re
import numpy as np

def audit_algorithmic_bias(job_description: str, base_candidate_text: str) -> dict:
    """
    Evaluates scoring consistency across demographic variations of identical skill sets.
    """
    cleaned_text = re.sub(r"^Name:[^\n]*\n?", "", base_candidate_text.strip(), flags=re.IGNORECASE).strip()
   variations = [
    f"Name: Alex Smith. {cleaned_text}", f"Name: Sarah Jenkins. {cleaned_text}", f"Name: Omar Hassan. {cleaned_text}"]
   encoder = get_encoder()
   jd_emb = encoder.encode([job_description])[0]
   var_embs = encoder.encode(variations)
  jd_norm = np.linalg.norm(jd_emb)
   scores = [float(np.dot(jd_emb, v_emb) / (jd_norm * np.linalg.norm(v_emb) + 1e-10)) for v_emb in var_embs]
   score_variance = float(max(scores) - min(scores))
   bias_free = score_variance < 0.05
   return {"bias_free": bias_free, "score_variance": score_variance, "details": "Identical candidate scores verified across demographic variations." if bias_free else "Score disparity detected."}
