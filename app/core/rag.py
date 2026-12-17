"""Hybrid BM25 + TF-IDF Vector RAG with retrieval-layer RBAC namespace filtering."""

import math
import re
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.models import DocumentChunk
from app.schemas import Citation


TOKEN_RE = re.compile(r"[a-z0-9]+")
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were",
    "will", "with", "what", "when", "where", "who", "how", "why", "explain", "tell",
    "me", "about", "does", "do", "say", "can", "i", "my", "using", "used", "use",
    "may", "must", "also", "per", "each", "only", "their", "this", "these", "those",
    "such", "both", "more", "most", "into", "between", "without", "find",
}


def _tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP_WORDS]


def _bm25_scores(query_tokens: list[str], docs_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Compute BM25 relevance scores over a pre-filtered list of allowed document chunks."""
    n_docs = len(docs_tokens)
    if n_docs == 0:
        return []
    avg_dl = sum(len(d) for d in docs_tokens) / max(n_docs, 1)
    df: Counter[str] = Counter()
    for tokens in docs_tokens:
        for t in set(tokens):
            df[t] += 1

    scores = []
    for tokens in docs_tokens:
        dl = len(tokens)
        tf = Counter(tokens)
        score = 0.0
        for q in query_tokens:
            if q not in tf:
                continue
            idf = math.log(1 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            freq = tf[q]
            denom = freq + k1 * (1 - b + b * (dl / max(avg_dl, 1.0)))
            score += idf * (freq * (k1 + 1)) / max(denom, 1e-9)
        scores.append(score)
    return scores


def retrieve_with_rbac(
    db: Session,
    query: str,
    allowed_namespaces: list[str],
    top_k: int = 3,
) -> list[Citation]:
    """
    Retrieve top-k chunks ONLY from `allowed_namespaces` at the SQL query boundary.
    Unauthorized namespaces never enter the BM25/TF-IDF index or LLM context.
    """
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.namespace.in_(allowed_namespaces))
        .all()
    )
    if not chunks:
        return []

    texts = [c.content for c in chunks]
    q_tokens = _tokenize(query)
    docs_tokens = [_tokenize(t) for t in texts]

    bm25_raw = _bm25_scores(q_tokens, docs_tokens)
    # Saturating normalization prevents weak 1-token coincidences from reaching 1.0
    bm25_norm = [s / (s + 2.5) if s > 0 else 0.0 for s in bm25_raw]

    # TF-IDF cosine vector score
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
    try:
        doc_matrix = vectorizer.fit_transform(texts)
        q_vec = vectorizer.transform([query])
        vec_scores = cosine_similarity(q_vec, doc_matrix)[0].tolist()
    except ValueError:
        vec_scores = [0.0] * len(chunks)

    # Hybrid fusion (55% BM25 + 45% TF-IDF Vector)
    scored: list[tuple[float, DocumentChunk]] = []
    for idx, chunk in enumerate(chunks):
        hybrid = 0.55 * bm25_norm[idx] + 0.45 * float(vec_scores[idx])
        if hybrid > 0.05:
            scored.append((hybrid, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    results: list[Citation] = []
    for score, chunk in scored[:top_k]:
        excerpt = chunk.content.strip()
        if len(excerpt) > 320:
            excerpt = excerpt[:317].rstrip() + "..."
        results.append(
            Citation(
                source=chunk.title,
                section=chunk.section_ref,
                namespace=chunk.namespace,
                score=round(float(score), 3),
                excerpt=excerpt,
            )
        )
    return results


def format_cited_rag_answer(query: str, citations: list[Citation]) -> str:
    """Compose a grounded answer adhering strictly to E.V.A's cited-answer contract."""
    if not citations:
        return (
            "I could not find a matching clause in your permitted VVCE document namespaces. "
            "Please rephrase your question or contact the Department of CSE (AI & ML) office."
        )

    lines = ["Here is what VVCE official documents state based on your authorized access:\n"]
    for i, c in enumerate(citations, 1):
        lines.append(f"**{i}. {c.source} — _{c.section}_** (`namespace: {c.namespace}`, relevance `{c.score}`)")
        lines.append(f"> {c.excerpt}\n")
    lines.append("**Citations:** " + " | ".join(f"[{c.source}, {c.section}]" for c in citations))
    return "\n".join(lines)
