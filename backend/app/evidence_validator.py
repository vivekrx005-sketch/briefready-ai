"""Semantic and verbatim evidence verification engine.

Enforces BriefReady's core honesty rule:
Every Client-Verified Confirmed item must carry a verbatim quote from the
original client request or recorded reply AND that quote must genuinely
support the meaning, numeric entities, dates, currencies, platforms, category,
and polarity of the claim. Any unsupported or edited claim fails safely to
Unclear with an explicit rejection reason in the Trust Report.
"""

import re

from app.schemas import (
    ContradictionItem,
    EvidenceSource,
    RejectedClaimItem,
    RequirementItem,
    SupersededItem,
    TrustReportSummary,
    VerifiedClaimItem,
)

_UNFINALIZED_RE = re.compile(
    r"\b(?:have\s+not\s+finalized|haven't\s+finalized|not\s+finalized|undecided|not\s+sure|tbd|to\s+be\s+decided|will\s+send\s+[^.!?]*later|not\s+decided|whether\s+[^.!?]*is\s+needed)\b",
    flags=re.IGNORECASE,
)

_NEGATION_MARKER_RE = re.compile(
    r"\b(?:no|not|never|without|do\s+not|don't|does\s+not|doesn't|should\s+not|shouldn't|must\s+not|mustn't|not\s+required|not\s+needed|exclude|excluded|avoid|except|no\s+need\s+for|not\s+interested\s+in)\b",
    flags=re.IGNORECASE,
)

_WORD_TO_NUM: dict[str, str] = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
}

_MONTH_MAP: dict[str, str] = {
    "jan": "january",
    "january": "january",
    "feb": "february",
    "february": "february",
    "mar": "march",
    "march": "march",
    "apr": "april",
    "april": "april",
    "may": "may",
    "jun": "june",
    "june": "june",
    "jul": "july",
    "july": "july",
    "aug": "august",
    "august": "august",
    "sep": "september",
    "sept": "september",
    "september": "september",
    "oct": "october",
    "october": "october",
    "nov": "november",
    "november": "november",
    "dec": "december",
    "december": "december",
}

_SYNONYM_CANON: dict[str, str] = {
    "photos": "image",
    "photo": "image",
    "images": "image",
    "image": "image",
    "pictures": "image",
    "photography": "image",
    "copy": "text",
    "content": "text",
    "written": "text",
    "material": "text",
    "pages": "page",
    "screens": "screen",
    "customers": "customer",
    "shoppers": "customer",
    "buyers": "customer",
    "clients": "client",
    "residents": "resident",
    "students": "student",
    "patients": "patient",
    "members": "member",
    "users": "user",
    "payments": "payment",
    "checkout": "payment",
    "authentication": "login",
    "auth": "login",
    "signin": "login",
    "budget": "cost",
    "price": "cost",
    "fee": "cost",
    "charges": "cost",
    "deadline": "date",
    "completed": "complete",
    "delivered": "complete",
    "launch": "complete",
    "provide": "supply",
    "provided": "supply",
    "handle": "supply",
}

_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "for", "to", "of", "in", "on", "at", "by",
    "with", "from", "is", "are", "was", "were", "be", "been", "must", "should", "will",
    "can", "may", "our", "my", "we", "you", "they", "their", "this", "that", "it",
    "all", "as", "into", "if", "when", "then", "also", "only", "not", "no", "none",
    "required", "requirement", "confirmed", "scope", "target", "stated", "noted",
    "specification", "specified", "explicitly", "excluded", "exclusion", "out",
    "optional", "future", "mvp", "current", "need", "want", "build", "create",
    "system", "website", "site", "app", "application", "platform", "project",
    "size", "limit", "preference", "delivery", "responsibility", "definition", "done",
    "functional", "technical", "design", "format", "objective", "business", "context",
    "audience", "users", "user", "client", "reply", "resolved",
}

_LABEL_PREFIX_RE = re.compile(
    r"^(?:Target\s+users\s*(?:&\s*audience)?|Target\s+audience|Project\s+objective|Business\s+context|"
    r"Functional\s+scope|Deliverable\s+scope\s+size|Stated\s+budget|Target\s+delivery\s+deadline|"
    r"Design\s+preference\s+noted|Technical\s*/\s*platform\s+specification|Design\s*/\s*format\s+specification|"
    r"Content\s+responsibility|Definition\s+of\s+done|Confirmed\s+Exclusion\s*\([^)]*\)|"
    r"Optional\s+Future\s+Scope\s*\([^)]*\)|Revision\s+limit\s+specified|Resolved\s+requirement)\s*:\s*",
    flags=re.IGNORECASE,
)

_CRITICAL_PLATFORMS = (
    "ios", "android", "flutter", "react native", "vercel", "netlify", "aws",
    "wordpress", "shopify", "figma", "svg", "png", "pdf", "stripe", "razorpay",
    "paypal", "iot", "sensor", "sensors", "blockchain", "ai", "ml",
)

_AUDIENCE_NOUNS_RE = re.compile(
    r"\b(?:customers?|shoppers?|buyers?|residents?|students?|patients?|families|members?|"
    r"visitors?|guests?|subscribers?|employees?|organizers?|readers?|learners?|drivers?|admins?|"
    r"tourists?|freelancers?|doctors?|teachers?|merchants?|vendors?|audience|consumers?|clients?|"
    r"end[- ]?users?|community\s+members?)\b",
    flags=re.IGNORECASE,
)


def _strip_claim_prefix(claim_text: str) -> str:
    return _LABEL_PREFIX_RE.sub("", claim_text.strip()).strip()


def _extract_numbers(text: str) -> set[str]:
    nums: set[str] = set()
    lower = text.lower()
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(k)?\b", lower):
        raw = m.group(1).replace(",", "")
        if m.group(2) == "k":
            try:
                nums.add(str(int(float(raw) * 1000)))
            except ValueError:
                nums.add(raw)
        else:
            nums.add(raw)
    for word, digit in _WORD_TO_NUM.items():
        if re.search(rf"\b{word}\b", lower):
            nums.add(digit)
    return nums


def _extract_currencies(text: str) -> set[str]:
    found: set[str] = set()
    if "₹" in text or re.search(r"\b(?:inr|rs\.?)\b", text, flags=re.IGNORECASE):
        found.add("INR")
    if "$" in text or re.search(r"\busd\b", text, flags=re.IGNORECASE):
        found.add("USD")
    if "£" in text or re.search(r"\bgbp\b", text, flags=re.IGNORECASE):
        found.add("GBP")
    if "€" in text or re.search(r"\beur\b", text, flags=re.IGNORECASE):
        found.add("EUR")
    return found


def _extract_months(text: str) -> set[str]:
    months: set[str] = set()
    for token in re.findall(r"[a-z]+", text.lower()):
        if token in _MONTH_MAP:
            months.add(_MONTH_MAP[token])
    return months


def _canonical_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        if len(tok) <= 2 or tok in _STOPWORDS:
            continue
        canon = _SYNONYM_CANON.get(tok, tok)
        if len(canon) > 4 and canon.endswith("ies"):
            canon = canon[:-3] + "y"
        elif len(canon) > 4 and canon.endswith("s") and not canon.endswith("ss"):
            canon = canon[:-1]
        tokens.add(canon)
    return tokens


def _quote_clause_supports_polarity(
    claim_core: str,
    exact_quote: str,
    polarity: str,
) -> tuple[bool, str | None]:
    """Check whether positive/negative meaning of claim matches quote clause polarity."""
    if polarity in ("excluded", "optional_future", "uncertain"):
        return True, None

    lower_q = exact_quote.lower()
    if re.search(r"\bnot\s+only\b[\s\S]*\bbut\s+also\b", lower_q):
        return True, None

    claim_tokens = _canonical_tokens(claim_core)
    clauses = re.split(r"(?:[,;.]|\bbut\b|\bhowever\b)", lower_q)

    for clause in clauses:
        clause_tokens = _canonical_tokens(clause)
        if not claim_tokens or not (claim_tokens & clause_tokens):
            continue
        # Clause specifically mentions the claimed concepts! Check if negated.
        if _NEGATION_MARKER_RE.search(clause):
            return (
                False,
                f'Polarity mismatch: quote clause "{clause.strip()}" negates or excludes this requirement.',
            )

    if len(clauses) == 1 and _NEGATION_MARKER_RE.search(lower_q):
        return (
            False,
            f'Polarity mismatch: quote "{exact_quote}" expresses an exclusion/negation rather than an active requirement.',
        )
    return True, None


def verify_claim_semantics(
    claim_text: str,
    category: str,
    exact_quote: str,
    polarity: str = "required",
) -> tuple[bool, str | None]:
    """Enforce semantic & entity-level grounding between a claim and its cited quote."""
    claim_core = _strip_claim_prefix(claim_text)
    if not claim_core:
        return True, None

    # 1. Critical numbers & quantities must match (e.g. "800" in "800 university students")
    claim_nums = _extract_numbers(claim_core)
    quote_nums = _extract_numbers(exact_quote)
    missing_nums = claim_nums - quote_nums
    if missing_nums:
        return (
            False,
            f"Numeric mismatch: claim cites {', '.join(sorted(missing_nums))}, which is missing from quote \"{exact_quote}\".",
        )

    # 2. Currencies must match
    claim_curr = _extract_currencies(claim_core)
    quote_curr = _extract_currencies(exact_quote)
    if claim_curr and not (claim_curr & quote_curr):
        return (
            False,
            f"Currency mismatch: claim states {'/'.join(sorted(claim_curr))} not found in quote \"{exact_quote}\".",
        )

    # 3. Calendar months must match
    claim_months = _extract_months(claim_core)
    quote_months = _extract_months(exact_quote)
    missing_months = claim_months - quote_months
    if missing_months:
        return (
            False,
            f"Date mismatch: claim mentions {', '.join(sorted(missing_months))}, absent from quote \"{exact_quote}\".",
        )

    # 4. Critical platforms / tech entities must match if asserted in claim
    claim_l = claim_core.lower()
    quote_l = exact_quote.lower()
    for term in _CRITICAL_PLATFORMS:
        pat = rf"\b{re.escape(term)}\b"
        if re.search(pat, claim_l) and not re.search(pat, quote_l):
            return (
                False,
                f"Entity mismatch: claim specifies '{term}', which does not appear in quote \"{exact_quote}\".",
            )

    # 5. Category-specific integrity: target_users cannot be verified by business-owner wording like "for my bakery"
    if category == "target_users":
        if not _AUDIENCE_NOUNS_RE.search(exact_quote) and not re.search(r"\busers?\b", quote_l):
            return (
                False,
                f"Category mismatch: quote \"{exact_quote}\" describes business context rather than target users/audience.",
            )
        # Never treat "user login" alone as target audience
        if re.search(r"\buser\s+login\b", quote_l) and not _AUDIENCE_NOUNS_RE.search(exact_quote):
            return (
                False,
                f"Category mismatch: quote \"{exact_quote}\" refers to login authentication rather than target audience.",
            )

    # 6. Polarity consistency (positive claim cannot rely on negative quote)
    pol_ok, pol_reason = _quote_clause_supports_polarity(claim_core, exact_quote, polarity)
    if not pol_ok:
        return False, pol_reason

    # 7. Substantive token / synonym overlap check
    c_tokens = _canonical_tokens(claim_core)
    q_tokens = _canonical_tokens(exact_quote)
    if c_tokens:
        overlap = len(c_tokens & q_tokens) / len(c_tokens)
        unmatched = sorted(c_tokens - q_tokens)
        if overlap < 0.40 and unmatched:
            return (
                False,
                f"Semantic mismatch: claim concepts ({', '.join(unmatched[:4])}) are not supported by quote \"{exact_quote}\".",
            )

    return True, None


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

    tokens = cleaned.split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(token) for token in tokens)
    match = re.search(pattern, request_text)
    if match:
        return match.start(), match.end(), request_text[match.start() : match.end()]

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


def _find_alternative_evidence(
    claim_text: str,
    category: str,
    original_request: str,
    client_reply: str | None,
    polarity: str = "required",
) -> tuple[int, int, str, EvidenceSource] | None:
    """Search sentences across original_request + client_reply for true semantic+verbatim support."""
    candidates: list[tuple[EvidenceSource, str]] = [("original", original_request)]
    if client_reply:
        candidates.append(("reply", client_reply))

    for src, text in candidates:
        for m in re.finditer(r"[^\r\n.!?]+[.!?]?", text):
            sent = m.group(0).strip()
            if len(sent) < 4:
                continue
            ok, _ = verify_claim_semantics(claim_text, category, sent, polarity=polarity)
            if ok:
                return m.start(), m.start() + len(sent), sent, src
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


def _matches_superseded_value(
    quote: str,
    claim_text: str,
    claim_category: str,
    superseded_quotes: set[str] | None,
    superseded_items: list[SupersededItem] | None = None,
) -> bool:
    """Check whether a non-excluded claim relies on a superseded quote/value."""
    if not superseded_quotes and not superseded_items:
        return False
    q_low = " ".join(quote.strip().lower().split())
    c_low = " ".join(claim_text.strip().lower().split())

    def _hit(sq: str) -> bool:
        sq_low = " ".join(sq.strip().lower().split())
        if not sq_low:
            return False
        if sq_low == q_low or sq_low == c_low:
            return True
        pat = rf"(?<!\w){re.escape(sq_low)}(?!\w)"
        return bool(re.search(pat, q_low) or re.search(pat, c_low))

    if superseded_items:
        for sup in superseded_items:
            if sup.category == claim_category or claim_category in ("budget", "timeline", "deliverables", "constraints", "technical_requirements", "functional_requirements"):
                if sup.category == claim_category and _hit(sup.previous_quote):
                    return True
                # Same quote directly superseded (except broad project_objective multi-clause text)
                if claim_category != "project_objective" and _hit(sup.previous_quote):
                    return True
    elif superseded_quotes:
        for sq in superseded_quotes:
            if claim_category != "project_objective" and _hit(sq):
                return True
    return False


def verify_requirements_with_audit(
    request_text: str,
    items: list[RequirementItem],
    client_reply: str | None = None,
    superseded_quotes: set[str] | None = None,
    superseded_items: list[SupersededItem] | None = None,
) -> tuple[list[RequirementItem], list[str], tuple[list[VerifiedClaimItem], list[RejectedClaimItem]]]:
    """Verify requirement items syntactically + semantically and emit Trust Report audit records."""
    verified: list[RequirementItem] = []
    notices: list[str] = []
    verified_claims: list[VerifiedClaimItem] = []
    rejected_claims: list[RejectedClaimItem] = []
    seen_claim_keys: set[tuple[str, str]] = set()

    for item in items:
        if item.status == "missing":
            verified.append(
                item.model_copy(
                    update={
                        "quote": None,
                        "start": None,
                        "end": None,
                        "source": None,
                        "verification_state": "unverified",
                    }
                )
            )
            continue

        if item.verification_state == "superseded":
            notices.append(f'Removed superseded item "{item.text}" from active scope.')
            continue

        # Never allow user_approved items to impersonate client_verified evidence
        if item.verification_state == "user_approved":
            rejected_claims.append(
                RejectedClaimItem(
                    claim_text=item.text,
                    category=item.category,
                    attempted_quote=item.quote,
                    reason="Manually approved assumption by user; not client-verified evidence.",
                    action_taken="Marked User Approved (excluded from Client Verified rate)",
                )
            )
            verified.append(
                item.model_copy(
                    update={"status": "unclear", "quote": None, "start": None, "end": None, "source": None}
                )
            )
            continue

        span = find_span_across_sources(
            request_text,
            item.quote,
            client_reply=client_reply,
            preferred_source=item.source,
        )

        # If manually edited and supplied quote is missing or no longer semantically valid, search for alternative evidence
        if item.manually_edited and span is not None:
            sem_ok, _ = verify_claim_semantics(
                item.text, item.category, span[2], polarity=item.polarity
            )
            if not sem_ok:
                alt = _find_alternative_evidence(
                    item.text,
                    item.category,
                    request_text,
                    client_reply,
                    polarity=item.polarity,
                )
                if alt is not None:
                    span = alt

        elif item.manually_edited and span is None:
            alt = _find_alternative_evidence(
                item.text,
                item.category,
                request_text,
                client_reply,
                polarity=item.polarity,
            )
            if alt is not None:
                span = alt

        if span is not None:
            start, end, exact_quote, src = span

            # Guard 1: Check superseded evidence -> remove from active scope cleanly (preserved in superseded_items)
            if item.verification_state == "superseded" or (
                item.polarity != "excluded"
                and _matches_superseded_value(
                    exact_quote,
                    item.text,
                    item.category,
                    superseded_quotes,
                    superseded_items=superseded_items,
                )
            ):
                notices.append(f'Moved "{item.text}" to Superseded Corrections (excluded from active scope).')
                continue

            # Guard 2: Unfinalized / TBD wording can never be Confirmed
            if item.status == "confirmed" and _UNFINALIZED_RE.search(exact_quote):
                reason = "Quote contains unfinalized or TBD wording; cannot be confirmed as a settled requirement."
                notices.append(f'Demoted "{item.text}" from Confirmed to Unclear: {reason}')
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
                            "verification_state": "held_unclear",
                            "rejection_reason": reason,
                            "quote": exact_quote,
                            "start": start,
                            "end": end,
                            "source": src,
                            "question": item.question or f'Please finalize details for: "{exact_quote}".',
                            "priority": item.priority or "blocking",
                            "why_it_matters": item.why_it_matters
                            or "Unfinalized dependencies block estimation and implementation.",
                        }
                    )
                )
                continue

            # Guard 3: Semantic & entity claim-to-evidence validation!
            sem_ok, sem_reason = verify_claim_semantics(
                item.text, item.category, exact_quote, polarity=item.polarity
            )
            if not sem_ok:
                reason = sem_reason or "Claim does not match the cited client evidence."
                notices.append(f'Rejected verification for "{item.text}": {reason}')
                rejected_claims.append(
                    RejectedClaimItem(
                        claim_text=item.text,
                        category=item.category,
                        attempted_quote=exact_quote,
                        reason=reason,
                        action_taken=(
                            "Rejected Unsupported Edit (moved to Unclear)"
                            if item.manually_edited
                            else "Demoted Unsupported Claim to Unclear"
                        ),
                    )
                )
                verified.append(
                    item.model_copy(
                        update={
                            "status": "unclear",
                            "verification_state": "rejected",
                            "rejection_reason": reason,
                            "quote": None,
                            "start": None,
                            "end": None,
                            "source": None,
                            "question": item.question
                            or f'Please obtain client confirmation for edited claim: "{item.text}".',
                            "priority": "blocking",
                            "why_it_matters": reason,
                        }
                    )
                )
                continue

            if item.status == "confirmed":
                dedup_key = (item.category, item.text.strip().lower())
                if dedup_key not in seen_claim_keys:
                    seen_claim_keys.add(dedup_key)
                    verified_claims.append(
                        VerifiedClaimItem(
                            claim_text=item.text,
                            category=item.category,
                            quote=exact_quote,
                            source=src,
                            start=start,
                            end=end,
                            verification_note=(
                                "Verified semantically and word-for-word against client reply."
                                if src == "reply"
                                else "Verified semantically and word-for-word against original client request."
                            ),
                        )
                    )
                verified.append(
                    item.model_copy(
                        update={
                            "quote": exact_quote,
                            "start": start,
                            "end": end,
                            "source": src,
                            "verification_state": "client_verified",
                            "rejection_reason": None,
                        }
                    )
                )
            else:
                # Unclear / conflict / optional item held from Confirmed
                reason = (
                    item.rejection_reason
                    or item.why_it_matters
                    or "Statement uses vague, subjective, or unfinalized wording without measurable criteria."
                )
                rejected_claims.append(
                    RejectedClaimItem(
                        claim_text=item.text,
                        category=item.category,
                        attempted_quote=exact_quote,
                        reason=reason,
                        action_taken="Held in Unclear (blocked from Confirmed)",
                    )
                )
                verified.append(
                    item.model_copy(
                        update={
                            "quote": exact_quote,
                            "start": start,
                            "end": end,
                            "source": src,
                            "verification_state": "held_unclear",
                        }
                    )
                )
            continue

        # Quote failed verbatim verification (missing or non-existent quote)
        if item.status == "confirmed":
            reason = "No verbatim supporting quote was found in the original request or client reply."
            notices.append(
                f'Demoted "{item.text}" from Confirmed to Unclear because no verbatim supporting quote was found.'
            )
            rejected_claims.append(
                RejectedClaimItem(
                    claim_text=item.text,
                    category=item.category,
                    attempted_quote=item.quote,
                    reason=reason,
                    action_taken=(
                        "Rejected Unsupported Edit (moved to Unclear)"
                        if item.manually_edited
                        else "Demoted to Unclear"
                    ),
                )
            )
            verified.append(
                item.model_copy(
                    update={
                        "status": "unclear",
                        "verification_state": "rejected",
                        "rejection_reason": reason,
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
            reason = (
                item.rejection_reason
                or "Claim lacked a verbatim supporting quote in the source text."
            )
            rejected_claims.append(
                RejectedClaimItem(
                    claim_text=item.text,
                    category=item.category,
                    attempted_quote=item.quote,
                    reason=reason,
                    action_taken=(
                        "Rejected Unsupported Edit (retained in Unclear)"
                        if item.manually_edited
                        else "Retained in Unclear without quote"
                    ),
                )
            )
            verified.append(
                item.model_copy(
                    update={
                        "quote": None,
                        "start": None,
                        "end": None,
                        "source": None,
                        "verification_state": "rejected" if item.manually_edited else "held_unclear",
                        "rejection_reason": reason if item.manually_edited else item.rejection_reason,
                    }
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
    superseded_items: list[SupersededItem] | None = None,
) -> TrustReportSummary:
    """Compute honest Trust Report statistics strictly from current authoritative validator outcomes."""
    v_count = len(verified_claims)
    r_count = len(rejected_claims)
    total = v_count + r_count
    rate = round((v_count / total) * 100.0, 1) if total > 0 else 0.0

    held_count = sum(1 for rc in rejected_claims if "held in unclear" in rc.action_taken.lower())
    unsupported_edits_count = sum(
        1 for rc in rejected_claims if "unsupported edit" in rc.action_taken.lower()
    )
    superseded_count = len(superseded_items) if superseded_items is not None else sum(
        1 for rc in rejected_claims if "superseded" in rc.action_taken.lower()
    )
    original_ev_count = sum(1 for vc in verified_claims if vc.source == "original")
    reply_ev_count = sum(1 for vc in verified_claims if vc.source == "reply")

    status_msg = "No claims to verify" if total == 0 else None

    return TrustReportSummary(
        total_claims_checked=total,
        verified_claims_count=v_count,
        rejected_claims_count=r_count,
        held_claims_count=held_count,
        unsupported_edits_count=unsupported_edits_count,
        superseded_claims_count=superseded_count,
        original_evidence_count=original_ev_count,
        reply_evidence_count=reply_ev_count,
        verification_rate=rate,
        contradictions_count=contradictions_count,
        status_message=status_msg,
        verified_claims=verified_claims,
        rejected_claims=rejected_claims,
    )
