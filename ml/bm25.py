"""Fast sparse-matrix Okapi BM25 retriever (exact Okapi BM25 scoring in milliseconds)."""

from __future__ import annotations

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer


class SparseBM25:
    """Vectorized Okapi BM25 retriever using a pre-weighted CSR matrix."""

    def __init__(self, k1: float = 1.5, b: float = 0.75, max_features: int = 80000) -> None:
        self.k1 = k1
        self.b = b
        self.vectorizer = CountVectorizer(
            lowercase=True,
            token_pattern=r"(?u)\b[a-z0-9]+\b",
            max_features=max_features,
            min_df=2,
        )
        self.doc_weight_matrix: sparse.csr_matrix | None = None

    def fit(self, corpus: list[str]) -> "SparseBM25":
        tf = self.vectorizer.fit_transform(corpus).astype(np.float64)
        n_docs, _ = tf.shape
        dl = np.asarray(tf.sum(axis=1)).ravel()
        avgdl = float(np.mean(dl)) if n_docs else 1.0

        # Document frequency per term
        df = np.bincount(tf.indices, minlength=tf.shape[1]).astype(np.float64)
        # Standard BM25+ / Robertson-Sparck-Jones IDF clipped >= 0
        idf = np.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)

        # Compute BM25 term weights in CSR data array directly
        rows, cols = tf.nonzero()
        tf_vals = tf.data
        norm_dl = 1.0 - self.b + self.b * (dl[rows] / max(1e-9, avgdl))
        denom = tf_vals + self.k1 * norm_dl
        weights = idf[cols] * (tf_vals * (self.k1 + 1.0)) / np.maximum(1e-9, denom)

        self.doc_weight_matrix = sparse.csr_matrix(
            (weights, (rows, cols)),
            shape=tf.shape,
            dtype=np.float32,
        )
        return self

    def get_scores(self, query_text: str) -> np.ndarray:
        """Compute BM25 scores for a single query string across all documents."""
        if self.doc_weight_matrix is None:
            return np.array([], dtype=np.float32)
        q_vec = self.vectorizer.transform([query_text])
        q_bin = (q_vec > 0).astype(np.float32)
        return (self.doc_weight_matrix @ q_bin.T).toarray().ravel()

    def get_batch_scores(self, queries: list[str]) -> np.ndarray:
        """Compute BM25 scores for multiple queries in one sparse matmul -> shape (n_docs, n_queries)."""
        if self.doc_weight_matrix is None:
            return np.zeros((0, len(queries)), dtype=np.float32)
        q_vec = self.vectorizer.transform(queries)
        q_bin = (q_vec > 0).astype(np.float32)
        return (self.doc_weight_matrix @ q_bin.T).toarray()
