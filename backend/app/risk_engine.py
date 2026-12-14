"""Scope Risk Radar engine.

Generates transparent, evidence-grounded project risks from detected
contradictions, unclear requirements, and missing critical decisions.
Never fabricates requirements or pretends unverified risks are certain.
"""

from app.schemas import ContradictionItem, RequirementItem, RiskRadarItem, VaguePhraseItem


def build_risk_radar(
    items: list[RequirementItem],
    contradictions: list[ContradictionItem],
    vague_phrases: list[VaguePhraseItem],
) -> list[RiskRadarItem]:
    """Generate prioritized Scope Risk Radar entries from real analysis findings."""
    risks: list[RiskRadarItem] = []

    # 1. Risks directly triggered by active unresolved contradictions (always High)
    for contra in contradictions:
        if getattr(contra, "status", "conflict_detected") == "resolved":
            continue
        risks.append(
            RiskRadarItem(
                id=f"risk-{len(risks) + 1}",
                title=contra.title,
                evidence_or_gap=f'Conflicting statements: "{contra.quote_a}" vs. "{contra.quote_b}"',
                impact=contra.explanation,
                risk_level="High",
                recommended_action=contra.clarifying_question,
                source_quote=contra.quote_a,
                start=contra.start_a,
                end=contra.end_a,
                source=contra.source_a,
            )
        )

    # 2. Risks from Unclear requirements
    for item in items:
        if item.status != "unclear":
            continue
        lower = item.text.lower()
        is_high = any(
            kw in lower
            for kw in (
                "offline",
                "connectivity",
                "unfinalized",
                "ai",
                "predict",
                "sensor",
                "payment",
                "budget",
                "timeline",
            )
        )
        risks.append(
            RiskRadarItem(
                id=f"risk-{len(risks) + 1}",
                title=f"Unresolved ambiguity in {item.category.replace('_', ' ')}",
                evidence_or_gap=(
                    f'Client wrote: "{item.quote}"'
                    if item.quote
                    else item.text
                ),
                impact=item.why_it_matters
                or "Ambiguous scope can cause rework, missed expectations, or schedule slippage.",
                risk_level="High" if is_high else "Medium",
                recommended_action=item.question
                or "Clarify concrete acceptance criteria with the client before build.",
                source_quote=item.quote,
                start=item.start,
                end=item.end,
                source=item.source,
            )
        )

    # 3. Risks from Missing critical categories
    high_impact_missing = {
        "budget",
        "timeline",
        "integrations",
        "success_criteria",
        "technical_requirements",
    }
    for item in items:
        if item.status != "missing":
            continue
        level = "High" if item.category in high_impact_missing else "Medium"
        risks.append(
            RiskRadarItem(
                id=f"risk-{len(risks) + 1}",
                title=f"Missing {item.category.replace('_', ' ')} decision",
                evidence_or_gap=f"Not specified in client request ({item.text}).",
                impact=item.why_it_matters
                or "Proceeding on unapproved assumptions may result in scope disputes.",
                risk_level=level,
                recommended_action=item.question
                or "Confirm this requirement in writing prior to sprint commitment.",
                source_quote=None,
                start=None,
                end=None,
                source=None,
            )
        )

    # 4. Aggregate vague-wording risk if several subjective phrases remain unaddressed
    if len(vague_phrases) >= 2 and not any("vague" in r.title.lower() for r in risks):
        first = vague_phrases[0]
        words_preview = ", ".join(f'"{v.phrase}"' for v in vague_phrases[:4])
        risks.append(
            RiskRadarItem(
                id=f"risk-{len(risks) + 1}",
                title="Multiple subjective terms lack measurable acceptance criteria",
                evidence_or_gap=f"Detected vague wording: {words_preview}.",
                impact="Subjective quality expectations create subjective QA disputes at delivery.",
                risk_level="Low" if len(vague_phrases) <= 2 else "Medium",
                recommended_action="Replace subjective adjectives with measurable targets or reference examples.",
                source_quote=first.phrase,
                start=first.start,
                end=first.end,
                source=first.source,
            )
        )

    # Deduplicate risks by normalized (title, evidence_or_gap)
    deduped: list[RiskRadarItem] = []
    seen_risks: set[tuple[str, str]] = set()
    for r in risks:
        key = (r.title.strip().lower(), r.evidence_or_gap.strip().lower())
        if key in seen_risks:
            continue
        seen_risks.add(key)
        deduped.append(r)

    # Sort High -> Medium -> Low
    rank = {"High": 0, "Medium": 1, "Low": 2}
    deduped.sort(key=lambda r: rank[r.risk_level])
    for idx, r in enumerate(deduped, start=1):
        r.id = f"risk-{idx}"
    return deduped
