"""Local ML semantic matcher powered by scikit-learn TF-IDF + cosine similarity.

Used both in offline ML+Rules mode and as an evidence-grounding assistant
when users add or edit deliverables in the BriefReady frontend.
Never invents quotes: every returned match maps back to an exact substring
offset in the client's original request text.
"""

import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.rules_engine import VAGUE_LEXICON, split_sentences_with_offsets


@dataclass
class MLMatchResult:
    matched_quote: str | None
    start: int | None
    end: int | None
    similarity: float
    token_overlap: float
    has_vague_or_unfinalized: bool
    status: str  # "confirmed" | "needs_clarification" | "assumed"
    reason: str


_STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "with",
    "by", "is", "are", "be", "we", "our", "should", "must", "need", "want",
    "system", "app", "application", "platform", "feature", "module",
}


def _normalize_stem(word: str) -> str:
    for suffix in ("ings", "ing", "ers", "er", "ies", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _content_tokens(text: str) -> set[str]:
    return {
        _normalize_stem(t)
        for t in re.findall(r"[a-z0-9]+", text.lower())
        if len(t) > 2 and t not in _STOPWORDS
    }


def evaluate_deliverable_with_ml(request_text: str, label: str) -> MLMatchResult:
    """Match a user-added or edited deliverable against original request sentences using TF-IDF."""
    cleaned_label = label.strip()
    if not cleaned_label or not request_text.strip():
        return MLMatchResult(
            matched_quote=None,
            start=None,
            end=None,
            similarity=0.0,
            token_overlap=0.0,
            has_vague_or_unfinalized=False,
            status="assumed",
            reason="Empty request or deliverable label; cannot verify against client text.",
        )

    spans = split_sentences_with_offsets(request_text)
    if not spans:
        return MLMatchResult(
            matched_quote=None,
            start=None,
            end=None,
            similarity=0.0,
            token_overlap=0.0,
            has_vague_or_unfinalized=False,
            status="assumed",
            reason="No sentences available in original request to verify against.",
        )

    corpus = [s.text for s in spans] + [cleaned_label]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
    try:
        tfidf = vectorizer.fit_transform(corpus)
        sims = cosine_similarity(tfidf[-1], tfidf[:-1]).flatten()
    except ValueError:
        sims = [0.0] * len(spans)

    label_tokens = _content_tokens(cleaned_label)
    best_idx = 0
    best_combined = -1.0
    best_sim = 0.0
    best_overlap = 0.0

    for idx, span in enumerate(spans):
        sim = float(sims[idx])
        span_tokens = _content_tokens(span.text)
        overlap = (
            len(label_tokens & span_tokens) / max(1, len(label_tokens))
            if label_tokens
            else 0.0
        )
        combined = (0.65 * sim) + (0.35 * overlap)
        if combined > best_combined:
            best_combined = combined
            best_idx = idx
            best_sim = sim
            best_overlap = overlap

    best_span = spans[best_idx]
    lower_span = best_span.text.lower()
    has_unfinalized = bool(
        re.search(
            r"\b(?:not\s+finalized|haven't\s+finalized|have\s+not\s+finalized|undecided|tbd|later|not\s+sure)\b",
            lower_span,
        )
    )
    has_vague = any(
        re.search(r"\b" + re.escape(term) + r"\b", lower_span)
        for term in VAGUE_LEXICON
    )
    is_ambiguous = has_unfinalized or has_vague

    # Strong semantic + lexical grounding in original request
    if best_combined >= 0.30 or best_overlap >= 0.50:
        if is_ambiguous:
            return MLMatchResult(
                matched_quote=best_span.text,
                start=best_span.start,
                end=best_span.end,
                similarity=round(best_sim, 2),
                token_overlap=round(best_overlap, 2),
                has_vague_or_unfinalized=True,
                status="needs_clarification",
                reason=(
                    f"ML matched original statement (score {best_combined:.2f}), "
                    "but that sentence contains vague or unfinalized wording requiring clarification."
                ),
            )
        return MLMatchResult(
            matched_quote=best_span.text,
            start=best_span.start,
            end=best_span.end,
            similarity=round(best_sim, 2),
            token_overlap=round(best_overlap, 2),
            has_vague_or_unfinalized=False,
            status="confirmed",
            reason=f"Verified against client request via TF-IDF similarity ({best_combined:.2f}).",
        )

    # Weak/partial similarity
    if best_combined >= 0.14 or best_overlap >= 0.25:
        return MLMatchResult(
            matched_quote=best_span.text,
            start=best_span.start,
            end=best_span.end,
            similarity=round(best_sim, 2),
            token_overlap=round(best_overlap, 2),
            has_vague_or_unfinalized=is_ambiguous,
            status="needs_clarification",
            reason=(
                f"Partially related to client text (score {best_combined:.2f}), "
                "but exact deliverable scope is not explicitly confirmed."
            ),
        )

    # Not mentioned in the original request -> Assumed (never Confirmed!)
    return MLMatchResult(
        matched_quote=None,
        start=None,
        end=None,
        similarity=round(best_sim, 2),
        token_overlap=round(best_overlap, 2),
        has_vague_or_unfinalized=False,
        status="assumed",
        reason="Not found in the original client request; marked as an unconfirmed assumption.",
    )
