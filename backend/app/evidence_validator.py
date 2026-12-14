"""Evidence verification utilities.

Enforces BriefReady's core honesty rule:
Every Confirmed item must carry a verbatim quote that actually exists in either
the original client request or the verified client reply. Any unsupported
Confirmed item is demoted to Unclear with a transparent notice and recorded in
the Trust Report.
"""

import re
from app.schemas import (
    ContradictionItem,
    EvidenceSource,
    RejectedClaimItem,
    RequirementItem,
    TrustReportSummary,
    VerifiedClaimItem,
)

_UNFINALIZED_RE = re.compile(
    r"\b(?:have\s+not\s+finalized|haven't\s+finalized|not\s+finalized|undecided|not\s+sure|tbd|to\s+be\s+decided|will\s+send\s+[^.!?]*later|not\s+decided)\b",
    flags=re.IGNORECASE,
)


def find_verbatim_span(request_text: str, quote: str | None) -> tuple[int, int, str] | None:
    """Locate quote word-for-word in request_text (allowing whitespace normalization).

    Returns (start, end, exact_substring_from_request) or None if not found.
    """
    if not request_text or not quote or not quote.strip():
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


def find_span_across_sources(
    original_request: str,
    quote: str | None,
    client_reply: str | None = None,
    preferred_source: EvidenceSource | None = None,
) -> tuple[int, int, str, EvidenceSource] | None:
    """Locate a verbatim quote in original_request or client_reply, preserving source."""
    if not quote or not quote.strip():
        return None

    search_order: list[tuple[EvidenceSource, str]] = []
    if preferred_source == "reply" and client_reply:
        search_order.append(("reply", client_reply))
        search_order.append(("original", original_request))
    else:
        search_order.append(("original", original_request))
        if client_reply:
            search_order.append(("reply", client_reply))

    for src, text in search_order:
        span = find_verbatim_span(text, quote)
        if span is not None:
            return span[0], span[1], span[2], src
    return None


def verify_requirements_evidence(
    request_text: str,
    items: list[RequirementItem],
    client_reply: str | None = None,
) -> tuple[list[RequirementItem], list[str]]:
    """Verify every item's supporting quote against request_text (and optional client_reply)."""
    verified, notices, _ = verify_requirements_with_audit(
        request_text, items, client_reply=client_reply
    )
    return verified, notices


def verify_requirements_with_audit(
    request_text: str,
    items: list[RequirementItem],
    client_reply: str | None = None,
) -> tuple[list[RequirementItem], list[str], tuple[list[VerifiedClaimItem], list[RejectedClaimItem]]]:
    """Verify requirement items and emit detailed Trust Report verified/rejected claim records."""
    verified: list[RequirementItem] = []
    notices: list[str] = []
    verified_claims: list[VerifiedClaimItem] = []
    rejected_claims: list[RejectedClaimItem] = []

    for item in items:
        if item.status == "missing":
            verified.append(
                item.model_copy(
                    update={"quote": None, "start": None, "end": None, "source": None}
                )
            )
            continue

        span = find_span_across_sources(
            request_text,
            item.quote,
            client_reply=client_reply,
            preferred_source=item.source,
        )

        if span is not None:
            start, end, exact_quote, src = span

            # Guard: an explicit unfinalized/TBD phrase can never be Confirmed
            if item.status == "confirmed" and _UNFINALIZED_RE.search(exact_quote):
                reason = (
                    "Quote contains unfinalized or TBD wording; cannot be confirmed as a settled requirement."
                )
                notices.append(
                    f'Demoted "{item.text}" from Confirmed to Unclear: {reason}'
                )
                rejected_claims.append(
                    RejectedClaimItem(
                        claim_text=item.text,
                        category=item.category,
                        attempted_quote=exact_quote,
                        reason=reason,
                        action_taken="Demoted to Unclear",
                    )
                )
                verified.append(
                    item.model_copy(
                        update={
                            "status": "unclear",
                            "quote": exact_quote,
                            "start": start,
                            "end": end,
                            "source": src,
                            "question": item.question
                            or f'Please finalize details for: "{exact_quote}".',
                            "priority": item.priority or "blocking",
                            "why_it_matters": item.why_it_matters
                            or "Unfinalized dependencies block estimation and implementation.",
                        }
                    )
                )
                continue

            updated_item = item.model_copy(
                update={
                    "quote": exact_quote,
                    "start": start,
                    "end": end,
                    "source": src,
                }
            )
            verified.append(updated_item)

            if item.status == "confirmed":
                verified_claims.append(
                    VerifiedClaimItem(
                        claim_text=item.text,
                        category=item.category,
                        quote=exact_quote,
                        source=src,
                        start=start,
                        end=end,
                        verification_note=(
                            "Verified word-for-word against client reply."
                            if src == "reply"
                            else "Verified word-for-word against original client request."
                        ),
                    )
                )
            else:
                # Unclear item: quote exists, but wording is ambiguous/vague/unfinalized -> held from Confirmed
                rejected_claims.append(
                    RejectedClaimItem(
                        claim_text=item.text,
                        category=item.category,
                        attempted_quote=exact_quote,
                        reason=item.why_it_matters
                        or "Statement uses vague, subjective, or unfinalized wording without measurable criteria.",
                        action_taken="Held in Unclear (blocked from Confirmed)",
                    )
                )
            continue

        # Quote failed verification
        if item.status == "confirmed":
            reason = "No verbatim supporting quote was found in the original request or client reply."
            notices.append(
                f'Demoted "{item.text}" from Confirmed to Unclear because no verbatim supporting quote was found in the request.'
            )
            rejected_claims.append(
                RejectedClaimItem(
                    claim_text=item.text,
                    category=item.category,
                    attempted_quote=item.quote,
                    reason=reason,
                    action_taken="Demoted to Unclear",
                )
            )
            verified.append(
                item.model_copy(
                    update={
                        "status": "unclear",
                        "quote": None,
                        "start": None,
                        "end": None,
                        "source": None,
                        "question": item.question
                        or f'Can you confirm whether "{item.text}" is an explicit requirement?',
                        "priority": item.priority or "blocking",
                        "why_it_matters": item.why_it_matters
                        or "Unverified assumptions must be confirmed before scoping.",
                    }
                )
            )
        else:
            rejected_claims.append(
                RejectedClaimItem(
                    claim_text=item.text,
                    category=item.category,
                    attempted_quote=item.quote,
                    reason="Unclear claim lacked a verbatim quote in the source text.",
                    action_taken="Retained in Unclear without quote",
                )
            )
            verified.append(
                item.model_copy(
                    update={"quote": None, "start": None, "end": None, "source": None}
                )
            )

    return verified, notices, (verified_claims, rejected_claims)


def verify_contradictions_evidence(
    request_text: str,
    contradictions: list[ContradictionItem],
    client_reply: str | None = None,
) -> list[ContradictionItem]:
    """Keep only contradictions where BOTH conflicting statements have verified quotes."""
    valid, _ = verify_contradictions_with_audit(
        request_text, contradictions, client_reply=client_reply
    )
    return valid


def verify_contradictions_with_audit(
    request_text: str,
    contradictions: list[ContradictionItem],
    client_reply: str | None = None,
) -> tuple[list[ContradictionItem], list[RejectedClaimItem]]:
    """Verify contradictions against original/reply text and log any unverified ones."""
    valid: list[ContradictionItem] = []
    rejected: list[RejectedClaimItem] = []

    for item in contradictions:
        span_a = find_span_across_sources(
            request_text, item.quote_a, client_reply=client_reply, preferred_source=item.source_a
        )
        span_b = find_span_across_sources(
            request_text, item.quote_b, client_reply=client_reply, preferred_source=item.source_b
        )
        if span_a is None or span_b is None:
            rejected.append(
                RejectedClaimItem(
                    claim_text=f"Contradiction: {item.title}",
                    category="contradiction",
                    attempted_quote=f"{item.quote_a!r} vs {item.quote_b!r}",
                    reason="One or both sides of the reported contradiction could not be verified verbatim.",
                    action_taken="Rejected ungrounded contradiction",
                )
            )
            continue

        valid.append(
            item.model_copy(
                update={
                    "quote_a": span_a[2],
                    "start_a": span_a[0],
                    "end_a": span_a[1],
                    "source_a": span_a[3],
                    "quote_b": span_b[2],
                    "start_b": span_b[0],
                    "end_b": span_b[1],
                    "source_b": span_b[3],
                }
            )
        )
    return valid, rejected


def build_trust_report(
    verified_claims: list[VerifiedClaimItem],
    rejected_claims: list[RejectedClaimItem],
    contradictions_count: int = 0,
) -> TrustReportSummary:
    """Compute honest Trust Report statistics from actual validator outcomes."""
    v_count = len(verified_claims)
    r_count = len(rejected_claims)
    total = v_count + r_count
    rate = round((v_count / total) * 100.0, 1) if total > 0 else 0.0
    return TrustReportSummary(
        total_claims_checked=total,
        verified_claims_count=v_count,
        rejected_claims_count=r_count,
        verification_rate=rate,
        contradictions_count=contradictions_count,
        verified_claims=verified_claims,
        rejected_claims=rejected_claims,
    )
