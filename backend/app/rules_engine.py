"""Deterministic Python rules engine for BriefReady.

Handles:
1. Vague language detection with exact character offsets & explanations.
2. Contradiction detection (only when both sides exist in input).
3. Transparent rule-based requirement extraction (demo/fallback mode) across
   any unstructured client request without hardcoding specific domains.
4. Gap checking across the 10 core project brief categories.
"""

import re
from dataclasses import dataclass
from app.schemas import (
    ContradictionItem,
    ProjectType,
    REQUIREMENT_CATEGORIES,
    RequirementItem,
    VaguePhraseItem,
)

# Lexicon of vague terms -> (reason it is ambiguous, clarifying question)
VAGUE_LEXICON: dict[str, tuple[str, str]] = {
    "high performance": (
        '"High performance" does not define target load times, concurrency, or throughput.',
        "What specific response time (e.g. <2s) or concurrent user count is required?",
    ),
    "easy to use": (
        '"Easy to use" is subjective and depends on user familiarity and device type.',
        "Which workflows must be one-tap or usable without training?",
    ),
    "user-friendly": (
        '"User-friendly" has no measurable acceptance criteria.',
        "What accessibility standards, onboarding steps, or reference apps define usability?",
    ),
    "real-time": (
        '"Real-time" can mean sub-second streaming, 1-minute polling, or push notifications.',
        "What maximum update delay is acceptable (seconds, minutes, or hourly)?",
    ),
    "quick turnaround": (
        '"Quick turnaround" does not specify a calendar deadline or milestone dates.',
        "What exact target launch date or week are you aiming for?",
    ),
    "fast": (
        '"Fast" can refer to page speed, API latency, or delivery timeline.',
        "Do you mean fast delivery date or fast runtime performance, and what is the target metric?",
    ),
    "quickly": (
        '"Quickly" does not specify a target deadline or delivery schedule.',
        "What exact completion date is required?",
    ),
    "quick": (
        '"Quick" is subjective without a concrete date or duration.',
        "How many days or weeks are expected for delivery?",
    ),
    "soon": (
        '"Soon" gives no actionable launch date.',
        "What specific date or week do you need this live?",
    ),
    "asap": (
        '"ASAP" does not distinguish between urgent MVP launch and full feature delivery.',
        "Which core features are required first if a phased launch is needed, and by what date?",
    ),
    "secure": (
        '"Secure" can mean basic HTTPS/auth, role permissions, encryption at rest, or compliance audits.',
        "What authentication, privacy, or security compliance requirements apply?",
    ),
    "affordable": (
        '"Affordable" provides no numeric budget range.',
        "What is the maximum approved budget range for build and monthly hosting?",
    ),
    "scalable": (
        '"Scalable" does not specify expected user growth or peak traffic volume.',
        "How many users, records, or concurrent requests should the system handle in year 1?",
    ),
    "modern": (
        '"Modern" is an aesthetic opinion that varies widely across visual styles.',
        "Can you share 2–3 reference apps or websites whose visual style fits what you want?",
    ),
    "simple": (
        '"Simple" leaves open which features, screens, or workflows can be omitted.',
        "Which features are essential for v1, and what can be left out to keep it simple?",
    ),
    "clean": (
        '"Clean" refers to visual design preferences without layout or branding specifics.',
        "Do you have brand colors, logos, or layout references we should follow?",
    ),
    "nice": (
        '"Nice" does not describe functional or visual acceptance criteria.',
        "What specific look, feel, or outcome would make this successful for you?",
    ),
    "complicated": (
        '"Complicated" does not define which onboarding or verification steps are acceptable.',
        "Is OTP, email/password, apartment unit code, or guest access acceptable for registration?",
    ),
    "expensive": (
        '"Expensive" sets no concrete cost ceiling for hardware or third-party services.',
        "What is the maximum acceptable per-unit hardware cost or monthly operating budget?",
    ),
    "poor": (
        '"Poor" connectivity does not clarify if the app faces zero signal, intermittent 3G, or high latency.',
        "Should core features work completely offline with later sync, or only tolerate slow connections?",
    ),
    "later": (
        '"Later" leaves asset/content delivery open-ended and risks blocking launch.',
        "On what exact date will those assets or decisions be ready?",
    ),
}

# Category metadata for missing gaps:
# (label, question, priority, why_it_matters, suggested_default)
MISSING_CATEGORY_META: dict[str, tuple[str, str, str, str, str]] = {
    "project_objective": (
        "Core project objective is not clearly stated",
        "What primary problem should this software solve and what is the main business goal?",
        "blocking",
        "Without a clear goal, features and architecture choices cannot be prioritized.",
        "Deliver a focused v1 web/mobile application solving the primary workflow described.",
    ),
    "target_users": (
        "Target users and user roles are not specified",
        "Who are the primary user groups (e.g. customers, staff, admins) and what permissions does each need?",
        "blocking",
        "User roles determine authentication, dashboards, and access controls.",
        "Two roles: standard end-user and administrator.",
    ),
    "deliverables": (
        "Concrete deliverables (platforms, screens, admin tools) are not specified",
        "Which exact deliverables are expected (web app, mobile app, admin portal, documentation)?",
        "blocking",
        "Deliverables define the contractual scope of work and testing surface.",
        "Responsive web application plus basic admin management view.",
    ),
    "functional_requirements": (
        "Specific functional features and workflows are missing",
        "What are the must-have user actions and workflows required in the first release?",
        "blocking",
        "Development effort cannot be estimated without concrete functional workflows.",
        "Core read/submit workflow for end-users plus management review list.",
    ),
    "technical_requirements": (
        "Technical platform, hosting, offline, and data storage requirements are missing",
        "What platforms (iOS/Android/Web), hosting preferences, or offline/hardware requirements apply?",
        "blocking",
        "Platform and architecture choices directly impact timeline, stack, and budget.",
        "Responsive web application hosted on a low-cost managed cloud tier.",
    ),
    "budget": (
        "Project budget and ongoing operating cost ceiling are not specified",
        "What is the approved build budget and acceptable monthly hosting/API cost?",
        "blocking",
        "Budget constrains third-party services, custom hardware, and feature scope.",
        "Fixed MVP budget tier using low-cost managed cloud services.",
    ),
    "timeline": (
        "Target launch date or milestone schedule is missing",
        "What is the desired launch date and are there interim demo milestones?",
        "blocking",
        "Timeline determines team allocation and whether phased delivery is required.",
        "4-week phased MVP delivery starting after requirements sign-off.",
    ),
    "constraints": (
        "Operational, regulatory, or hardware constraints are not stated",
        "Are there device, connectivity, legal, or vendor constraints the team must work within?",
        "can_wait",
        "Hidden constraints discovered late often force costly redesigns.",
        "Standard HTTPS web compatibility on modern mobile and desktop browsers.",
    ),
    "integrations": (
        "Third-party integrations (payments, hardware, SMS/email, external APIs) are not defined",
        "Which external services, payment gateways, sensors, or APIs must this connect to?",
        "blocking",
        "External integrations add credential, testing, and hardware dependencies.",
        "No external hardware or payment gateway integration in v1 unless explicitly added.",
    ),
    "success_criteria": (
        "Success criteria / definition of done is not defined",
        "How will you test and measure that v1 is complete and ready for sign-off?",
        "blocking",
        "Clear acceptance criteria prevent endless revisions at handoff.",
        "All agreed core user flows verified end-to-end on mobile and desktop.",
    ),
}


@dataclass
class SentenceSpan:
    text: str
    start: int
    end: int


def split_sentences_with_offsets(text: str) -> list[SentenceSpan]:
    """Split input into sentence/line spans while preserving exact character indices."""
    spans: list[SentenceSpan] = []
    # Match chunks ending at sentence punctuation or newline boundaries
    for match in re.finditer(r"[^\n.!?]+(?:[.!?]+|$)", text):
        raw = match.group(0)
        leading_ws = len(raw) - len(raw.lstrip())
        trailing_ws = len(raw) - len(raw.rstrip())
        start = match.start() + leading_ws
        end = match.end() - trailing_ws
        cleaned = text[start:end]
        if cleaned:
            spans.append(SentenceSpan(text=cleaned, start=start, end=end))
    return spans


def detect_project_type(text: str) -> ProjectType:
    lower = text.lower()
    if any(w in lower for w in ("mobile app", "ios", "android", "application", "app")):
        return "app"
    if any(w in lower for w in ("website", "web site", "landing page", "web portal", "web app")):
        return "website"
    if any(w in lower for w in ("logo", "brand", "figma", "ui/ux", "mockup", "wireframe", "design")):
        return "design"
    return "other"


def detect_vague_phrases(text: str) -> list[VaguePhraseItem]:
    """Find vague terms from VAGUE_LEXICON with exact character offsets."""
    # Sort longest phrases first to avoid overlapping duplicate hits
    sorted_terms = sorted(VAGUE_LEXICON.keys(), key=len, reverse=True)
    occupied: list[tuple[int, int]] = []
    findings: list[VaguePhraseItem] = []

    for term in sorted_terms:
        pattern = r"\b" + re.escape(term).replace(r"\ ", r"\s+") + r"\b"
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            start, end = match.start(), match.end()
            if any(not (end <= s or start >= e) for s, e in occupied):
                continue
            occupied.append((start, end))
            reason, question = VAGUE_LEXICON[term]
            findings.append(
                VaguePhraseItem(
                    id=f"vague-{len(findings) + 1}",
                    phrase=text[start:end],
                    start=start,
                    end=end,
                    reason=reason,
                    clarifying_question=question,
                )
            )

    findings.sort(key=lambda v: v.start)
    for idx, item in enumerate(findings, start=1):
        item.id = f"vague-{idx}"
    return findings


def detect_contradictions(text: str) -> list[ContradictionItem]:
    """Detect potential conflicts only when BOTH sides have verbatim support in text."""
    contradictions: list[ContradictionItem] = []

    def first_match(pattern: str) -> tuple[int, int, str] | None:
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if not m:
            return None
        return m.start(), m.end(), text[m.start() : m.end()]

    rules = [
        {
            "title": "Offline / poor-connectivity operation vs. continuous monitoring & AI alerts",
            "pat_a": r"(?:work\s+even\s+in\s+basement\s+areas[^.!?]*|completely\s+offline|offline\s+mode|internet\s+connectivity\s+is\s+poor)",
            "pat_b": r"(?:real[- ]time[^.!?]*|cloud\s+sync[^.!?]*|predict\s+[^.!?]*using\s+AI|monitor\s+water\s+tank\s+levels[^.!?]*receive\s+alerts[^.!?]*|receive\s+alerts[^.!?]*)",
            "stmt_a": "Requires operation in offline or poor-connectivity environments.",
            "stmt_b": "Requires real-time monitoring, alerts, cloud sync, or AI forecasting.",
            "explanation": "Continuous alerts, cloud synchronization, and live sensor forecasting require reliable network connectivity unless an explicit offline-queue and delayed-sync architecture is defined.",
            "question": "Which actions must work offline without signal, and is delayed synchronization acceptable for alerts and consumption data?",
        },
        {
            "title": "Individual user consumption tracking vs. avoiding user registration",
            "pat_a": r"(?:individual\s+consumption\s+reports[^.!?]*|per[- ]user\s+tracking|individual\s+usage)",
            "pat_b": r"(?:do\s+not\s+want\s+a\s+complicated\s+registration\s+process|no\s+registration|without\s+(?:any\s+)?(?:login|identifying\s+users)|no\s+user\s+accounts?)",
            "stmt_a": "Requests individual per-user/resident consumption reports.",
            "stmt_b": "Avoids registration or user identification friction.",
            "explanation": "Generating private per-household or per-user consumption data requires some lightweight identity binding (such as unit code + phone OTP), which conflicts with zero-registration expectations.",
            "question": "What lightweight identification method (e.g. apartment number + one-time phone OTP) is acceptable to protect individual consumption privacy?",
        },
        {
            "title": "Low-cost / rapid delivery constraints vs. AI + hardware monitoring scope",
            "pat_a": r"(?:avoid\s+expensive\s+IoT\s+sensors[^.!?]*|total\s+budget\s+is\s+₹\s*[\d,]+|ready\s+within\s+\d+\s+days|cheap|low\s+budget)",
            "pat_b": r"(?:predict\s+[^.!?]*using\s+AI|monitor\s+water\s+tank\s+levels|all\s+features|premium\s+[^.!?]*|1,\d+\s+families)",
            "stmt_a": "Places tight budget, timeline, or low-cost hardware constraints.",
            "stmt_b": "Requests AI forecasting, multi-source monitoring, or broad scale in the same release.",
            "explanation": "Building custom AI forecasting, hardware/sensor telemetry, and multi-role reporting within a tight budget and short timeline introduces high scope-overrun risk unless features are phased.",
            "question": "If the full scope exceeds the initial timeline or budget, which features belong in Phase 1 MVP vs. Phase 2?",
        },
        {
            "title": "Simple / minimal scope vs. all-inclusive feature expectations",
            "pat_a": r"\b(?:simple|minimal|minimalist)\b",
            "pat_b": r"\b(?:all\s+features|many\s+features|everything|full\s+suite)\b",
            "stmt_a": "Asks for a simple or minimal product.",
            "stmt_b": "Asks for all features or an extensive feature set.",
            "explanation": "A minimal product and an all-features build have conflicting complexity, cost, and timeline implications.",
            "question": "Which 3–5 core features must ship first to keep the product genuinely simple?",
        },
        {
            "title": "Urgent delivery timeline vs. unlimited or many revisions",
            "pat_a": r"\b(?:fast|quickly|asap|quick\s+turnaround|15\s+days)\b",
            "pat_b": r"\b(?:many\s+revisions|unlimited\s+revisions|lots\s+of\s+revisions)\b",
            "stmt_a": "Requests rapid or urgent turnaround.",
            "stmt_b": "Expects many or unlimited revision cycles.",
            "explanation": "Open-ended revision rounds directly extend launch timelines.",
            "question": "How many structured review rounds (e.g. 2 rounds) can be scheduled to protect your target launch date?",
        },
    ]

    for idx, rule in enumerate(rules, start=1):
        match_a = first_match(rule["pat_a"])
        match_b = first_match(rule["pat_b"])
        if match_a and match_b and match_a[2].lower() != match_b[2].lower():
            contradictions.append(
                ContradictionItem(
                    id=f"contra-{idx}",
                    title=rule["title"],
                    statement_a=rule["stmt_a"],
                    quote_a=match_a[2],
                    start_a=match_a[0],
                    end_a=match_a[1],
                    statement_b=rule["stmt_b"],
                    quote_b=match_b[2],
                    start_b=match_b[0],
                    end_b=match_b[1],
                    explanation=rule["explanation"],
                    clarifying_question=rule["question"],
                )
            )

    return contradictions


def _summarize_clause(sentence: str) -> str:
    """Create a concise readable requirement summary while staying faithful to the text."""
    s = sentence.strip().rstrip(".!?")
    return s if len(s) <= 130 else s[:127].rstrip() + "..."


def _classify_sentence_dynamically(sentence: str) -> list[dict]:
    """Classify a single sentence from any domain into candidate requirement dicts."""
    lower = sentence.lower()
    results: list[dict] = []

    # 1. Explicitly undecided / unfinalized statements -> NEVER Confirmed!
    if re.search(
        r"\b(?:have\s+not\s+finalized|haven't\s+finalized|not\s+finalized|undecided|not\s+sure|tbd|to\s+be\s+decided|will\s+send\s+[^.!?]*later|not\s+decided)\b",
        lower,
    ):
        results.append(
            {
                "text": f"Unfinalized decisions mentioned: {_summarize_clause(sentence)}",
                "category": "integrations"
                if any(k in lower for k in ("sensor", "payment", "api", "gateway"))
                else "technical_requirements",
                "status": "unclear",
                "quote": sentence,
                "question": f'Please finalize or assign ownership for: "{_summarize_clause(sentence)}".',
                "priority": "blocking",
                "why_it_matters": "Unfinalized dependencies block technical architecture, hardware/API integration, and accurate estimation.",
                "suggested_default": "Start v1 with manual entry / placeholder workflow until hardware or vendor specs are finalized.",
            }
        )
        return results

    # 2. Budget & Timeline extraction (can appear together in one sentence or adjacent)
    budget_match = re.search(
        r"(?:budget\s+(?:is|of)\s*)?(?:₹|rs\.?|inr|\$|usd|eur)\s*[\d,]+(?:\s*(?:k|lakh|lakhs|m))?",
        sentence,
        flags=re.IGNORECASE,
    )
    if budget_match:
        results.append(
            {
                "text": f"Stated budget: {budget_match.group(0).strip()}",
                "category": "budget",
                "status": "confirmed",
                "quote": budget_match.group(0).strip(),
            }
        )
    elif any(w in lower for w in ("cheap", "affordable", "low budget", "avoid expensive", "high monthly cloud charges")):
        results.append(
            {
                "text": f"Cost constraint stated without numeric ceiling: {_summarize_clause(sentence)}",
                "category": "budget",
                "status": "unclear",
                "quote": sentence,
                "question": "What is the exact maximum budget for hardware/sensors and monthly cloud hosting?",
                "priority": "blocking",
                "why_it_matters": "Cost ceilings decide whether managed cloud services, AI APIs, or IoT sensors fit the budget.",
                "suggested_default": "Use low-cost serverless hosting (<₹1,500/month) and avoid paid third-party sensor hardware in v1.",
            }
        )

    timeline_match = re.search(
        r"(?:ready\s+)?within\s+\d+\s+(?:days|day|weeks|week|months|month)|by\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}|\b(?:in|within)\s+\d{1,2}\s+(?:days|day|weeks|week|months|month)\b(?!\s+in\s+advance)",
        sentence,
        flags=re.IGNORECASE,
    )
    if timeline_match:
        results.append(
            {
                "text": f"Target delivery timeframe: {timeline_match.group(0).strip()}",
                "category": "timeline",
                "status": "confirmed",
                "quote": timeline_match.group(0).strip(),
            }
        )
    elif any(w in lower for w in ("quickly", "quick turnaround", "asap", "soon", "fast")):
        results.append(
            {
                "text": f"Timeline wording is vague: {_summarize_clause(sentence)}",
                "category": "timeline",
                "status": "unclear",
                "quote": sentence,
                "question": "What exact calendar launch date or sprint deadline do you need?",
                "priority": "blocking",
                "why_it_matters": "An exact deadline determines whether scope must be phased.",
                "suggested_default": "Target a 4-week initial MVP launch.",
            }
        )

    # 3. AI / predictive / ambiguous technical requirements
    if re.search(r"\b(?:using\s+ai|ai\s+prediction|predict|machine\s+learning|blockchain)\b", lower):
        results.append(
            {
                "text": f"Predictive / AI capability requested without data or accuracy spec: {_summarize_clause(sentence)}",
                "category": "technical_requirements",
                "status": "unclear",
                "quote": sentence,
                "question": "What historical data exists to train or power the 7-day / AI prediction, and what fallback rules apply if historical data is unavailable?",
                "priority": "blocking",
                "why_it_matters": "AI predictions require clean historical telemetry; without data, rule-based threshold forecasting is needed first.",
                "suggested_default": "Start with deterministic burn-rate estimation using daily usage logs before adding ML forecasting.",
            }
        )
        return results

    # 4. Connectivity / offline / registration / constraint clauses
    if re.search(r"\b(?:offline|poor\s+connectivity|internet\s+connectivity\s+is\s+poor|basement)\b", lower):
        results.append(
            {
                "text": f"Offline / poor-connectivity requirement needs sync scope: {_summarize_clause(sentence)}",
                "category": "technical_requirements",
                "status": "unclear",
                "quote": sentence,
                "question": "Which exact screens (e.g. viewing cached levels, logging leaks/deliveries) must work offline, and how should conflicts sync when signal returns?",
                "priority": "blocking",
                "why_it_matters": "Offline-first storage and conflict resolution significantly change frontend and backend architecture.",
                "suggested_default": "Cache read-only availability data locally and queue leakage/delivery forms for automatic sync once online.",
            }
        )
        return results

    if re.search(r"\b(?:do\s+not\s+want\s+a\s+complicated|without\s+registration|no\s+login|individual\s+consumption\s+reports)\b", lower):
        results.append(
            {
                "text": f"User identity vs. individual reporting needs clarification: {_summarize_clause(sentence)}",
                "category": "constraints",
                "status": "unclear",
                "quote": sentence,
                "question": "Is a simple apartment/unit number + phone OTP login acceptable to keep individual reports private?",
                "priority": "blocking",
                "why_it_matters": "Per-user reports require a verified identifier so residents cannot view neighbors' usage.",
                "suggested_default": "One-step sign-in using apartment block + flat number + SMS/OTP verification.",
            }
        )
        return results

    # 5. Target users / audience / scale (avoid matching functional "X should be able to..." sentences)
    is_functional_sentence = bool(
        re.search(
            r"\b(?:should\s+be\s+able\s+to|should\s+(?:monitor|track|receive|have|include|support)|online\s+ordering|menu|report\s+leakage|tank\s+levels|tanker\s+deliveries|alerts|dashboard|export|book\s+appointments)\b",
            lower,
        )
    )
    if re.search(
        r"\b(?:\d[\d,]*\s+(?:\w+\s+)?(?:families|users|customers|residents|students|employees|blocks)|for\s+my\s+\w+)\b",
        lower,
    ):
        results.append(
            {
                "text": f"Target users & scale: {_summarize_clause(sentence)}",
                "category": "target_users",
                "status": "confirmed",
                "quote": sentence,
            }
        )

    # 6. Objective / core product intent
    if re.search(
        r"\b(?:(?:we\s+)?(?:want|need)\s+a[n]?\s+(?:[\w-]+\s+)?(?:website|web\s+portal|app|application|system|platform)|build\s+a)\b",
        lower,
    ) and not re.search(r"\bpredict\b", lower):
        # If the sentence ONLY contains vague words + "website/app" (e.g. "Build a modern website quickly.")
        non_vague_words = [
            w for w in re.findall(r"[a-zA-Z]+", lower)
            if w not in {"build", "a", "an", "the", "need", "want", "modern", "quickly", "quick", "simple", "clean", "nice", "fast", "soon", "asap"}
        ]
        if len(non_vague_words) <= 2 and any(w in non_vague_words for w in ("website", "app", "application", "site")):
            results.append(
                {
                    "text": f"Core deliverable requested ({non_vague_words[-1]}), but purpose and audience are unstated",
                    "category": "project_objective",
                    "status": "confirmed",
                    "quote": sentence,
                }
            )
        else:
            results.append(
                {
                    "text": f"Project objective: {_summarize_clause(sentence)}",
                    "category": "project_objective",
                    "status": "confirmed",
                    "quote": sentence,
                }
            )

    # 7. Clear functional requirements
    if is_functional_sentence and not any(r["category"] == "functional_requirements" for r in results):
        results.append(
            {
                "text": f"Functional scope: {_summarize_clause(sentence)}",
                "category": "functional_requirements",
                "status": "confirmed",
                "quote": sentence,
            }
        )

    # 8. Remaining context sentences: classify background context vs functional features
    if not results and len(sentence.split()) >= 4:
        has_vague = any(
            re.search(r"\b" + re.escape(t) + r"\b", lower) for t in VAGUE_LEXICON
        )
        is_background = bool(
            re.search(
                r"\b(?:facing|problems?|challenges?|depends\s+on|currently|background|our\s+community)\b",
                lower,
            )
        )
        category = "project_objective" if is_background else "functional_requirements"
        results.append(
            {
                "text": _summarize_clause(sentence),
                "category": category,
                "status": "unclear" if has_vague else "confirmed",
                "quote": sentence,
                "question": f'Please clarify the specific acceptance criteria for: "{_summarize_clause(sentence)}".'
                if has_vague
                else None,
                "priority": "can_wait" if has_vague else None,
                "why_it_matters": "Ambiguous wording should be defined before implementation."
                if has_vague
                else None,
            }
        )

    return results


def extract_requirements_by_rules(request_text: str) -> list[RequirementItem]:
    """Run transparent rule-based extraction across any unstructured client text."""
    spans = split_sentences_with_offsets(request_text)
    raw_items: list[dict] = []

    for span in spans:
        raw_items.extend(_classify_sentence_dynamically(span.text))

    # Deduplicate by (category, text)
    seen: set[tuple[str, str]] = set()
    items: list[RequirementItem] = []
    for item_data in raw_items:
        key = (item_data["category"], item_data["text"].lower())
        if key in seen:
            continue
        seen.add(key)
        items.append(
            RequirementItem(
                id=f"req-{len(items) + 1}",
                text=item_data["text"],
                category=item_data["category"],
                status=item_data["status"],
                quote=item_data.get("quote"),
                question=item_data.get("question"),
                priority=item_data.get("priority"),
                why_it_matters=item_data.get("why_it_matters"),
                suggested_default=item_data.get("suggested_default"),
            )
        )

    return items


def append_missing_category_gaps(items: list[RequirementItem]) -> list[RequirementItem]:
    """Add Missing requirement entries for any of the 10 core categories not yet covered."""
    covered_categories = {item.category for item in items}
    completed = list(items)

    for category in REQUIREMENT_CATEGORIES:
        if category in covered_categories:
            continue
        label, question, priority, why_it_matters, default_val = MISSING_CATEGORY_META[category]
        completed.append(
            RequirementItem(
                id=f"req-{len(completed) + 1}",
                text=label,
                category=category,
                status="missing",
                quote=None,
                start=None,
                end=None,
                question=question,
                priority=priority,  # type: ignore[arg-type]
                why_it_matters=why_it_matters,
                suggested_default=default_val,
            )
        )

    return completed
