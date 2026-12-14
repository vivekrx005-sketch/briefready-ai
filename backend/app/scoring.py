"""Transparent Readiness Scoring, Prioritized Questions, Deliverables & Final Brief builder."""

from app.schemas import (
    ChecklistItem,
    ClientQuestionItem,
    ContradictionItem,
    DeliverableItem,
    FinalBriefDraft,
    REQUIREMENT_CATEGORIES,
    ReadinessBreakdown,
    RequirementItem,
    RiskRadarItem,
    VaguePhraseItem,
)


def build_client_questions(
    items: list[RequirementItem],
    contradictions: list[ContradictionItem],
    vague_phrases: list[VaguePhraseItem],
    checklist: list[ChecklistItem] | None = None,
) -> list[ClientQuestionItem]:
    """Generate deduplicated, prioritized questions (Blocking first, then Can wait)."""
    questions: list[ClientQuestionItem] = []
    seen_q: set[str] = set()

    # Collect explicitly excluded feature terms so we never ask irrelevant how-to questions about out-of-scope items
    excluded_phrases: list[str] = []
    for item in items:
        if getattr(item, "polarity", "required") == "excluded":
            raw_excl = item.text.lower()
            raw_excl = raw_excl.replace("confirmed exclusion (out of scope):", "").strip()
            raw_excl = raw_excl.split("(")[0].strip()
            if raw_excl:
                excluded_phrases.append(raw_excl)

    def _is_question_about_excluded_feature(q_text: str, q_cat: str) -> bool:
        if not excluded_phrases:
            return False
        ql = q_text.lower()
        for ex in excluded_phrases:
            if any(k in ex for k in ("payment", "checkout", "stripe", "razorpay", "paypal")):
                if any(k in ql for k in ("payment", "checkout", "billing")):
                    return True
            if any(k in ex for k in ("login", "auth", "registration", "sign in", "account")):
                if any(k in ql for k in ("login", "auth", "registration", "account", "sign-up")) or "login_authentication" in q_cat:
                    return True
            if "android" in ex and "ios" not in ex:
                if "android" in ql and "ios" not in ql:
                    return True
            if "ios" in ex and "android" not in ex:
                if "ios" in ql and "android" not in ql:
                    return True
            if any(k in ex for k in ("notification", "push alert")):
                if "notification" in ql or "push" in ql or "notifications" in q_cat:
                    return True
        return False

    def add_question(
        question: str,
        priority: str,
        category: str,
        why_it_matters: str,
        related_id: str | None = None,
        suggested_default: str | None = None,
    ) -> None:
        normalized = question.strip().lower()
        if not normalized or normalized in seen_q:
            return
        if category != "contradiction" and _is_question_about_excluded_feature(normalized, category):
            return
        seen_q.add(normalized)
        questions.append(
            ClientQuestionItem(
                id=f"q-{len(questions) + 1}",
                question=question.strip(),
                priority="blocking" if priority == "blocking" else "can_wait",
                category=category,
                why_it_matters=why_it_matters,
                related_requirement_id=related_id,
                suggested_default=suggested_default,
            )
        )

    # 1. Unresolved contradictions are always Blocking
    for c in contradictions:
        if getattr(c, "status", "conflict_detected") == "resolved":
            continue
        add_question(
            question=c.clarifying_question,
            priority="blocking",
            category="contradiction",
            why_it_matters=c.explanation,
        )

    # 2. Questions from project-type-specific checklist gaps/unclear items (highest domain relevance)
    if checklist:
        for chk in checklist:
            if chk.status == "confirmed" or not chk.question:
                continue
            add_question(
                question=chk.question,
                priority=chk.priority,
                category=f"{chk.project_type}:{chk.key}",
                why_it_matters=f"Required by {chk.project_type.title()} checklist ({chk.label}).",
            )

    # 3. Questions from Unclear and Missing requirement items
    for item in items:
        if item.status == "confirmed" or not item.question:
            continue
        add_question(
            question=item.question,
            priority=item.priority or ("blocking" if item.status == "missing" else "can_wait"),
            category=item.category,
            why_it_matters=item.why_it_matters
            or "Clarifying this avoids rework or misaligned assumptions.",
            related_id=item.id,
            suggested_default=item.suggested_default,
        )

    # 4. Extra vague-phrase clarifications that aren't already covered
    for vw in vague_phrases:
        if len(questions) >= 18:
            break
        add_question(
            question=vw.clarifying_question,
            priority="can_wait",
            category="clarity",
            why_it_matters=vw.reason,
        )

    # Sort strictly: blocking first, then can_wait
    questions.sort(key=lambda q: 0 if q.priority == "blocking" else 1)
    for idx, q in enumerate(questions, start=1):
        q.id = f"q-{idx}"
    return questions


def _clean_deliverable_label(text: str) -> str:
    for prefix in (
        "Functional scope: ",
        "Project objective: ",
        "Deliverable scope size: ",
        "Design / format specification: ",
        "Technical / platform specification: ",
        "Offline / poor-connectivity requirement needs sync scope: ",
        "Predictive / AI capability requested without data or accuracy spec: ",
        "Unfinalized decisions mentioned: ",
    ):
        if text.startswith(prefix):
            return text[len(prefix) :].strip()
    return text.strip()


def build_deliverables(items: list[RequirementItem]) -> list[DeliverableItem]:
    """Derive editable deliverables checklist from concrete scope items (excluding raw problem statements)."""
    deliverables: list[DeliverableItem] = []
    seen: set[str] = set()

    for item in items:
        if item.category not in (
            "deliverables",
            "functional_requirements",
            "technical_requirements",
        ):
            continue
        if item.status == "missing":
            continue
        if getattr(item, "polarity", "required") in ("excluded", "optional_future"):
            continue
        if getattr(item, "verification_state", "") in ("rejected", "superseded", "user_approved"):
            continue
        label = _clean_deliverable_label(item.text)
        key = label.lower()
        if not label or key in seen:
            continue
        seen.add(key)
        is_confirmed = item.status == "confirmed"
        deliverables.append(
            DeliverableItem(
                id=f"deliv-{len(deliverables) + 1}",
                label=label,
                status="confirmed" if is_confirmed else "needs_clarification",
                source_quote=item.quote,
                start=item.start,
                end=item.end,
                source=item.source,
                confidence=1.0 if is_confirmed else 0.6,
                verification_note=(
                    "Directly supported by verbatim quote."
                    if is_confirmed
                    else "Mentioned in request, but contains vague or unfinalized scope."
                ),
            )
        )

    if not deliverables:
        deliverables.append(
            DeliverableItem(
                id="deliv-1",
                label="Discovery & scope alignment session (required before development)",
                status="assumed",
                source_quote=None,
                start=None,
                end=None,
                source=None,
                confidence=0.0,
                verification_note="Suggested baseline deliverable; not stated by client.",
            )
        )

    return deliverables


def compute_readiness(
    items: list[RequirementItem],
    contradictions: list[ContradictionItem],
    questions: list[ClientQuestionItem],
    risks: list[RiskRadarItem],
    checklist: list[ChecklistItem] | None = None,
) -> ReadinessBreakdown:
    """Calculate transparent 0–100 readiness score from real extraction & checklist metrics."""
    confirmed = [
        i
        for i in items
        if i.status == "confirmed"
        and getattr(i, "verification_state", "client_verified")
        not in ("rejected", "superseded", "user_approved")
    ]
    unclear = [i for i in items if i.status == "unclear"]
    missing = [i for i in items if i.status == "missing"]
    blocking_q = [q for q in questions if q.priority == "blocking"]

    confirmed_categories = {i.category for i in confirmed if i.category in REQUIREMENT_CATEGORIES}
    unclear_only_categories = {
        i.category for i in unclear if i.category in REQUIREMENT_CATEGORIES
    } - confirmed_categories

    # 50% category coverage + 25% checklist coverage + 25% confirmed item ratio
    if checklist:
        chk_confirmed = sum(1 for c in checklist if c.status == "confirmed")
        chk_unclear = sum(1 for c in checklist if c.status == "unclear")
        chk_total = max(1, len(checklist))
        category_score = (len(confirmed_categories) * 5.0) + (len(unclear_only_categories) * 1.5)
        checklist_score = ((chk_confirmed + 0.35 * chk_unclear) / chk_total) * 25.0
        total_items = max(1, len(items))
        clarity_score = (len(confirmed) / total_items) * 25.0
    else:
        category_score = (len(confirmed_categories) * 6.0) + (len(unclear_only_categories) * 2.0)
        checklist_score = 0.0
        total_items = max(1, len(items))
        clarity_score = (len(confirmed) / total_items) * 40.0

    active_contradictions = [
        c for c in contradictions if getattr(c, "status", "conflict_detected") != "resolved"
    ]
    contradiction_penalty = min(15.0, len(active_contradictions) * 5.0)
    blocking_penalty = min(15.0, max(0, len(blocking_q) - 1) * 2.5)

    raw_score = round(
        category_score + checklist_score + clarity_score - contradiction_penalty - blocking_penalty
    )
    score = max(0, min(100, raw_score))

    missing_critical = [
        i.category.replace("_", " ").title()
        for i in missing
        if i.priority == "blocking" or i.category in ("budget", "timeline", "integrations", "success_criteria")
    ]
    unresolved_ambiguities = [i.text for i in unclear[:6]]

    if checklist:
        chk_confirmed = sum(1 for c in checklist if c.status == "confirmed")
        explanation = (
            f"Score {score}/100 calculated from {len(confirmed)} confirmed items across "
            f"{len(confirmed_categories)}/{len(REQUIREMENT_CATEGORIES)} core categories (+{round(category_score)}), "
            f"{chk_confirmed}/{len(checklist)} project-checklist items confirmed (+{round(checklist_score)}), "
            f"clarity ratio (+{round(clarity_score)}), minus penalties for {len(active_contradictions)} contradiction(s) "
            f"(-{int(contradiction_penalty)}) and {len(blocking_q)} blocking question(s) (-{int(round(blocking_penalty))})."
        )
    else:
        explanation = (
            f"Score {score}/100 calculated from {len(confirmed)} confirmed items across "
            f"{len(confirmed_categories)}/{len(REQUIREMENT_CATEGORIES)} core categories "
            f"(+{round(category_score)} coverage, +{round(clarity_score)} clarity), "
            f"minus penalties for {len(active_contradictions)} contradiction(s) (-{int(contradiction_penalty)}) "
            f"and {len(blocking_q)} blocking question(s) (-{int(round(blocking_penalty))})."
        )

    return ReadinessBreakdown(
        score=score,
        confirmed_count=len(confirmed),
        unclear_count=len(unclear),
        missing_count=len(missing),
        blocking_question_count=len(blocking_q),
        risk_count=len(risks),
        missing_critical=missing_critical,
        unresolved_ambiguities=unresolved_ambiguities,
        explanation=explanation,
    )


def build_final_brief(
    items: list[RequirementItem],
    questions: list[ClientQuestionItem],
    deliverables: list[DeliverableItem],
    project_type: str,
) -> FinalBriefDraft:
    """Assemble the structured brief without disguising assumptions or unsupported edits as client facts."""
    confirmed = [
        i
        for i in items
        if i.status == "confirmed"
        and getattr(i, "verification_state", "client_verified")
        not in ("rejected", "superseded", "user_approved")
    ]
    confirmed_required = [
        i for i in confirmed if getattr(i, "polarity", "required") != "excluded"
    ]
    confirmed_exclusions = [
        i for i in confirmed if getattr(i, "polarity", "required") == "excluded"
    ]
    user_approved_items = [
        i for i in items if getattr(i, "verification_state", "") == "user_approved"
    ]
    unclear = [i for i in items if i.status == "unclear"]
    missing = [i for i in items if i.status == "missing"]

    objectives = [
        f'{i.text} (Quote: "{i.quote}")' if i.quote else i.text
        for i in confirmed_required
        if i.category in ("project_objective", "target_users")
    ]
    overview = (
        objectives[0]
        if objectives
        else f"Draft {project_type} brief generated from client request; core objective requires confirmation."
    )

    confirmed_scope = [
        f'{i.text} — Evidence ({i.source or "original"}): "{i.quote}"' if i.quote else i.text
        for i in confirmed_required
    ]
    exclusion_lines = [
        f'{i.text} — Evidence ({i.source or "original"}): "{i.quote}"' if i.quote else i.text
        for i in confirmed_exclusions
    ]
    unclear_requirements = [
        (
            f'[REJECTED / UNSUPPORTED] {i.text} ({i.rejection_reason})'
            if getattr(i, "verification_state", "") == "rejected" and i.rejection_reason
            else f'{i.text} — Quote: "{i.quote}"'
            if i.quote
            else i.text
        )
        for i in unclear
    ]
    missing_information = [i.text for i in missing]

    technical_constraints = [
        f'{i.text} (Quote: "{i.quote}")' if i.quote else i.text
        for i in items
        if i.category in ("technical_requirements", "constraints", "integrations")
        and i.status != "missing"
        and getattr(i, "verification_state", "") != "rejected"
    ]
    budget_and_timeline = [
        f'[{i.status.upper()}] {i.text}' + (f' (Quote: "{i.quote}")' if i.quote else "")
        for i in items
        if i.category in ("budget", "timeline")
        and getattr(i, "verification_state", "") != "rejected"
    ]
    client_questions = [
        f'[{"BLOCKING" if q.priority == "blocking" else "CAN WAIT"}] {q.question}'
        for q in questions
    ]
    assumptions_requiring_approval = [
        f"Assumption (not confirmed): {i.suggested_default} [for {i.category.replace('_', ' ')}]"
        for i in items
        if i.suggested_default
    ] + [
        f"[USER APPROVED - Not Client Verified] {i.text}" for i in user_approved_items
    ]
    deliverables_checklist = [
        f"[{d.status.replace('_', ' ').upper()}] {d.label}" for d in deliverables
    ]

    return FinalBriefDraft(
        project_overview=overview,
        objectives=objectives or ["Pending client confirmation of primary objective."],
        confirmed_scope=confirmed_scope or ["No scope items have verified supporting quotes yet."],
        confirmed_exclusions=exclusion_lines,
        unclear_requirements=unclear_requirements or ["No unclear statements detected."],
        missing_information=missing_information or ["All 10 core brief categories were addressed."],
        technical_constraints=technical_constraints or ["No confirmed technical constraints stated."],
        budget_and_timeline=budget_and_timeline or ["Budget and timeline not specified."],
        client_questions=client_questions or ["No open questions."],
        assumptions_requiring_approval=assumptions_requiring_approval
        or ["No assumptions required."],
        deliverables_checklist=deliverables_checklist,
    )
