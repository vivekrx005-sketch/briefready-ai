"""Evidence verification utilities.

Enforces BriefReady's core honesty rule:
Every Confirmed (and quoted Unclear) item must carry a verbatim quote that
actually exists in the original client request. Any unsupported Confirmed item
is demoted to Unclear with a transparent notice.
"""

import re
from app.schemas import ContradictionItem, RequirementItem


def find_verbatim_span(request_text: str, quote: str | None) -> tuple[int, int, str] | None:
    """Locate quote word-for-word in request_text (allowing whitespace normalization).

    Returns (start, end, exact_substring_from_request) or None if not found.
    """
    if not quote or not quote.strip():
        return None

    cleaned = quote.strip()
    exact_idx = request_text.find(cleaned)
    if exact_idx != -1:
        end_idx = exact_idx + len(cleaned)
        return exact_idx, end_idx, request_text[exact_idx:end_idx]

    # Normalize internal whitespace only, never altering words or punctuation.
    tokens = cleaned.split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(token) for token in tokens)
    match = re.search(pattern, request_text)
    if match:
        return match.start(), match.end(), request_text[match.start() : match.end()]

    # Case-insensitive fallback if exact casing differed slightly
    match_ci = re.search(pattern, request_text, flags=re.IGNORECASE)
    if match_ci:
        return match_ci.start(), match_ci.end(), request_text[match_ci.start() : match_ci.end()]

    return None


def verify_requirements_evidence(
    request_text: str,
    items: list[RequirementItem],
) -> tuple[list[RequirementItem], list[str]]:
    """Verify every item's supporting quote against request_text."""
    verified: list[RequirementItem] = []
    notices: list[str] = []

    for item in items:
        if item.status == "missing":
            verified.append(
                item.model_copy(update={"quote": None, "start": None, "end": None})
            )
            continue

        span = find_verbatim_span(request_text, item.quote)
        if span is not None:
            start, end, exact_quote = span
            verified.append(
                item.model_copy(
                    update={"quote": exact_quote, "start": start, "end": end}
                )
            )
            continue

        # Quote failed verification
        if item.status == "confirmed":
            notices.append(
                f'Demoted "{item.text}" from Confirmed to Unclear because no verbatim supporting quote was found in the request.'
            )
            verified.append(
                item.model_copy(
                    update={
                        "status": "unclear",
                        "quote": None,
                        "start": None,
                        "end": None,
                        "question": item.question
                        or f'Can you confirm whether "{item.text}" is an explicit requirement?',
                        "priority": item.priority or "blocking",
                        "why_it_matters": item.why_it_matters
                        or "Unverified assumptions must be confirmed before scoping.",
                    }
                )
            )
        else:
            verified.append(
                item.model_copy(update={"quote": None, "start": None, "end": None})
            )

    return verified, notices


def verify_contradictions_evidence(
    request_text: str,
    contradictions: list[ContradictionItem],
) -> list[ContradictionItem]:
    """Keep only contradictions where BOTH conflicting statements have verified quotes."""
    valid: list[ContradictionItem] = []
    for item in contradictions:
        span_a = find_verbatim_span(request_text, item.quote_a)
        span_b = find_verbatim_span(request_text, item.quote_b)
        if span_a is None or span_b is None:
            continue
        valid.append(
            item.model_copy(
                update={
                    "quote_a": span_a[2],
                    "start_a": span_a[0],
                    "end_a": span_a[1],
                    "quote_b": span_b[2],
                    "start_b": span_b[0],
                    "end_b": span_b[1],
                }
            )
        )
    return valid
