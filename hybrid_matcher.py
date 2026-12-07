import threading
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

_encoder_lock = threading.Lock()
_encoder_instance = None


def get_encoder() -> SentenceTransformer:
    """Thread-safe module-level singleton for the SentenceTransformer encoder."""
    global _encoder_instance
    if _encoder_instance is None:
        with _encoder_lock:
            if _encoder_instance is None:
                print("[*] Loading embedding model (MiniLM)...")
                _encoder_instance = SentenceTransformer('all-MiniLM-L6-v2')
    return _encoder_instance


def normalize_rrf_score(rrf_score: float, k: int = 60, num_lists: int = 2) -> float:
    """Normalizes an RRF score to the [0.0, 1.0] range."""
    if num_lists <= 0 or k < 0:
        return 0.0
    max_score = num_lists / (k + 1)
    if max_score <= 0:
        return 0.0
    return float(max(0.0, min(1.0, rrf_score / max_score)))


class HybridMatcher:
    def __init__(self, corpus_documents: list[str]):
        """
        Initializes the hybrid matcher using BM25 and NumPy Cosine Similarity.
        """
        self.corpus = corpus_documents or []

        # Initialize Semantic Model (Sentence Transformers) via singleton
        self.encoder = get_encoder()

        if not self.corpus:
            self.bm25 = None
            self.corpus_embeddings = np.empty((0, 0))
            self.normalized_corpus_embeddings = np.empty((0, 0))
            return

        # 1. Initialize Lexical Model (BM25)
        tokenized_corpus = [doc.lower().split() for doc in self.corpus]
        self.bm25 = BM25Okapi(tokenized_corpus)

        # 3. Encode corpus for vector space matching
        print("[*] Encoding corpus embeddings...")
        self.corpus_embeddings = self.encoder.encode(self.corpus, show_progress_bar=False)

        # Normalize embeddings for fast cosine similarity via matrix multiplication
        norms = np.linalg.norm(self.corpus_embeddings, axis=1, keepdims=True)
        self.normalized_corpus_embeddings = self.corpus_embeddings / (norms + 1e-10)

    def keyword_search(self, query: str, top_k: int = 5) -> list[int]:
        """Returns top_k indices based on BM25 keyword matching."""
        if not self.corpus or self.bm25 is None or top_k <= 0:
            return []
        tokenized_query = query.lower().split()
        scores = self.bm25.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1][:top_k]
        return [int(idx) for idx in top_indices]

    def semantic_search(self, query: str, top_k: int = 5) -> list[int]:
        """Returns top_k indices based on cosine similarity of embeddings."""
        if not self.corpus or len(self.normalized_corpus_embeddings) == 0 or top_k <= 0:
            return []
        query_embedding = self.encoder.encode([query], show_progress_bar=False)[0]
        query_norm = np.linalg.norm(query_embedding)
        normalized_query = query_embedding / (query_norm + 1e-10)

        # Dot product of normalized vectors equals Cosine Similarity
        similarities = np.dot(self.normalized_corpus_embeddings, normalized_query)
        top_indices = np.argsort(similarities)[::-1][:top_k]
        return [int(idx) for idx in top_indices]

    def reciprocal_rank_fusion(self, bm25_results: list[int], semantic_results: list[int], k: int = 60) -> list[tuple[int, float]]:
        """
        Fuses BM25 and Semantic rank lists using Reciprocal Rank Fusion (RRF).
        """
        rrf_scores = {}

        for rank, idx in enumerate(bm25_results):
            if idx not in rrf_scores:
                rrf_scores[idx] = 0.0
            rrf_scores[idx] += 1.0 / (k + (rank + 1))

        for rank, idx in enumerate(semantic_results):
            if idx not in rrf_scores:
                rrf_scores[idx] = 0.0
            rrf_scores[idx] += 1.0 / (k + (rank + 1))

        sorted_candidates = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_candidates

    def hybrid_match(self, job_description: str, top_k: int = 5) -> list[tuple[int, float]]:
        """
        Executes the full hybrid pipeline: BM25 + NumPy Cosine Similarity + RRF Fusion.
        """
        if not self.corpus or top_k <= 0:
            return []
        bm25_res = self.keyword_search(job_description, top_k=top_k)
        semantic_res = self.semantic_search(job_description, top_k=top_k)

        final_ranked_list = self.reciprocal_rank_fusion(bm25_res, semantic_res)
        return final_ranked_list[:top_k]


# --- Example Testing Block ---
if __name__ == "__main__":
    sample_cvs = [
        "Experienced software engineer skilled in Python 3.11, Docker, and AWS Lambda serverless deployments.",
        "Frontend developer specialized in React, TypeScript, Tailwind CSS, and user experience design.",
        "Data scientist with expertise in machine learning, PyTorch, pandas, and semantic search architectures."
    ]
    matcher = HybridMatcher(sample_cvs)
    results = matcher.hybrid_match("Looking for a backend cloud developer with experience in Python and AWS Lambda", top_k=2)
    print("\n--- Results ---", results)
        """
        Initializes the hybrid matcher using BM25 and NumPy Cosine Similarity.
        """
        self.corpus = corpus_documents
        
        # 1. Initialize Lexical Model (BM25)
        tokenized_corpus = [doc.lower().split() for doc in self.corpus]
        self.bm25 = BM25Okapi(tokenized_corpus)
        
        # 2. Initialize Semantic Model (Sentence Transformers)
        print("[*] Loading embedding model (MiniLM)...")
        self.encoder = SentenceTransformer('all-MiniLM-L6-v2')
        
        # 3. Encode corpus for vector space matching
        print("[*] Encoding corpus embeddings...")
        self.corpus_embeddings = self.encoder.encode(self.corpus, show_progress_bar=False)
        
        # Normalize embeddings for fast cosine similarity via matrix multiplication
        norms = np.linalg.norm(self.corpus_embeddings, axis=1, keepdims=True)
        self.normalized_corpus_embeddings = self.corpus_embeddings / (norms + 1e-10)

    def keyword_search(self, query: str, top_k: int = 5) -> list[int]:
        """Returns top_k indices based on BM25 keyword matching."""
        tokenized_query = query.lower().split()
        scores = self.bm25.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1][:top_k]
        return list(top_indices)

    def semantic_search(self, query: str, top_k: int = 5) -> list[int]:
        """Returns top_k indices based on NumPy Cosine Similarity vector search."""
        query_vector = self.encoder.encode([query])
        q_norm = np.linalg.norm(query_vector, axis=1, keepdims=True)
        normalized_query = query_vector / (q_norm + 1e-10)
        
        # Compute cosine similarity across all corpus documents
        similarities = np.dot(self.normalized_corpus_embeddings, normalized_query.T).flatten()
        top_indices = np.argsort(similarities)[::-1][:top_k]
        return list(top_indices)

    def reciprocal_rank_fusion(self, bm25_results: list[int], semantic_results: list[int], k: int = 60) -> list[tuple[int, float]]:
        """
        Fuses BM25 and Semantic rank lists using Reciprocal Rank Fusion (RRF).
        """
        rrf_scores = {}
        
        for rank, idx in enumerate(bm25_results):
            if idx not in rrf_scores:
                rrf_scores[idx] = 0.0
            rrf_scores[idx] += 1.0 / (k + (rank + 1))
            
        for rank, idx in enumerate(semantic_results):
            if idx not in rrf_scores:
                rrf_scores[idx] = 0.0
            rrf_scores[idx] += 1.0 / (k + (rank + 1))
            
        sorted_candidates = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_candidates

    def hybrid_match(self, job_description: str, top_k: int = 5) -> list[tuple[int, float]]:
        """
        Executes the full hybrid pipeline: BM25 + NumPy Cosine Similarity + RRF Fusion.
        """
        bm25_res = self.keyword_search(job_description, top_k=top_k)
        semantic_res = self.semantic_search(job_description, top_k=top_k)
        
        final_ranked_list = self.reciprocal_rank_fusion(bm25_res, semantic_res)
        return final_ranked_list

# --- Example Testing Block ---
if __name__ == "__main__":
    sample_cvs = [
        "Experienced software engineer skilled in Python 3.11, Docker, and AWS Lambda serverless deployments.",
        "Frontend developer specialized in React, TypeScript, Tailwind CSS, and user experience design.",
        "Data scientist with expertise in machine learning, PyTorch, pandas, and semantic search architectures."
    ]
    matcher = HybridMatcher(sample_cvs)
    results = matcher.hybrid_match("Looking for a backend cloud developer with experience in Python and AWS Lambda.", top_k=2)
    print("\n--- Results ---", results)
