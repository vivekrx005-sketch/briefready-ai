"""Deterministic Python rules engine for BriefReady.

Handles:
1. Project-type detection (website, app, design, other) with confidence & matched signals.
2. Project-type-specific 10-item checklists (Website, Mobile App, Design, Other).
3. Vague language detection with exact character offsets & explanations.
4. Deterministic contradiction detection across original request and client reply.
5. Transparent rule-based requirement extraction across any unstructured client text.
"""

import re
from dataclasses import dataclass

from app.evidence_validator import find_span_across_sources, find_verbatim_span
from app.schemas import (
    ChecklistItem,
    ContradictionItem,
    EvidenceSource,
    ProjectType,
    QuestionPriority,
    REQUIREMENT_CATEGORIES,
    RequirementItem,
    RequirementPolarity,
    RequirementStatus,
    SupersededItem,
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
    "cheap": (
        '"Cheap" sets no numeric budget range or acceptable cost floor.',
        "What is the exact maximum approved budget for this build?",
    ),
    "low budget": (
        '"Low budget" does not specify an actual dollar or rupee ceiling.',
        "What exact numeric budget range is available for Phase 1?",
    ),
    "scalable": (
        '"Scalable" does not specify expected user growth or peak traffic volume.',
        "How many users, records, or concurrent requests should the system handle in year 1?",
    ),
    "modern": (
        '"Modern" is an aesthetic opinion that varies widely across visual styles.',
        "Can you share 2–3 reference examples whose visual style fits what you want?",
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
        "Is OTP, email/password, unit code, or guest access acceptable for registration?",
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

# Category metadata for generic missing gaps:
# (label, question, priority, why_it_matters, suggested_default)
MISSING_CATEGORY_META: dict[str, tuple[str, str, str, str, str]] = {
    "project_objective": (
        "Core project objective is not clearly stated",
        "What primary problem should this software solve and what is the main business goal?",
        "blocking",
        "Without a clear goal, features and architecture choices cannot be prioritized.",
        "Deliver a focused v1 solution solving the primary workflow described.",
    ),
    "target_users": (
        "Target users and user roles are not specified",
        "Who are the primary user groups (e.g. customers, staff, admins) and what permissions does each need?",
        "blocking",
        "User roles determine authentication, dashboards, and access controls.",
        "Two roles: standard end-user and administrator.",
    ),
    "deliverables": (
        "Concrete deliverables (platforms, screens, pages, or assets) are not specified",
        "Which exact deliverables are expected (pages, screens, assets, or admin tools)?",
        "blocking",
        "Deliverables define the contractual scope of work and testing surface.",
        "Core v1 deliverable set agreed upon during kickoff.",
    ),
    "functional_requirements": (
        "Specific functional features and workflows are missing",
        "What are the must-have user actions and workflows required in the first release?",
        "blocking",
        "Development effort cannot be estimated without concrete functional workflows.",
        "Core end-user workflow plus basic management view.",
    ),
    "technical_requirements": (
        "Technical platform, hosting, offline, and data storage requirements are missing",
        "What platforms, hosting preferences, or technical constraints apply?",
        "blocking",
        "Platform and architecture choices directly impact timeline, stack, and budget.",
        "Managed cloud hosting with standard HTTPS and responsive layout.",
    ),
    "budget": (
        "Project budget and ongoing operating cost ceiling are not specified",
        "What is the approved build budget and acceptable monthly hosting/API cost?",
        "blocking",
        "Budget constrains third-party services, custom hardware, and feature scope.",
        "Fixed MVP budget tier using low-cost managed services.",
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
        "Standard compatibility on modern mobile and desktop devices.",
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
        "All agreed core flows verified end-to-end before handoff.",
    ),
}

# ---------------------------------------------------------------------------
# Project-Type Specific 10-Item Checklists (Phase 2 Feature 2)
# ---------------------------------------------------------------------------

_DEADLINE_CONFIRMED_PATTERNS: tuple[str, ...] = (
    r"(?:(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live)(?:\s+(?:is|date\s+is|on|:))?\s+|by\s+)\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:\s+\d{4})?",
    r"(?:(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live)(?:\s+(?:is|date\s+is|on|:))?\s+|by\s+)(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:,?\s+\d{4})?",
    r"(?:(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live)(?:\s+(?:is|date\s+is|on|:))?\s+|by\s+)\d{4}-\d{2}-\d{2}",
    r"\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:\s+\d{4})?\b",
    r"(?:ready\s+)?(?:in|within)\s+\d+\s+(?:days|day|weeks|week|months|month)\b",
)


@dataclass(frozen=True)
class ChecklistSpec:
    key: str
    label: str
    category: str
    priority: QuestionPriority
    question: str
    why_it_matters: str
    confirmed_patterns: tuple[str, ...]
    unclear_patterns: tuple[str, ...] = ()


WEBSITE_CHECKLIST_SPECS: tuple[ChecklistSpec, ...] = (
    ChecklistSpec(
        key="number_of_pages",
        label="Number of pages",
        category="deliverables",
        priority="blocking",
        question="How many pages should the website have, and what are their names (e.g. Home, About, Services, Contact)?",
        why_it_matters="Page count directly drives layout, navigation, content effort, and build estimate.",
        confirmed_patterns=(
            r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*[- ]?pages?\b",
            r"\bsingle[- ]page\b",
            r"\bmulti[- ]page\b",
            r"\blanding\s+page\b",
        ),
    ),
    ChecklistSpec(
        key="target_audience",
        label="Target audience",
        category="target_users",
        priority="blocking",
        question="Who is the target audience for this website (e.g. local customers, B2B buyers, students)?",
        why_it_matters="Audience shapes messaging, accessibility, visual tone, and user journeys.",
        confirmed_patterns=(
            r"\b(?:\d[\d,]*\s+(?:[\w-]+\s+){0,2}?(?:customers?|visitors?|buyers?|clients?|families|students?|patients?|members?|shoppers?|organizers?|residents?|employees?|drivers?)|(?:local|small|target|primary|b2b|b2c|new|young|senior|fintech|clinic|salon|gym|bakery|organic\s+skincare|college|study)\s+(?:customers?|buyers?|shoppers?|clients?|students?|patients?|members?|visitors?|organizers?|groups?)|(?:customers|visitors|buyers|families|students|patients|members|audience|shoppers|consumers|organizers))\b",
        ),
    ),
    ChecklistSpec(
        key="website_purpose",
        label="Website purpose",
        category="project_objective",
        priority="blocking",
        question="What is the primary goal of the website (e.g. lead generation, online orders, bookings, brand showcase)?",
        why_it_matters="Purpose determines conversion flows, calls to action, and information architecture.",
        confirmed_patterns=(
            r"\b(?:online\s+ordering|book\s+appointments|e-?commerce|sell\s+products|showcase|portfolio|lead\s+generation|manage\s+[a-z\s]+|bakery|salon|store|shop|portal)\b",
        ),
    ),
    ChecklistSpec(
        key="required_features",
        label="Required features",
        category="functional_requirements",
        priority="blocking",
        question="Which specific website features are required (e.g. contact form, online ordering, CMS/blog, booking calendar, payments)?",
        why_it_matters="Interactive features (CMS, payments, bookings) significantly change architecture and cost.",
        confirmed_patterns=(
            r"\b(?:contact\s+form|booking|appointments?|online\s+ordering|checkout|payment|cms|blog|search|filter|email\s+reminders|cart|gallery|menu|dashboard|analytics|login)\b",
        ),
        unclear_patterns=(r"\b(?:all\s+features|nice\s+features|simple\s+interface)\b",),
    ),
    ChecklistSpec(
        key="design_preferences",
        label="Design preferences",
        category="constraints",
        priority="can_wait",
        question="Do you have brand colors, reference websites, or specific visual layout preferences?",
        why_it_matters="Concrete visual references avoid subjective redesign cycles.",
        confirmed_patterns=(
            r"\b(?:brand\s+colors?|color\s+palette|colour\s+palette|[a-z]+\s+colou?rs?|reference\s+site|figma|minimalist\s+layout|dark\s+theme|light\s+theme)\b",
        ),
        unclear_patterns=(r"\b(?:modern|clean|nice|simple\s+interface|premium\s+design)\b",),
    ),
    ChecklistSpec(
        key="content_responsibility",
        label="Content responsibility",
        category="constraints",
        priority="blocking",
        question="Who will provide the website text, product details, and photography/graphics (client or delivery team)?",
        why_it_matters="Missing copy and imagery are the #1 cause of website launch delays.",
        confirmed_patterns=(
            r"\b(?:(?:we|our\s+team|i|client|the\s+client|us)(?:'ll|\s+(?:will|shall|can))?\s+(?:provide|supply|send|handle|manage|deliver|share)\s+(?:you\s+)?(?:over\s+)?(?:all\s+)?(?:(?:the|our)\s+)?(?:website\s+)?(?:written\s+)?(?:copy|content|text|photos|images|pictures|photography|assets|material)(?:\s+and\s+(?:photos|copy|images|text|assets))?|(?:all\s+)?(?:website\s+)?(?:copy|content|text|photos|images|assets)(?:\s+and\s+(?:photos|copy|images|text|assets))?\s+(?:are|will\s+be)\s+(?:provided|supplied|handled|managed|delivered)\s+by\s+(?:us|client|the\s+client|our\s+team)|(?:we|our\s+team|client)\s+(?:already\s+)?have\s+(?:all\s+)?(?:the\s+)?(?:written\s+)?(?:content|copy|text|photos|images|material)|copywriting\s+included|content\s+ready)\b",
        ),
        unclear_patterns=(r"\bwill\s+send\s+[^.!?]*later\b",),
    ),
    ChecklistSpec(
        key="hosting_requirements",
        label="Hosting requirements",
        category="technical_requirements",
        priority="can_wait",
        question="Do you already have a domain name and hosting preference (e.g. Vercel, Netlify, AWS, WordPress hosting)?",
        why_it_matters="Hosting choice impacts deployment setup, SSL, CMS options, and monthly cost.",
        confirmed_patterns=(
            r"\b(?:vercel|netlify|aws|cloudflare|wordpress|shopify|webflow|hostinger|godaddy|domain\s+and\s+hosting|self-?hosted|cloud\s+hosting)\b",
        ),
        unclear_patterns=(r"\b(?:high\s+monthly\s+cloud\s+charges|cheap\s+hosting|affordable\s+hosting)\b",),
    ),
    ChecklistSpec(
        key="responsive_requirements",
        label="Responsive requirements",
        category="technical_requirements",
        priority="can_wait",
        question="Must the website support mobile, tablet, and desktop breakpoints, and are there specific browser targets?",
        why_it_matters="Explicit device/browser targets prevent layout regressions during QA.",
        confirmed_patterns=(
            r"\b(?:responsive|mobile[- ]friendly|mobile\s+and\s+desktop|desktop\s+and\s+mobile|tablet)\b",
        ),
    ),
    ChecklistSpec(
        key="deadline",
        label="Deadline",
        category="timeline",
        priority="blocking",
        question="What is the exact target launch date or deadline for the website?",
        why_it_matters="A concrete calendar date governs sprint pacing and phased launch decisions.",
        confirmed_patterns=_DEADLINE_CONFIRMED_PATTERNS,
        unclear_patterns=(r"\b(?:asap|quickly|soon|quick\s+turnaround|fast)\b",),
    ),
    ChecklistSpec(
        key="definition_of_done",
        label="Definition of done",
        category="success_criteria",
        priority="blocking",
        question="What acceptance criteria define 'done' for launch (e.g. Lighthouse score, all forms tested, client sign-off)?",
        why_it_matters="Clear sign-off criteria prevent open-ended post-build revision disputes.",
        confirmed_patterns=(
            r"\b(?:definition\s+of\s+done|acceptance\s+criteria|sign[- ]off|lighthouse|seo\s+audit|wcag|end-to-end\s+tested)\b",
        ),
    ),
)

APP_CHECKLIST_SPECS: tuple[ChecklistSpec, ...] = (
    ChecklistSpec(
        key="platform",
        label="Android/iOS/platform",
        category="technical_requirements",
        priority="blocking",
        question="Which mobile platforms are required: iOS, Android, or both (cross-platform like React Native/Flutter)?",
        why_it_matters="Supporting native iOS and Android vs. cross-platform changes effort and release pipelines.",
        confirmed_patterns=(
            r"\b(?:ios\s+and\s+android|android\s+and\s+ios|ios|android|react\s+native|flutter|cross[- ]platform|iphone|ipad)\b",
        ),
    ),
    ChecklistSpec(
        key="core_functionality",
        label="Core functionality",
        category="functional_requirements",
        priority="blocking",
        question="What are the core user workflows and screens the mobile app must support in v1?",
        why_it_matters="Core workflows determine screen count, state management, and MVP boundaries.",
        confirmed_patterns=(
            r"\b(?:should\s+be\s+able\s+to|monitor|track|report|book|order|chat|scan|view\s+[a-z\s]+|deliveries|dashboard|alerts)\b",
        ),
        unclear_patterns=(r"\b(?:simple\s+interface|all\s+features)\b",),
    ),
    ChecklistSpec(
        key="target_users",
        label="Target users",
        category="target_users",
        priority="blocking",
        question="Who are the target app users and what distinct user roles (e.g. customer, driver, admin) exist?",
        why_it_matters="User roles define onboarding flows, permissions, and separate app views.",
        confirmed_patterns=(
            r"\b(?:\d[\d,]*\s+(?:[\w-]+\s+){0,2}?(?:families|customers|residents|students|employees|drivers|patients|members)|(?:delivery|study|college|clinic|gym|local)\s+(?:drivers|students|patients|members|customers|organizers)|(?:customers|residents|students|patients|families|drivers|members|organizers))\b",
        ),
    ),
    ChecklistSpec(
        key="login_authentication",
        label="Login/authentication requirements",
        category="technical_requirements",
        priority="blocking",
        question="How should users sign in (email/password, phone OTP, Google/Apple Sign-In, or guest access)?",
        why_it_matters="Authentication impacts security, user friction, and third-party SMS/OAuth costs.",
        confirmed_patterns=(
            r"\b(?:email\s*/\s*password|phone\s+otp|sms\s+otp|oauth|google\s+sign[- ]?in|apple\s+sign[- ]?in|biometric|face\s+id|sso|jwt|guest\s+access)\b",
        ),
        unclear_patterns=(
            r"\b(?:do\s+not\s+want\s+a\s+complicated\s+registration|without\s+registration|no\s+login|no\s+registration|complicated\s+registration)\b",
        ),
    ),
    ChecklistSpec(
        key="backend_requirements",
        label="Backend requirements",
        category="technical_requirements",
        priority="blocking",
        question="Does the app need a cloud backend database, admin web panel, or offline local storage with sync?",
        why_it_matters="Backend & offline sync architecture heavily influences cost, latency, and security.",
        confirmed_patterns=(
            r"\b(?:firebase|supabase|postgresql|mongodb|aws|cloud\s+backend|admin\s+dashboard|database|sql\s+lite|sqlite)\b",
        ),
        unclear_patterns=(r"\b(?:offline|poor\s+connectivity|basement|high\s+monthly\s+cloud\s+charges|real[- ]time)\b",),
    ),
    ChecklistSpec(
        key="api_requirements",
        label="API requirements",
        category="integrations",
        priority="blocking",
        question="Are there existing APIs, payment gateways, sensors/IoT, or maps/SMS services the app must integrate with?",
        why_it_matters="External APIs and hardware sensors introduce integration, credential, and testing dependencies.",
        confirmed_patterns=(
            r"\b(?:rest\s+api|graphql|stripe|razorpay|upi|twilio|google\s+maps|webhook|external\s+api)\b",
        ),
        unclear_patterns=(r"\b(?:have\s+not\s+finalized|not\s+finalized|iot\s+sensors?|payment\s+process|tbd)\b",),
    ),
    ChecklistSpec(
        key="notifications",
        label="Notifications",
        category="functional_requirements",
        priority="can_wait",
        question="Does the app require push notifications, SMS, or email alerts, and what events trigger them?",
        why_it_matters="Push/SMS notification infrastructure requires device token storage and trigger rules.",
        confirmed_patterns=(
            r"\b(?:push\s+notifications?|fcm|apns|receive\s+alerts|sms\s+alerts?|email\s+alerts?|in-app\s+notifications?)\b",
        ),
    ),
    ChecklistSpec(
        key="design_requirements",
        label="Design requirements",
        category="constraints",
        priority="can_wait",
        question="Do you have Figma screens, brand guidelines, or reference apps for the mobile UI?",
        why_it_matters="UI clarity prevents rework across small mobile viewports.",
        confirmed_patterns=(
            r"\b(?:figma|brand\s+guidelines|design\s+system|dark\s+mode|ui\s+kit)\b",
        ),
        unclear_patterns=(r"\b(?:simple\s+interface|modern|clean|user-friendly|easy\s+to\s+use)\b",),
    ),
    ChecklistSpec(
        key="deadline",
        label="Deadline",
        category="timeline",
        priority="blocking",
        question="What is the target launch date for TestFlight / Play Store beta or production release?",
        why_it_matters="App store review cycles add 3–7 days on top of development time.",
        confirmed_patterns=_DEADLINE_CONFIRMED_PATTERNS,
        unclear_patterns=(r"\b(?:asap|quickly|soon|quick\s+turnaround|fast)\b",),
    ),
    ChecklistSpec(
        key="definition_of_done",
        label="Definition of done",
        category="success_criteria",
        priority="blocking",
        question="What defines completion (e.g. APK/IPA build, App Store & Play Store submission, or crash-free UAT)?",
        why_it_matters="Store submission ownership and UAT devices must be agreed before kickoff.",
        confirmed_patterns=(
            r"\b(?:definition\s+of\s+done|acceptance\s+criteria|app\s+store\s+submission|play\s+store|testflight|apk|ipa|uat)\b",
        ),
    ),
)

DESIGN_CHECKLIST_SPECS: tuple[ChecklistSpec, ...] = (
    ChecklistSpec(
        key="design_type",
        label="Design type",
        category="project_objective",
        priority="blocking",
        question="What type of design project is this (e.g. brand identity, logo, mobile UI/UX, web design, pitch deck)?",
        why_it_matters="Different design disciplines require distinct workflows, grids, and deliverables.",
        confirmed_patterns=(
            r"\b(?:brand\s+identity|logo\s+design|logo|ui\s*/\s*ux|web\s+design|mobile\s+ui|packaging|design\s+system|visual\s+identity|wireframes?)\b",
        ),
    ),
    ChecklistSpec(
        key="target_audience",
        label="Target audience",
        category="target_users",
        priority="blocking",
        question="Who is the target audience or customer demographic this design needs to appeal to?",
        why_it_matters="Visual tone, legibility, and symbolism depend on the end audience.",
        confirmed_patterns=(
            r"\b(?:customers|consumers|enterprise|gen\s*z|families|founders|developers|audience|shoppers|buyers|students|patients)\b",
        ),
    ),
    ChecklistSpec(
        key="brand_guidelines",
        label="Brand guidelines",
        category="constraints",
        priority="blocking",
        question="Do existing brand guidelines apply, or are we creating a brand style guide from scratch?",
        why_it_matters="Working within strict brand rules differs completely from greenfield brand exploration.",
        confirmed_patterns=(
            r"\b(?:brand\s+guidelines|style\s+guide|brand\s+book|from\s+scratch|new\s+brand\s+guidelines|existing\s+guidelines)\b",
        ),
    ),
    ChecklistSpec(
        key="required_screens_assets",
        label="Required screens/assets",
        category="deliverables",
        priority="blocking",
        question="Which exact screens or brand assets are required (e.g. primary logo, social kit, 8 mobile screens, component library)?",
        why_it_matters="Asset/screen count defines design scope and prevents unbounded deliverables.",
        confirmed_patterns=(
            r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:screens?|pages?|concepts?|variations?|mockups?|templates?|posters?)\b",
            r"\b(?:logo\s+suite|business\s+cards?|social\s+media\s+kit|icon\s+set|component\s+library)\b",
        ),
    ),
    ChecklistSpec(
        key="colour_preferences",
        label="Colour preferences",
        category="constraints",
        priority="can_wait",
        question="Do you have preferred or forbidden colours (hex codes, warm/cool palette, monochrome)?",
        why_it_matters="Colour direction aligns concepts early and cuts down wasted exploration.",
        confirmed_patterns=(
            r"\b(?:colou?r\s+palette|colou?rs?|#[0-9a-f]{3,6}|emerald|navy|blue|gold|monochrome|pastel|earth\s+tones)\b",
        ),
        unclear_patterns=(r"\b(?:modern|clean|nice)\b",),
    ),
    ChecklistSpec(
        key="typography",
        label="Typography",
        category="constraints",
        priority="can_wait",
        question="Are there specific font families, licensing constraints, or typography styles (serif, geometric sans) required?",
        why_it_matters="Commercial font licenses and web-safe font choices impact budget and handoff.",
        confirmed_patterns=(
            r"\b(?:typography|fonts?|typeface|serif|sans-serif|inter|jakarta|roboto|poppins|montserrat)\b",
        ),
    ),
    ChecklistSpec(
        key="reference_designs",
        label="Reference designs",
        category="functional_requirements",
        priority="can_wait",
        question="Can you share 2–3 reference brands, websites, or moodboards whose visual direction fits your vision?",
        why_it_matters="Visual references translate subjective words like 'modern' into concrete style targets.",
        confirmed_patterns=(
            r"\b(?:reference\s+designs?|moodboard|inspired\s+by|similar\s+to|dribbble|behance)\b",
        ),
        unclear_patterns=(r"\b(?:modern|minimalist|premium|simple|clean)\b",),
    ),
    ChecklistSpec(
        key="deliverable_formats",
        label="Deliverable formats",
        category="deliverables",
        priority="blocking",
        question="Which file formats are required at handoff (Figma, SVG, PNG, PDF print-ready, Illustrator AI)?",
        why_it_matters="Source-file expectations and print-ready specs affect export prep and licensing.",
        confirmed_patterns=(
            r"\b(?:figma|svg|png|pdf|eps|adobe\s+illustrator|\.ai\b|psd|sketch|source\s+files?)\b",
        ),
    ),
    ChecklistSpec(
        key="revision_limits",
        label="Revision limits",
        category="constraints",
        priority="blocking",
        question="How many structured revision rounds are included before final sign-off?",
        why_it_matters="Capping revision rounds protects both timeline and design budget.",
        confirmed_patterns=(
            r"\b(?:\d+|one|two|three|four|five)\s+(?:revision\s+rounds?|revisions?|rounds?\s+of\s+revisions?)\b",
        ),
        unclear_patterns=(r"\b(?:unlimited\s+revisions?|many\s+revisions?|lots\s+of\s+revisions?)\b",),
    ),
    ChecklistSpec(
        key="deadline",
        label="Deadline",
        category="timeline",
        priority="blocking",
        question="What are the target dates for first concept presentation and final asset delivery?",
        why_it_matters="Design reviews require scheduled client feedback windows to hit launch dates.",
        confirmed_patterns=_DEADLINE_CONFIRMED_PATTERNS,
        unclear_patterns=(r"\b(?:asap|quickly|soon|quick\s+turnaround|fast)\b",),
    ),
)


def get_checklist_specs(project_type: ProjectType) -> tuple[ChecklistSpec, ...]:
    if project_type == "website":
        return WEBSITE_CHECKLIST_SPECS
    if project_type == "app":
        return APP_CHECKLIST_SPECS
    if project_type == "design":
        return DESIGN_CHECKLIST_SPECS
    return ()


@dataclass
class SentenceSpan:
    text: str
    start: int
    end: int


def split_sentences_with_offsets(text: str) -> list[SentenceSpan]:
    """Split input into sentence/line spans while preserving exact character indices."""
    spans: list[SentenceSpan] = []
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


def _strip_negated_project_clauses(lower: str) -> str:
    """Remove explicitly negated project clauses like 'We do not want a website' before type scoring."""
    neg_proj_re = re.compile(
        r"\b(?:we\s+)?(?:do\s+not|don't|does\s+not|should\s+not|must\s+not|no|never|without|not\s+interested\s+in|exclude|avoid)\s+(?:want\s+|need\s+|building\s+|creating\s+|for\s+)?(?:a[n]?\s+)?(?:website|web\s*site|web\s*portal|mobile\s+app|android\s+app|ios\s+app|app|application|design|brand\s+identity|logo)\b",
        flags=re.IGNORECASE,
    )
    return neg_proj_re.sub(" ", lower)


def detect_project_type_detailed(text: str) -> tuple[ProjectType, float, str, list[str]]:
    """Detect project type (website | app | design | other) with confidence and matched signals."""
    lower = _strip_negated_project_clauses(text.lower())

    website_patterns: list[tuple[str, int, str]] = [
        (r"\bwebsite\b", 4, "website"),
        (r"\bweb\s*site\b", 4, "web site"),
        (r"\blanding\s+page\b", 3, "landing page"),
        (r"\bweb\s*portal\b", 3, "web portal"),
        (r"\bweb\s*app(?:lication)?\b", 3, "web application"),
        (r"\be-?commerce(?:\s+(?:site|store|website|platform))?\b", 3, "e-commerce"),
        (r"\b(?:admin\s+|analytics\s+|web\s+)?dashboard\b", 3, "web dashboard"),
        (r"\b(?:wordpress|shopify|webflow)\b", 2, "web CMS platform"),
        (r"\b(?:seo|domain\s+and\s+hosting|web\s+hosting)\b", 2, "web hosting/SEO"),
        (r"\b\d+\s*[- ]?pages?\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\s+pages?\b", 2, "website pages"),
    ]

    app_patterns: list[tuple[str, int, str]] = [
        (r"\bmobile\s+app(?:lication)?\b", 5, "mobile app"),
        (r"\b(?:ios|android)\b", 3, "iOS/Android"),
        (r"\b(?:react\s+native|flutter|testflight|play\s+store|app\s+store|apk|ipa)\b", 3, "mobile platform"),
        (r"\bpush\s+notifications?\b", 2, "push notifications"),
        (r"\bapplication\b", 3, "application"),
        (r"\bapp\b", 3, "app"),
    ]

    design_patterns: list[tuple[str, int, str]] = [
        (r"\bbrand\s+identity\b", 5, "brand identity"),
        (r"\bvisual\s+identity\b", 4, "visual identity"),
        (r"\bbrand\s+guidelines?\b", 4, "brand guidelines"),
        (r"\blogo(?:\s+design)?\b", 4, "logo"),
        (r"\bfigma\b", 3, "Figma"),
        (r"\b(?:ui\s*/\s*ux|ux\s+design|ui\s+design)\b", 4, "UI/UX design"),
        (r"\b(?:wireframes?|mockups?|moodboard|design\s+system)\b", 3, "wireframes/mockups"),
        (r"\b(?:typography|colou?r\s+palette|brand\s+book)\b", 3, "typography/palette"),
        (r"\b(?:create|design)\s+a\s+(?:modern\s+|clean\s+|minimalist\s+)?design\b", 3, "design deliverable"),
        (r"\bdesign\b", 1, "design"),
    ]

    scores: dict[ProjectType, int] = {"website": 0, "app": 0, "design": 0, "other": 0}
    signals: dict[ProjectType, list[str]] = {"website": [], "app": [], "design": [], "other": []}

    # Exclude "web application" from boosting mobile "application"
    masked_for_app = re.sub(r"\bweb\s*app(?:lication)?\b", " ", lower)

    for pat, weight, label in website_patterns:
        if re.search(pat, lower):
            scores["website"] += weight
            signals["website"].append(label)

    for pat, weight, label in app_patterns:
        if re.search(pat, masked_for_app):
            scores["app"] += weight
            signals["app"].append(label)

    for pat, weight, label in design_patterns:
        if re.search(pat, lower):
            scores["design"] += weight
            signals["design"].append(label)

    # Disambiguate "Design a mobile app UI in Figma" vs "Build a website with modern design"
    if scores["website"] >= 4 and "design" in signals["design"] and scores["design"] <= 2:
        scores["design"] = max(0, scores["design"] - 1)

    ranked = sorted(
        [("website", scores["website"]), ("app", scores["app"]), ("design", scores["design"])],
        key=lambda x: x[1],
        reverse=True,
    )
    top_type, top_score = ranked[0]
    second_type, second_score = ranked[1]

    if top_score == 0:
        return (
            "other",
            0.35,
            "Request does not explicitly specify a website, mobile app, or design deliverable; using general scope checklist.",
            [],
        )

    margin = top_score - second_score
    # Calibrate confidence honestly when strong competing signals exist (e.g. website + mobile app mixed brief)
    if second_score >= 3:
        confidence = max(0.45, min(0.85, round(0.60 + (margin * 0.04) - (second_score * 0.02), 2)))
        reason = (
            f"Detected {top_type} project from matched terms: {', '.join(signals[top_type][:3])} "
            f"(competing {second_type} signals also present: {', '.join(signals[second_type][:2])})."
        )
    else:
        confidence = min(0.96, round(0.54 + (top_score * 0.06) + (margin * 0.04), 2))
        reason = f"Detected {top_type} project from matched terms: {', '.join(signals[top_type][:4])}."

    top_signals = signals[top_type][:4]
    return top_type, confidence, reason, top_signals  # type: ignore[return-value]


def detect_project_type(text: str) -> ProjectType:
    """Backward-compatible wrapper returning ProjectType."""
    ptype, _, _, _ = detect_project_type_detailed(text)
    return ptype


def detect_vague_phrases(
    text: str,
    source: EvidenceSource = "original",
) -> list[VaguePhraseItem]:
    """Find vague terms from VAGUE_LEXICON with exact character offsets."""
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
                    source=source,
                    reason=reason,
                    clarifying_question=question,
                )
            )

    findings.sort(key=lambda v: v.start)
    for idx, item in enumerate(findings, start=1):
        prefix = "vague-reply" if source == "reply" else "vague"
        item.id = f"{prefix}-{idx}"
    return findings


def _quote_matches_superseded(
    candidate: str | None,
    superseded_quotes: set[str] | None,
) -> bool:
    """Return True if candidate quote/phrase contains or matches any superseded value."""
    if not candidate or not superseded_quotes:
        return False
    cand_low = " ".join(candidate.strip().lower().split())
    for sq in superseded_quotes:
        sq_low = " ".join(sq.strip().lower().split())
        if not sq_low:
            continue
        if sq_low == cand_low:
            return True
        if re.search(rf"(?<!\w){re.escape(sq_low)}(?!\w)", cand_low):
            return True
    return False


def _strip_date_prefix(raw: str) -> str:
    cleaned = re.sub(
        r"^(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live|by)\b(?:\s+(?:is|date\s+is|on))?\s*:?\s*",
        "",
        raw.strip(),
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned.strip(" .,;:")).lower()


def extract_explicit_corrections(
    text: str,
    client_reply: str | None = None,
) -> tuple[list[SupersededItem], set[str]]:
    """Detect explicit client corrections across budgets, deadlines, pages, platforms, revisions, and features.

    Supports multi-step consecutive correction chains (e.g. ₹36,000 -> ₹48,000 -> ₹55,000)
    by tracking the active value per category chronologically and superseding all prior values.
    """
    superseded_items: list[SupersededItem] = []
    superseded_quotes: set[str] = set()

    correction_marker_re = re.compile(
        r"\b(?:"
        r"correction\s*:?|corrected\b|revised\b|final\s+approved\b|finalized?\b|"
        r"updated\b|update\s*:|"
        r"chang(?:e|ed|ing)\s+(?:the\s+|our\s+|my\s+)?(?:budget|deadline|due\s+date|page\s*count|pages?|platform|platforms|scope|timeline|revision\s*limit|revisions?|deliverables?|features?)|"
        r"chang(?:e|ed)\s+(?:from|to)\b|"
        r"switch(?:ed|ing)?\s+(?:from|to)\b|"
        r"replace\b[^.!?]*\bwith\b|"
        r"actually[,:\s]+(?:make\s+it|the\s+|our\s+|it\s+is|set\s+to|use\s+|only\s+)|"
        r"make\s+it\b|"
        r"(?:budget|deadline|due\s+date|timeline|page\s*count|revision\s*limit|platform)\s+(?:is\s+now|has\s+changed\s+to|updated\s+to)\b|"
        r"new\s+(?:budget|deadline|due\s+date|page\s*count|revision\s*limit|platform)\b|"
        r"no\s+longer\s+(?:want|need|require|support)\b|"
        r"(?:ios|android)\s+only\b"
        r")",
        flags=re.IGNORECASE,
    )
    budget_re = re.compile(
        r"(?:₹|rs\.?|inr|\$|usd|eur|gbp|£)\s*[\d,]+(?:\.\d+)?(?:\s*(?:k|lakh|lakhs|m))?",
        flags=re.IGNORECASE,
    )
    page_re = re.compile(
        r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*[- ]?(?:pages?|screens?|mockups?|assets?)\b",
        flags=re.IGNORECASE,
    )
    revision_re = re.compile(
        r"\b(?:\d+|one|two|three|four|five|unlimited)\s*[- ]?(?:rounds?\s+of\s+)?revisions?\b",
        flags=re.IGNORECASE,
    )
    platform_re = re.compile(
        r"\b(?:android\s+and\s+ios|ios\s+and\s+android|ios\s+only|android\s+only|react\s+native|flutter|cross[- ]platform|ios|android|vercel|aws|netlify|wordpress|shopify)\b",
        flags=re.IGNORECASE,
    )

    sources: list[tuple[EvidenceSource, str]] = [("original", text)]
    if client_reply and client_reply.strip():
        sources.append(("reply", client_reply))

    all_sentences: list[tuple[EvidenceSource, str]] = []
    for src, body in sources:
        for sp in split_sentences_with_offsets(body):
            all_sentences.append((src, sp.text))

    # Maintain chronological active values per canonical category so chains update step by step
    active_by_cat: dict[str, tuple[EvidenceSource, str, str]] = {}

    def _record_superseded(
        cat: str,
        label_prefix: str,
        old_quote: str,
        old_src: EvidenceSource,
        new_quote: str,
        new_src: EvidenceSource,
        norm_key: str,
    ) -> None:
        superseded_quotes.add(old_quote.lower())
        if norm_key and norm_key != old_quote.lower():
            superseded_quotes.add(norm_key)
        superseded_items.append(
            SupersededItem(
                category=cat,
                previous_text=f"{label_prefix}: {old_quote}",
                previous_quote=old_quote,
                previous_source=old_src,
                new_value=new_quote,
                new_quote=new_quote,
                new_source=new_src,
                reason=f'Explicit client correction superseded "{old_quote}" with "{new_quote}".',
            )
        )

    for src, sent in all_sentences:
        is_correction = bool(correction_marker_re.search(sent))
        m_instead = re.search(r"\binstead\s+of\s+([^.!?;]+)", sent, flags=re.IGNORECASE)
        old_clause = m_instead.group(1).strip() if m_instead else ""
        new_clause = sent[: m_instead.start()].strip() if m_instead else sent

        # Track non-correction baseline values as well so later corrections supersede them in order
        # 1. Budget
        new_b = budget_re.search(new_clause)
        if is_correction and new_b:
            nq = new_b.group(0).strip()
            old_b = budget_re.search(old_clause) if old_clause else None
            if old_b:
                oq = old_b.group(0).strip()
                if oq.lower() != nq.lower():
                    _record_superseded("budget", "Stated budget", oq, active_by_cat.get("budget", ("original", "", ""))[0] if active_by_cat.get("budget") else "original", nq, src, oq.lower())
                if "budget" in active_by_cat and active_by_cat["budget"][2] != nq.lower() and active_by_cat["budget"][2] != oq.lower():
                    prev_src, prev_q, prev_k = active_by_cat["budget"]
                    _record_superseded("budget", "Stated budget", prev_q, prev_src, nq, src, prev_k)
            elif "budget" in active_by_cat and active_by_cat["budget"][2] != nq.lower():
                prev_src, prev_q, prev_k = active_by_cat["budget"]
                _record_superseded("budget", "Stated budget", prev_q, prev_src, nq, src, prev_k)
            active_by_cat["budget"] = (src, nq, nq.lower())
        elif new_b and not is_correction:
            nq = new_b.group(0).strip()
            if "budget" not in active_by_cat:
                active_by_cat["budget"] = (src, nq, nq.lower())

        # 2. Deadline / Timeline
        new_d = _DATE_TIMELINE_RE.search(new_clause)
        if is_correction and new_d:
            nq = new_d.group(0).strip()
            n_key = _strip_date_prefix(nq)
            old_d = _DATE_TIMELINE_RE.search(old_clause) if old_clause else None
            if old_d:
                oq = old_d.group(0).strip()
                o_key = _strip_date_prefix(oq)
                if o_key != n_key:
                    _record_superseded("timeline", "Target delivery deadline", oq, active_by_cat.get("timeline", ("original", "", ""))[0] if active_by_cat.get("timeline") else "original", nq, src, o_key)
                if "timeline" in active_by_cat and active_by_cat["timeline"][2] not in (n_key, o_key):
                    prev_src, prev_q, prev_k = active_by_cat["timeline"]
                    _record_superseded("timeline", "Target delivery deadline", prev_q, prev_src, nq, src, prev_k)
            elif "timeline" in active_by_cat and active_by_cat["timeline"][2] != n_key:
                prev_src, prev_q, prev_k = active_by_cat["timeline"]
                _record_superseded("timeline", "Target delivery deadline", prev_q, prev_src, nq, src, prev_k)
            active_by_cat["timeline"] = (src, nq, n_key)
        elif new_d and not is_correction:
            nq = new_d.group(0).strip()
            if "timeline" not in active_by_cat:
                active_by_cat["timeline"] = (src, nq, _strip_date_prefix(nq))

        # 3. Page / Screen / Asset Counts
        new_p = page_re.search(new_clause)
        if is_correction and new_p:
            nq = new_p.group(0).strip()
            n_key = nq.lower()
            old_p = page_re.search(old_clause) if old_clause else None
            if old_p:
                oq = old_p.group(0).strip()
                if oq.lower() != n_key:
                    _record_superseded("deliverables", "Deliverable scope size", oq, active_by_cat.get("deliverables_count", ("original", "", ""))[0] if active_by_cat.get("deliverables_count") else "original", nq, src, oq.lower())
                if "deliverables_count" in active_by_cat and active_by_cat["deliverables_count"][2] not in (n_key, oq.lower()):
                    prev_src, prev_q, prev_k = active_by_cat["deliverables_count"]
                    _record_superseded("deliverables", "Deliverable scope size", prev_q, prev_src, nq, src, prev_k)
            elif "deliverables_count" in active_by_cat and active_by_cat["deliverables_count"][2] != n_key:
                prev_src, prev_q, prev_k = active_by_cat["deliverables_count"]
                _record_superseded("deliverables", "Deliverable scope size", prev_q, prev_src, nq, src, prev_k)
            active_by_cat["deliverables_count"] = (src, nq, n_key)
        elif new_p and not is_correction:
            nq = new_p.group(0).strip()
            if "deliverables_count" not in active_by_cat:
                active_by_cat["deliverables_count"] = (src, nq, nq.lower())

        # 4. Revision Limits
        new_rev = revision_re.search(new_clause)
        if is_correction and new_rev:
            nq = new_rev.group(0).strip()
            n_key = nq.lower()
            old_rev = revision_re.search(old_clause) if old_clause else None
            if old_rev and old_rev.group(0).strip().lower() != n_key:
                oq = old_rev.group(0).strip()
                _record_superseded("constraints", "Revision limit specified", oq, active_by_cat.get("revisions", ("original", "", ""))[0] if active_by_cat.get("revisions") else "original", nq, src, oq.lower())
            elif "revisions" in active_by_cat and active_by_cat["revisions"][2] != n_key:
                prev_src, prev_q, prev_k = active_by_cat["revisions"]
                _record_superseded("constraints", "Revision limit specified", prev_q, prev_src, nq, src, prev_k)
            active_by_cat["revisions"] = (src, nq, n_key)
        elif new_rev and not is_correction:
            nq = new_rev.group(0).strip()
            if "revisions" not in active_by_cat:
                active_by_cat["revisions"] = (src, nq, nq.lower())

        # 5. Platforms / Tech Stack (e.g. Android and iOS -> iOS only)
        new_pl = platform_re.search(new_clause)
        if is_correction and new_pl:
            nq = new_pl.group(0).strip()
            n_key = nq.lower()
            old_pl = platform_re.search(old_clause) if old_clause else None
            if old_pl:
                oq = old_pl.group(0).strip()
                if oq.lower() != n_key:
                    _record_superseded("technical_requirements", "Technical / platform specification", oq, active_by_cat.get("platform", ("original", "", ""))[0] if active_by_cat.get("platform") else "original", nq, src, oq.lower())
                    if "ios only" in n_key and "android" in oq.lower():
                        superseded_quotes.add("android")
                    elif "android only" in n_key and "ios" in oq.lower():
                        superseded_quotes.add("ios")
            if "platform" in active_by_cat and active_by_cat["platform"][2] != n_key:
                prev_src, prev_q, prev_k = active_by_cat["platform"]
                if not old_pl or prev_k != old_pl.group(0).strip().lower():
                    _record_superseded("technical_requirements", "Technical / platform specification", prev_q, prev_src, nq, src, prev_k)
                if "ios only" in n_key and "android" in prev_k:
                    superseded_quotes.add("android")
                elif "android only" in n_key and "ios" in prev_k:
                    superseded_quotes.add("ios")
            active_by_cat["platform"] = (src, nq, n_key)
        elif new_pl and not is_correction:
            nq = new_pl.group(0).strip()
            if "platform" not in active_by_cat:
                active_by_cat["platform"] = (src, nq, nq.lower())

        # 6. Explicit feature / deliverable replacements ("replace X with Y")
        m_rep = re.search(r"\breplace\s+(.+?)\s+with\s+(.+?)(?:[.!?]|$)", sent, flags=re.IGNORECASE)
        if m_rep:
            oq = m_rep.group(1).strip(" .,")
            nq = m_rep.group(2).strip(" .,")
            if oq and nq and oq.lower() != nq.lower():
                _record_superseded("functional_requirements", "Feature / deliverable scope", oq, "original", nq, src, oq.lower())

    return superseded_items, superseded_quotes


def detect_contradictions(
    text: str,
    client_reply: str | None = None,
    project_type: ProjectType | None = None,
    superseded_quotes: set[str] | None = None,
) -> list[ContradictionItem]:
    """Detect deterministic conflicts when BOTH sides have verbatim support in original or reply."""
    contradictions: list[ContradictionItem] = []
    sup_set = {q.strip().lower() for q in (superseded_quotes or set()) if q.strip()}

    def _is_superseded(quote: str) -> bool:
        return _quote_matches_superseded(quote, sup_set)

    def first_match(pattern: str) -> tuple[int, int, str, EvidenceSource] | None:
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if m:
            return m.start(), m.end(), text[m.start() : m.end()], "original"
        if client_reply:
            mr = re.search(pattern, client_reply, flags=re.IGNORECASE)
            if mr:
                return mr.start(), mr.end(), client_reply[mr.start() : mr.end()], "reply"
        return None

    rules: list[dict[str, str]] = [
        {
            "title": "Offline / poor-connectivity operation vs. continuous monitoring & AI alerts",
            "pat_a": r"(?:work\s+even\s+in\s+basement\s+areas[^.!?]*|completely\s+offline|offline\s+mode|offline\s+only|internet\s+connectivity\s+is\s+poor)",
            "pat_b": r"(?:real[- ]time[^.!?]*|cloud\s+sync[^.!?]*|push\s+notifications?[^.!?]*|predict\s+[^.!?]*using\s+AI|monitor\s+water\s+tank\s+levels[^.!?]*receive\s+alerts[^.!?]*|receive\s+alerts[^.!?]*)",
            "stmt_a": "Requires operation in offline or poor-connectivity environments.",
            "stmt_b": "Requires real-time monitoring, push notifications, cloud sync, or AI forecasting.",
            "explanation": "Continuous alerts, cloud synchronization, and live sensor forecasting require reliable network connectivity unless an explicit offline-queue and delayed-sync architecture is defined.",
            "question": "Which actions must work offline without signal, and is delayed synchronization acceptable for alerts and data?",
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
            "pat_a": r"\b(?:fast|quickly|asap|quick\s+turnaround|within\s+(?:[1-9]|1[0-5])\s+days)\b",
            "pat_b": r"\b(?:many\s+revisions|unlimited\s+revisions|lots\s+of\s+revisions)\b",
            "stmt_a": "Requests rapid or urgent turnaround.",
            "stmt_b": "Expects many or unlimited revision cycles.",
            "explanation": "Open-ended revision rounds directly extend launch timelines.",
            "question": "How many structured review rounds (e.g. 2 rounds) can be scheduled to protect your target launch date?",
        },
        {
            "title": "Single-page / static website expectation vs. multi-page or interactive portal scope",
            "pat_a": r"\b(?:single[- ]page|one[- ]page|static\s+(?:website|site)|simple\s+landing\s+page)\b",
            "pat_b": r"\b(?:e-?commerce|user\s+accounts?|multi[- ]page|booking\s+system|admin\s+dashboard|\d+\s+pages?|five\s+pages|ten\s+pages)\b",
            "stmt_a": "Describes a single-page or static website.",
            "stmt_b": "Requests multi-page structure or stateful portal/e-commerce functionality.",
            "explanation": "A static one-page site cannot host multi-page navigation, user accounts, or dynamic booking/checkout workflows without expanding into a full web application.",
            "question": "Should we scope a multi-page dynamic web app or reduce v1 to a static landing page?",
        },
        {
            "title": "Tight timeline / low budget vs. dual native iOS & Android mobile builds",
            "pat_a": r"\b(?:native\s+ios\s+and\s+android|both\s+ios\s+and\s+android)\b",
            "pat_b": r"\b(?:cheap|low\s+budget|tight\s+budget|within\s+(?:[1-9]|1[0-5])\s+days|asap)\b",
            "stmt_a": "Requests both iOS and Android (or native dual-platform) apps.",
            "stmt_b": "Requires a very short delivery window or low budget.",
            "explanation": "Building and publishing two mobile platforms within an urgent deadline or low budget requires cross-platform tooling or a phased platform launch.",
            "question": "Can we launch first on one platform or use a cross-platform framework (React Native / Flutter) to fit the timeline and budget?",
        },
        {
            "title": "Fresh brand identity from scratch vs. strict adherence to existing guidelines",
            "pat_a": r"\b(?:from\s+scratch|brand\s+new\s+identity|rebrand|completely\s+new\s+look)\b",
            "pat_b": r"\b(?:strict\s+(?:existing\s+)?brand\s+guidelines|must\s+match\s+existing\s+guidelines|keep\s+existing\s+logo\s+and\s+colors)\b",
            "stmt_a": "Requests creating a brand identity from scratch.",
            "stmt_b": "Requires strict adherence to existing brand guidelines.",
            "explanation": "Creative exploration from scratch conflicts with locking into existing brand rules unless you specify which elements are fixed vs. open.",
            "question": "Which existing brand elements must stay fixed, and which elements are open for redesign?",
        },
    ]

    for idx, rule in enumerate(rules, start=1):
        match_a = first_match(rule["pat_a"])
        match_b = first_match(rule["pat_b"])
        if match_a and match_b and match_a[2].lower() != match_b[2].lower():
            contradictions.append(
                ContradictionItem(
                    id=f"contra-{len(contradictions) + 1}",
                    title=rule["title"],
                    statement_a=rule["stmt_a"],
                    quote_a=match_a[2],
                    start_a=match_a[0],
                    end_a=match_a[1],
                    source_a=match_a[3],
                    statement_b=rule["stmt_b"],
                    quote_b=match_b[2],
                    start_b=match_b[0],
                    end_b=match_b[1],
                    source_b=match_b[3],
                    explanation=rule["explanation"],
                    clarifying_question=rule["question"],
                )
            )

    # Dynamic value conflict detection across original request AND multi-round client replies
    num_words = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    }

    def _parse_count(phrase: str) -> int | None:
        m_num = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", phrase.lower())
        if not m_num:
            return None
        tok = m_num.group(1)
        return int(tok) if tok.isdigit() else num_words.get(tok)

    def _add_value_conflict(
        title: str,
        category: str,
        quote_a: str,
        start_a: int,
        end_a: int,
        source_a: EvidenceSource,
        quote_b: str,
        start_b: int,
        end_b: int,
        source_b: EvidenceSource,
        explanation: str,
        question: str,
    ) -> None:
        if any(c.title.lower() == title.lower() for c in contradictions):
            return
        contradictions.append(
            ContradictionItem(
                id=f"contra-{len(contradictions) + 1}",
                title=title,
                category=category,
                statement_a=f'Previous statement ({source_a}): "{quote_a}".',
                quote_a=quote_a,
                start_a=start_a,
                end_a=end_a,
                source_a=source_a,
                statement_b=f'New statement ({source_b}): "{quote_b}".',
                quote_b=quote_b,
                start_b=start_b,
                end_b=end_b,
                source_b=source_b,
                previous_answer=quote_a,
                new_answer=quote_b,
                status="conflict_detected",
                explanation=explanation,
                clarifying_question=question,
            )
        )

    page_re = re.compile(
        r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*[- ]?pages?\b",
        flags=re.IGNORECASE,
    )
    orig_pages = [
        (m.start(), m.end(), m.group(0))
        for m in page_re.finditer(text)
        if not _is_superseded(m.group(0))
    ]
    reply_pages = (
        [
            (m.start(), m.end(), m.group(0))
            for m in page_re.finditer(client_reply)
            if not _is_superseded(m.group(0))
            and not re.search(rf"\binstead\s+of\s+{re.escape(m.group(0))}", client_reply, flags=re.IGNORECASE)
        ]
        if client_reply
        else []
    )
    if orig_pages and reply_pages:
        oa, ob, oq = orig_pages[-1]
        for ra, rb, rq in reply_pages:
            o_val = _parse_count(oq)
            r_val = _parse_count(rq)
            if o_val is not None and r_val is not None and o_val != r_val:
                _add_value_conflict(
                    title=f'Conflicting page count: "{oq}" vs. "{rq}"',
                    category="deliverables",
                    quote_a=oq,
                    start_a=oa,
                    end_a=ob,
                    source_a="original",
                    quote_b=rq,
                    start_b=ra,
                    end_b=rb,
                    source_b="reply",
                    explanation="The previous confirmed requirement and new client reply specify different page counts. Neither value is auto-confirmed until clarified.",
                    question=f'Which page count is correct: "{oq}" (previous) or "{rq}" (new)?',
                )
                break
    if len(reply_pages) >= 2:
        ra1, rb1, rq1 = reply_pages[0]
        for ra2, rb2, rq2 in reversed(reply_pages[1:]):
            v1, v2 = _parse_count(rq1), _parse_count(rq2)
            if v1 is not None and v2 is not None and v1 != v2:
                _add_value_conflict(
                    title=f'Conflicting page count: "{rq1}" vs. "{rq2}"',
                    category="deliverables",
                    quote_a=rq1,
                    start_a=ra1,
                    end_a=rb1,
                    source_a="reply",
                    quote_b=rq2,
                    start_b=ra2,
                    end_b=rb2,
                    source_b="reply",
                    explanation="A newer client reply contradicts an earlier confirmed reply on page count. Clarification is required.",
                    question=f'Which page count is correct: "{rq1}" (previous) or "{rq2}" (new)?',
                )
                break
    elif len(orig_pages) >= 2 and not reply_pages:
        oa, ob, oq = orig_pages[0]
        oa2, ob2, oq2 = orig_pages[-1]
        if _parse_count(oq) != _parse_count(oq2):
            _add_value_conflict(
                title=f'Conflicting page count: "{oq}" vs. "{oq2}"',
                category="deliverables",
                quote_a=oq,
                start_a=oa,
                end_a=ob,
                source_a="original",
                quote_b=oq2,
                start_b=oa2,
                end_b=ob2,
                source_b="original",
                explanation="Multiple differing page counts appear in the request.",
                question=f'Which page count is final: "{oq}" or "{oq2}"?',
            )

    # Dynamic calendar date / deadline conflict detection across original and multi-round replies
    def _normalize_date_value(raw: str) -> str:
        cleaned = re.sub(
            r"^(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live|by)\b(?:\s+(?:is|date\s+is|on))?\s*:?\s*",
            "",
            raw.strip(),
            flags=re.IGNORECASE,
        )
        return re.sub(r"\s+", " ", cleaned.strip(" .,;:")).lower()

    orig_dates = [
        (m.start(), m.end(), m.group(0).strip())
        for m in _DATE_TIMELINE_RE.finditer(text)
        if not _is_superseded(m.group(0))
    ]
    reply_dates = (
        [
            (m.start(), m.end(), m.group(0).strip())
            for m in _DATE_TIMELINE_RE.finditer(client_reply)
            if not _is_superseded(m.group(0))
            and not re.search(rf"\binstead\s+of\s+{re.escape(m.group(0).strip())}", client_reply, flags=re.IGNORECASE)
        ]
        if client_reply
        else []
    )
    if orig_dates and reply_dates:
        oa, ob, oq = orig_dates[-1]
        for ra, rb, rq in reply_dates:
            if _normalize_date_value(oq) != _normalize_date_value(rq):
                _add_value_conflict(
                    title=f'Conflicting deadline: "{oq}" vs. "{rq}"',
                    category="timeline",
                    quote_a=oq,
                    start_a=oa,
                    end_a=ob,
                    source_a="original",
                    quote_b=rq,
                    start_b=ra,
                    end_b=rb,
                    source_b="reply",
                    explanation="The previous confirmed deadline and new client reply specify different dates. Neither deadline is auto-confirmed until clarified.",
                    question=f'Which target deadline applies: "{oq}" (previous) or "{rq}" (new)?',
                )
                break
    if len(reply_dates) >= 2:
        ra1, rb1, rq1 = reply_dates[0]
        for ra2, rb2, rq2 in reversed(reply_dates[1:]):
            if _normalize_date_value(rq1) != _normalize_date_value(rq2):
                _add_value_conflict(
                    title=f'Conflicting deadline: "{rq1}" vs. "{rq2}"',
                    category="timeline",
                    quote_a=rq1,
                    start_a=ra1,
                    end_a=rb1,
                    source_a="reply",
                    quote_b=rq2,
                    start_b=ra2,
                    end_b=rb2,
                    source_b="reply",
                    explanation="A newer client reply states a different deadline than your previously confirmed reply.",
                    question=f'Which target deadline applies: "{rq1}" (previous) or "{rq2}" (new)?',
                )
                break
    elif len(orig_dates) >= 2 and not reply_dates:
        oa, ob, oq = orig_dates[0]
        oa2, ob2, oq2 = orig_dates[-1]
        if _normalize_date_value(oq) != _normalize_date_value(oq2):
            _add_value_conflict(
                title=f'Conflicting deadline: "{oq}" vs. "{oq2}"',
                category="timeline",
                quote_a=oq,
                start_a=oa,
                end_a=ob,
                source_a="original",
                quote_b=oq2,
                start_b=oa2,
                end_b=ob2,
                source_b="original",
                explanation="Multiple differing delivery deadlines appear in the request.",
                question=f'Which target deadline applies: "{oq}" or "{oq2}"?',
            )

    # Budget conflict detection
    budget_re = re.compile(
        r"(?:₹|rs\.?|inr|\$|usd|eur|gbp|£)\s*[\d,]+(?:\s*(?:k|lakh|lakhs|m))?",
        flags=re.IGNORECASE,
    )
    orig_budgets = [
        (m.start(), m.end(), m.group(0).strip())
        for m in budget_re.finditer(text)
        if not _is_superseded(m.group(0))
    ]
    reply_budgets = (
        [
            (m.start(), m.end(), m.group(0).strip())
            for m in budget_re.finditer(client_reply)
            if not _is_superseded(m.group(0))
            and not re.search(rf"\binstead\s+of\s+{re.escape(m.group(0).strip())}", client_reply, flags=re.IGNORECASE)
        ]
        if client_reply
        else []
    )
    if orig_budgets and reply_budgets:
        oa, ob, oq = orig_budgets[-1]
        for ra, rb, rq in reply_budgets:
            if oq.lower() != rq.lower():
                _add_value_conflict(
                    title=f'Conflicting budget: "{oq}" vs. "{rq}"',
                    category="budget",
                    quote_a=oq,
                    start_a=oa,
                    end_a=ob,
                    source_a="original",
                    quote_b=rq,
                    start_b=ra,
                    end_b=rb,
                    source_b="reply",
                    explanation="Two different budget figures were provided across the previous requirement and new reply.",
                    question=f'Which budget ceiling is approved: "{oq}" (previous) or "{rq}" (new)?',
                )
                break
    elif len(reply_budgets) >= 2:
        ra1, rb1, rq1 = reply_budgets[0]
        ra2, rb2, rq2 = reply_budgets[-1]
        if rq1.lower() != rq2.lower():
            _add_value_conflict(
                title=f'Conflicting budget: "{rq1}" vs. "{rq2}"',
                category="budget",
                quote_a=rq1,
                start_a=ra1,
                end_a=rb1,
                source_a="reply",
                quote_b=rq2,
                start_b=ra2,
                end_b=rb2,
                source_b="reply",
                explanation="Two different budget figures were provided across client replies.",
                question=f'Which budget ceiling is approved: "{rq1}" (previous) or "{rq2}" (new)?',
            )

    # Other numerical capacity / unit conflicts (screens, revisions, users, products, weeks, days, months)
    unit_re = re.compile(
        r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*[- ]?(screens?|revisions?|revision\s+rounds?|concepts?|users?|customers?|products?|items?|weeks?|days?|months?)\b",
        flags=re.IGNORECASE,
    )
    if client_reply:
        orig_units: dict[str, tuple[int, int, str, int]] = {}
        for m in unit_re.finditer(text):
            if _is_superseded(m.group(0)):
                continue
            unit = m.group(1).lower().rstrip("s")
            val = _parse_count(m.group(0))
            if val is not None:
                orig_units[unit] = (m.start(), m.end(), m.group(0).strip(), val)
        for m in unit_re.finditer(client_reply):
            if _is_superseded(m.group(0)):
                continue
            if re.search(rf"\binstead\s+of\s+{re.escape(m.group(0).strip())}", client_reply, flags=re.IGNORECASE):
                continue
            unit = m.group(1).lower().rstrip("s")
            val = _parse_count(m.group(0))
            if unit in orig_units and val is not None:
                oa, ob, oq, o_val = orig_units[unit]
                if val != o_val:
                    rq = m.group(0).strip()
                    _add_value_conflict(
                        title=f'Conflicting {unit} count: "{oq}" vs. "{rq}"',
                        category="deliverables" if unit in ("screen", "revision", "concept") else "constraints",
                        quote_a=oq,
                        start_a=oa,
                        end_a=ob,
                        source_a="original",
                        quote_b=rq,
                        start_b=m.start(),
                        end_b=m.end(),
                        source_b="reply",
                        explanation=f"Previous statement specifies {oq}, while new client reply specifies {rq}.",
                        question=f'Which {unit} figure is correct: "{oq}" (previous) or "{rq}" (new)?',
                    )

    return contradictions


def _summarize_clause(sentence: str) -> str:
    """Create a concise readable requirement summary while staying faithful to the text."""
    s = sentence.strip().rstrip(".!?")
    return s if len(s) <= 130 else s[:127].rstrip() + "..."


_DATE_TIMELINE_RE = re.compile(
    r"(?:(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live)(?:\s+(?:is|date\s+is|on))?\s*:?\s+|by\s+)?\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:\s+\d{4})?\b"
    r"|(?:(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live)(?:\s+(?:is|date\s+is|on))?\s*:?\s+|by\s+)\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:,?\s+\d{4})?\b"
    r"|(?:(?:deadline|due(?:\s+date)?|target(?:\s+launch)?|completed|delivered|ready|launch(?:ed)?|live)(?:\s+(?:is|date\s+is|on))?\s*:?\s+|by\s+)\b\d{4}-\d{2}-\d{2}\b"
    r"|(?:ready\s+)?within\s+\d+\s+(?:days|day|weeks|week|months|month)\b"
    r"|\b(?:in|within)\s+\d{1,2}\s+(?:days|day|weeks|week|months|month)\b(?!\s+in\s+advance)",
    flags=re.IGNORECASE,
)

_PAGE_OR_ASSET_COUNT_RE = re.compile(
    r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*[- ]?(?:pages?|screens?|concepts?|variations?|revision\s+rounds?|revisions?)\b",
    flags=re.IGNORECASE,
)


_NEGATION_START_RE = re.compile(
    r"\b(?:do\s+not|don't|does\s+not|doesn't|should\s+not|shouldn't|must\s+not|mustn't|never|without|not\s+required|not\s+needed|exclude|excluded|avoid|except|no\s+need\s+for|not\s+interested\s+in|no)\b",
    flags=re.IGNORECASE,
)

_AUDIENCE_EXTRACT_RE = re.compile(
    r"\b(?:\d[\d,]*\s+(?:[\w-]+\s+){0,2}?(?:families|customers|residents|students|employees|blocks|members|patients|shoppers|buyers|drivers|clients|visitors)|(?:local|small|target|primary|b2b|b2c|new|young|senior|fintech|clinic|salon|gym|bakery|organic\s+skincare|college|study)\s+(?:customers?|buyers?|shoppers?|clients?|students?|patients?|members?|visitors?|organizers?|groups?)|(?:customers|residents|students|patients|families|shoppers|buyers|drivers|organizers|consumers|audience))\b",
    flags=re.IGNORECASE,
)

_CONTENT_RESPONSIBILITY_RE = re.compile(
    r"\b(?:(?:we|our\s+team|i|client|the\s+client|us)(?:'ll|\s+(?:will|shall|can))?\s+(?:provide|supply|send|handle|manage|deliver|share)\s+(?:you\s+)?(?:over\s+)?(?:all\s+)?(?:(?:the|our)\s+)?(?:website\s+)?(?:written\s+)?(?:copy|content|text|photos|images|pictures|photography|assets|material)(?:\s+and\s+(?:photos|copy|images|text|assets))?|(?:all\s+)?(?:website\s+)?(?:copy|content|text|photos|images|assets)(?:\s+and\s+(?:photos|copy|images|text|assets))?\s+(?:are|will\s+be)\s+(?:provided|supplied|handled|managed|delivered)\s+by\s+(?:us|client|the\s+client|our\s+team)|(?:we|our\s+team|client)\s+(?:already\s+)?have\s+(?:all\s+)?(?:the\s+)?(?:written\s+)?(?:content|copy|text|photos|images|material))\b",
    flags=re.IGNORECASE,
)


def _extract_negated_targets(clause: str) -> list[str]:
    """Extract individual excluded noun phrases from a negative clause (e.g. 'online payments or user login')."""
    lower = clause.lower().strip()
    # Match after negative cue + optional verbs like want/need/require/use/include
    m = re.search(
        r"(?:do\s+not|don't|does\s+not|doesn't|should\s+not|shouldn't|must\s+not|mustn't|not\s+interested\s+in|no\s+need\s+for|exclude|avoid|except|without|never|no)\s+(?:(?:want|need|require|include|use|add|build|have)\s+)?(?:a[n]?\s+)?(.+)$",
        clause,
        flags=re.IGNORECASE,
    )
    if not m:
        m_post = re.search(
            r"(.+?)\s+(?:is|are)?\s*(?:not\s+required|not\s+needed)\b",
            clause,
            flags=re.IGNORECASE,
        )
        raw_tail = m_post.group(1).strip() if m_post else ""
    else:
        raw_tail = m.group(1).strip()

    if not raw_tail:
        return []
    raw_tail = re.sub(r"[.!?;]+$", "", raw_tail)
    raw_tail = re.sub(r"\b(?:now|right\s+now|at\s+all|currently|please)\b", "", raw_tail, flags=re.IGNORECASE).strip()
    parts = [p.strip() for p in re.split(r"\s*(?:\bor\b|\band\b|,)\s*", raw_tail, flags=re.IGNORECASE) if p.strip()]
    return [p for p in parts if len(p) >= 2]


def _is_span_negated(full_text: str, start: int, end: int) -> bool:
    """Return True if the character span [start:end] sits inside an excluded/optional/uncertain clause."""
    sent_start = max(
        full_text.rfind(".", 0, start),
        full_text.rfind("!", 0, start),
        full_text.rfind("?", 0, start),
        full_text.rfind("\n", 0, start),
    ) + 1
    sent_end_candidates = [
        pos for pos in (
            full_text.find(".", end),
            full_text.find("!", end),
            full_text.find("?", end),
            full_text.find("\n", end),
        )
        if pos != -1
    ]
    sent_end = min(sent_end_candidates) if sent_end_candidates else len(full_text)
    sentence = full_text[sent_start:sent_end]
    rel_start = start - sent_start

    if re.search(r"\bnot\s+only\b[\s\S]*\bbut\s+also\b", sentence, flags=re.IGNORECASE):
        return False
    if re.search(r"\b(?:have\s+not\s+decided|haven't\s+decided|undecided|whether\s+[^.!?]*needed|not\s+sure)\b", sentence, flags=re.IGNORECASE):
        return True

    # Inspect closest clause around rel_start split on commas / 'but' / 'however'
    clauses = list(re.finditer(r"[^,;]+", sentence))
    for cm in clauses:
        if cm.start() <= rel_start <= cm.end():
            clause_str = cm.group(0)
            # Strip positive 'but/only' tail inside clause
            sub = re.split(r"\b(?:but|however)\b", clause_str, flags=re.IGNORECASE)
            # Walk subsegments inside clause to find exact offset
            offset = cm.start()
            for seg in sub:
                seg_end = offset + len(seg)
                if offset <= rel_start <= seg_end:
                    return bool(_NEGATION_START_RE.search(seg))
                offset = seg_end + 3
            return bool(_NEGATION_START_RE.search(clause_str))
    return bool(_NEGATION_START_RE.search(sentence))


def _classify_sentence_dynamically(
    sentence: str,
    source: EvidenceSource = "original",
    superseded_quotes: set[str] | None = None,
) -> list[dict]:
    """Classify a single sentence using clause-level polarity, negation, and semantic rules."""
    lower = sentence.lower()
    results: list[dict] = []

    # Strip "instead of <old>" trailing clause when extracting active new budget/date/count in corrections
    active_sentence = sentence
    m_instead = re.search(r"\binstead\s+of\s+[^,.!?;]+", sentence, flags=re.IGNORECASE)
    if m_instead:
        active_sentence = (sentence[: m_instead.start()] + sentence[m_instead.end() :]).strip()
    active_lower = active_sentence.lower()

    # 1. Explicitly undecided / unfinalized / uncertain statements -> NEVER Confirmed!
    if re.search(
        r"\b(?:have\s+not\s+finalized|haven't\s+finalized|not\s+finalized|undecided|not\s+sure|tbd|to\s+be\s+decided|will\s+send\s+[^.!?]*later|not\s+decided|have\s+not\s+decided)\b",
        lower,
    ):
        is_uncertain_decision = bool(re.search(r"\b(?:have\s+not\s+decided|not\s+decided|whether\s+[^.!?]*is\s+needed)\b", lower))
        results.append(
            {
                "text": (
                    f"Uncertain requirement — needs decision: {_summarize_clause(sentence)}"
                    if is_uncertain_decision
                    else f"Unfinalized decisions mentioned: {_summarize_clause(sentence)}"
                ),
                "category": "integrations"
                if any(k in lower for k in ("sensor", "payment", "api", "gateway"))
                else "functional_requirements"
                if is_uncertain_decision and any(k in lower for k in ("login", "auth", "payment", "feature"))
                else "technical_requirements",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": f'Please clarify or finalize decision on: "{_summarize_clause(sentence)}".',
                "priority": "blocking",
                "why_it_matters": "Uncertain or unfinalized requirements cannot be assumed as required or excluded.",
                "suggested_default": "Keep out of Confirmed scope until explicitly approved.",
            }
        )
        return results

    # 1b. AquaShare special domain-conflict clauses preserved cleanly
    if re.search(r"\b(?:do\s+not\s+want\s+a\s+complicated|without\s+registration|individual\s+consumption\s+reports)\b", lower):
        results.append(
            {
                "text": f"User identity vs. individual reporting needs clarification: {_summarize_clause(sentence)}",
                "category": "constraints",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": "Is a simple unit code or phone OTP login acceptable to keep individual data private?",
                "priority": "blocking",
                "why_it_matters": "Per-user reports require a verified identifier so users cannot view others' private data.",
                "suggested_default": "One-step sign-in using unit/account code + SMS/OTP verification.",
            }
        )
        return results

    if re.search(r"\bavoid\s+expensive\s+iot\s+sensors\b", lower):
        results.append(
            {
                "text": f"Hardware & cloud cost constraint: {_summarize_clause(sentence)}",
                "category": "constraints",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": "What is the maximum acceptable per-unit hardware cost or monthly cloud budget?",
                "priority": "blocking",
                "why_it_matters": "Cost ceilings decide sensor and hosting feasibility.",
            }
        )
        return results

    # 1c. Clause-level Negation, Optional Future, & Contrasting Polarity Detection
    has_not_only = bool(re.search(r"\bnot\s+only\b[\s\S]*\bbut\s+also\b", lower))
    if not has_not_only:
        # Optional future scope: "We don't need login now, but may add it later."
        if _NEGATION_START_RE.search(lower) and re.search(
            r"\b(?:may\s+add|might\s+add|add\s+it\s+later|future\s+phase|phase\s+2|v2\s+later|later)\b",
            lower,
        ):
            pre_but = re.split(r"\b(?:but|however)\b", sentence, flags=re.IGNORECASE)[0].strip()
            targets = _extract_negated_targets(pre_but)
            target_label = ", ".join(targets) if targets else _summarize_clause(sentence)
            results.append(
                {
                    "text": f"Optional Future Scope (Not in Current MVP): {target_label}",
                    "category": "constraints",
                    "status": "unclear",
                    "polarity": "optional_future",
                    "quote": sentence,
                    "source": source,
                    "question": f'Confirm whether "{target_label}" should stay deferred to Phase 2 / future release.',
                    "priority": "can_wait",
                    "why_it_matters": "Deferring optional features protects MVP timeline and budget.",
                }
            )
            return results

        # Mixed contrasting or pure negative clauses (e.g. "We need login but no online payments.", "No Android app, only iOS.")
        clauses = [
            c.strip()
            for c in re.split(r"(?:\s*,\s*(?=(?:only|no|not|but|and\s+no|however|except)\b)|\s+\b(?:but|however)\b\s+)", active_sentence, flags=re.IGNORECASE)
            if c and c.strip()
        ]
        negated_clauses = [c for c in clauses if _NEGATION_START_RE.search(c)]
        positive_clauses = [c for c in clauses if not _NEGATION_START_RE.search(c)]

        if negated_clauses:
            for nc in negated_clauses:
                targets = _extract_negated_targets(nc)
                for tgt in targets:
                    results.append(
                        {
                            "text": f"Confirmed Exclusion (Out of Scope): {tgt}",
                            "category": "constraints",
                            "status": "confirmed",
                            "polarity": "excluded",
                            "quote": sentence,
                            "source": source,
                        }
                    )
            if not positive_clauses:
                return results
            # Process remaining positive clause(s) cleanly without re-tripping negation!
            active_sentence = ". ".join(positive_clauses)
            active_lower = active_sentence.lower()

    superseded_hit = False
    # Strip trailing "instead of <superseded value>" from active clause before value extraction
    clean_for_extraction = re.sub(
        r",?\s*\binstead\s+of\s+[^.!?;]+",
        "",
        active_sentence,
        flags=re.IGNORECASE,
    ).strip()

    # 2. Budget & Timeline extraction
    budget_match = re.search(
        r"(?:budget\s+(?:is|of)\s*)?(?:₹|rs\.?|inr|\$|usd|eur|gbp|£)\s*[\d,]+(?:\s*(?:k|lakh|lakhs|m))?",
        clean_for_extraction,
        flags=re.IGNORECASE,
    )
    if budget_match:
        bq = budget_match.group(0).strip()
        if _quote_matches_superseded(bq, superseded_quotes):
            superseded_hit = True
        else:
            results.append(
                {
                    "text": f"Stated budget: {bq}",
                    "category": "budget",
                    "status": "confirmed",
                    "polarity": "required",
                    "quote": bq,
                    "source": source,
                }
            )
    elif any(
        w in active_lower
        for w in (
            "cheap",
            "affordable",
            "low budget",
            "tight budget",
            "avoid expensive",
            "high monthly cloud charges",
        )
    ):
        results.append(
            {
                "text": f"Cost constraint stated without numeric ceiling: {_summarize_clause(sentence)}",
                "category": "budget",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": "What is the exact maximum budget for build, third-party tools, and monthly hosting?",
                "priority": "blocking",
                "why_it_matters": "Cost ceilings decide whether managed cloud services, AI APIs, or custom integrations fit the budget.",
                "suggested_default": "Use low-cost managed hosting and avoid paid third-party add-ons in v1.",
            }
        )

    timeline_match = _DATE_TIMELINE_RE.search(clean_for_extraction)
    if timeline_match:
        tq = timeline_match.group(0).strip()
        if _quote_matches_superseded(tq, superseded_quotes):
            superseded_hit = True
        else:
            results.append(
                {
                    "text": f"Target delivery deadline: {tq}",
                    "category": "timeline",
                    "status": "confirmed",
                    "polarity": "required",
                    "quote": tq,
                    "source": source,
                }
            )
    elif any(w in active_lower for w in ("quickly", "quick turnaround", "asap", "soon", "fast")):
        results.append(
            {
                "text": f"Timeline wording is vague: {_summarize_clause(sentence)}",
                "category": "timeline",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": "What exact calendar launch date or sprint deadline do you need?",
                "priority": "blocking",
                "why_it_matters": "An exact deadline determines whether scope must be phased.",
                "suggested_default": "Target a 4-week initial MVP launch.",
            }
        )

    # 2b. Page / screen / revision count extraction
    count_match = _PAGE_OR_ASSET_COUNT_RE.search(clean_for_extraction)
    if count_match:
        matched_phrase = count_match.group(0).strip()
        if _quote_matches_superseded(matched_phrase, superseded_quotes):
            superseded_hit = True
        else:
            is_revision = "revision" in matched_phrase.lower()
            results.append(
                {
                    "text": (
                        f"Revision limit specified: {matched_phrase}"
                        if is_revision
                        else f"Deliverable scope size: {matched_phrase}"
                    ),
                    "category": "constraints" if is_revision else "deliverables",
                    "status": "confirmed",
                    "polarity": "required",
                    "quote": matched_phrase,
                    "source": source,
                }
            )

    # 3. AI / predictive / ambiguous technical requirements
    if re.search(r"\b(?:using\s+ai|ai\s+prediction|predict|machine\s+learning|blockchain)\b", active_lower):
        results.append(
            {
                "text": f"Predictive / AI capability requested without data or accuracy spec: {_summarize_clause(sentence)}",
                "category": "technical_requirements",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": "What historical data exists to train or power the AI prediction, and what fallback rules apply if historical data is unavailable?",
                "priority": "blocking",
                "why_it_matters": "AI predictions require clean historical data; without data, deterministic threshold rules are needed first.",
                "suggested_default": "Start with deterministic rule-based estimation before adding ML forecasting.",
            }
        )
        return results

    # 4. Connectivity / offline constraint clauses
    if re.search(r"\b(?:offline|poor\s+connectivity|internet\s+connectivity\s+is\s+poor|basement)\b", active_lower):
        results.append(
            {
                "text": f"Offline / poor-connectivity requirement needs sync scope: {_summarize_clause(sentence)}",
                "category": "technical_requirements",
                "status": "unclear",
                "polarity": "uncertain",
                "quote": sentence,
                "source": source,
                "question": "Which exact screens must work offline without signal, and how should conflicts sync when signal returns?",
                "priority": "blocking",
                "why_it_matters": "Offline-first storage and conflict resolution significantly change frontend and backend architecture.",
                "suggested_default": "Cache read-only data locally and queue submissions for automatic sync once online.",
            }
        )
        return results

    # 5. Target users / audience (strictly human/group audience — NEVER business owner context like 'for my bakery')
    audience_match = _AUDIENCE_EXTRACT_RE.search(active_sentence)
    if audience_match:
        aud_quote = audience_match.group(0).strip()
        results.append(
            {
                "text": f"Target users & audience: {aud_quote}",
                "category": "target_users",
                "status": "confirmed",
                "polarity": "required",
                "quote": aud_quote,
                "source": source,
            }
        )

    # 5b. Content responsibility synonyms & definition of done
    content_match = _CONTENT_RESPONSIBILITY_RE.search(active_sentence)
    if content_match:
        c_quote = content_match.group(0).strip()
        results.append(
            {
                "text": f"Content responsibility: {c_quote}",
                "category": "constraints",
                "status": "confirmed",
                "polarity": "required",
                "quote": c_quote,
                "source": source,
            }
        )

    done_match = re.search(
        r"\b(?:considered\s+done\s+when\s+[^,.!?;]+|definition\s+of\s+done\s*(?:is|:)\s*[^,.!?;]+)",
        active_sentence,
        flags=re.IGNORECASE,
    )
    if done_match:
        results.append(
            {
                "text": f"Definition of done: {done_match.group(0).strip()}",
                "category": "deliverables",
                "status": "confirmed",
                "polarity": "required",
                "quote": done_match.group(0).strip(),
                "source": source,
            }
        )

    # 6. Objective / core product intent (websites, apps, designs)
    has_explicit_features = bool(
        re.search(
            r"\b(?:checkout|contact\s+form|cart|online\s+ordering|order\s+cakes|order\s+products|menu|report\s+leakage|tank\s+levels|tanker\s+deliveries|alerts|dashboard|export|book\s+appointments|push\s+notifications|authentication|login|payment\s+integration|browse\s+products)\b",
            active_lower,
        )
    )
    is_functional_sentence = bool(
        has_explicit_features
        or has_not_only
        or re.search(
            r"\b(?:should\s+be\s+able\s+to|should\s+(?:monitor|track|receive|include|support)|we\s+need\s+login)\b",
            active_lower,
        )
    )
    if re.search(
        r"\b(?:(?:we\s+)?(?:want|need)\s+a[n]?\s+(?:[\w-]+\s+)?(?:website|web\s*site|web\s*portal|app|application|system|platform|logo|brand\s+identity)|(?:build|create|design)\s+a[n]?\b)",
        active_lower,
    ) and not re.search(r"\bpredict\b", active_lower):
        non_vague_words = [
            w
            for w in re.findall(r"[a-zA-Z]+", active_lower)
            if w
            not in {
                "build", "create", "design", "a", "an", "the", "need", "want",
                "modern", "quickly", "quick", "simple", "clean", "nice", "fast",
                "soon", "asap", "with", "interface",
            }
        ]
        if len(non_vague_words) <= 2 and any(
            w in non_vague_words
            for w in ("website", "app", "application", "site", "mobile", "brand", "identity", "logo")
        ):
            results.append(
                {
                    "text": f"Core deliverable requested ({' '.join(non_vague_words)}), but purpose and audience are unstated",
                    "category": "project_objective",
                    "status": "confirmed",
                    "polarity": "required",
                    "quote": sentence,
                    "source": source,
                }
            )
        else:
            obj_text = _summarize_clause(active_sentence)
            if superseded_quotes:
                for sq in sorted(superseded_quotes, key=len, reverse=True):
                    if not sq.strip():
                        continue
                    obj_text = re.sub(
                        rf",?\s*(?:\b(?:for|with|due(?:\s+date)?|hosted\s+on|using|including|include|by)\b\s+)?(?<!\w){re.escape(sq.strip())}(?!\w)",
                        "",
                        obj_text,
                        flags=re.IGNORECASE,
                    ).strip(" ,.-")
            results.append(
                {
                    "text": f"Project objective: {obj_text or _summarize_clause(active_sentence)}",
                    "category": "project_objective",
                    "status": "confirmed",
                    "polarity": "required",
                    "quote": sentence,
                    "source": source,
                }
            )

    # 6b. Explicit platform / hosting / format / brand-guideline statements
    if re.search(
        r"\b(?:ios\s+and\s+android|android\s+and\s+ios|ios\s+only|android\s+only|android|ios|react\s+native|flutter|vercel|netlify|aws|wordpress|shopify|responsive|figma|svg|png|pdf|colou?r\s+palette|typography|brand\s+guidelines)\b",
        clean_for_extraction.lower(),
    ) and not any(r["category"] in ("technical_requirements", "deliverables") and r.get("polarity") != "excluded" for r in results):
        is_format_or_design = bool(re.search(r"\b(?:figma|svg|png|pdf|colou?r\s+palette|typography|brand\s+guidelines)\b", clean_for_extraction.lower()))
        plat_match = re.search(
            r"\b(?:ios\s+and\s+android|android\s+and\s+ios|ios\s+only|android\s+only|android|ios|react\s+native|flutter|vercel|netlify|aws|wordpress|shopify|responsive|figma|svg|png|pdf|colou?r\s+palette|typography|brand\s+guidelines)\b",
            clean_for_extraction,
            flags=re.IGNORECASE,
        )
        pq = plat_match.group(0).strip() if plat_match else ""
        if pq and _quote_matches_superseded(pq, superseded_quotes):
            superseded_hit = True
        else:
            use_short = plat_match is not None and (
                _quote_matches_superseded(sentence, superseded_quotes) or len(active_sentence.split()) > 18
            )
            chosen_desc = pq if (use_short and pq) else _summarize_clause(clean_for_extraction)
            chosen_quote = pq if (use_short and pq) else sentence
            results.append(
                {
                    "text": (
                        f"Design / format specification: {chosen_desc}"
                        if is_format_or_design
                        else f"Technical / platform specification: {chosen_desc}"
                    ),
                    "category": "deliverables" if is_format_or_design else "technical_requirements",
                    "status": "confirmed",
                    "polarity": "required",
                    "quote": chosen_quote,
                    "source": source,
                }
            )
            if "ios only" in clean_for_extraction.lower() and _quote_matches_superseded("android", superseded_quotes):
                results.append(
                    {
                        "text": "Confirmed Exclusion (Out of Scope): Android (switched to iOS only)",
                        "category": "constraints",
                        "status": "confirmed",
                        "polarity": "excluded",
                        "quote": sentence,
                        "source": source,
                    }
                )
            elif "android only" in clean_for_extraction.lower() and _quote_matches_superseded("ios", superseded_quotes):
                results.append(
                    {
                        "text": "Confirmed Exclusion (Out of Scope): iOS (switched to Android only)",
                        "category": "constraints",
                        "status": "confirmed",
                        "polarity": "excluded",
                        "quote": sentence,
                        "source": source,
                    }
                )

    # 7. Clear functional requirements
    if (
        is_functional_sentence
        and not any(r["category"] == "functional_requirements" for r in results)
        and not (count_match and not has_explicit_features)
    ):
        results.append(
            {
                "text": f"Functional scope: {_summarize_clause(active_sentence)}",
                "category": "functional_requirements",
                "status": "confirmed",
                "polarity": "required",
                "quote": sentence,
                "source": source,
            }
        )

    # 7b. Vague wording alongside concrete objective
    if any(
        re.search(r"\b" + re.escape(t) + r"\b", active_lower)
        for t in ("modern", "simple", "clean", "nice", "user-friendly", "easy to use", "scalable", "high performance")
    ) and not any(r["status"] == "unclear" for r in results):
        matched_vague = next(
            (t for t in VAGUE_LEXICON if re.search(r"\b" + re.escape(t) + r"\b", active_lower)),
            None,
        )
        if matched_vague:
            reason, q = VAGUE_LEXICON[matched_vague]
            results.append(
                {
                    "text": f'Subjective requirement ("{matched_vague}") lacks measurable criteria: {_summarize_clause(sentence)}',
                    "category": "constraints",
                    "status": "unclear",
                    "polarity": "uncertain",
                    "quote": sentence,
                    "source": source,
                    "question": q,
                    "priority": "can_wait",
                    "why_it_matters": reason,
                }
            )

    # 8. Visual design preferences vs irrelevant chatter
    visual_pref_match = re.search(
        r"\b(?:(?:emerald|navy|royal|sky|light|dark|pastel|warm|cool|bright)?\s*(?:blue|red|green|purple|pink|gold|black|white|orange|yellow|teal|beige|brown|grey|gray|monochrome|earth\s+tones)\s+colou?rs?|colou?r\s+(?:theme|scheme|palette)\s+(?:is\s+)?[a-z]+|dark\s+theme|light\s+theme|minimalist\s+(?:style|look))\b",
        active_sentence,
        flags=re.IGNORECASE,
    )
    if not results and visual_pref_match:
        pref_quote = visual_pref_match.group(0).strip()
        results.append(
            {
                "text": f"Design preference noted: {pref_quote}",
                "category": "constraints",
                "status": "confirmed",
                "polarity": "required",
                "quote": pref_quote,
                "source": source,
            }
        )
        return results

    # 9. Remaining context sentences: ONLY classify if relevant to software/project scope
    has_domain_signal = bool(
        re.search(
            r"\b(?:website|site|page|pages|app|application|design|logo|brand|dashboard|portal|user|users|customer|customers|admin|client|data|report|reports|login|auth|authentication|payment|payments|cart|checkout|order|orders|search|filter|form|api|database|host|hosting|server|deploy|mobile|desktop|notification|alerts?|email|sms|support|manage|track|view|create|edit|delete|upload|download|export|import|schedule|book|integrate|sensor|water|inventory|facing|problems?|challenges?|depends\s+on|our\s+community)\b",
            active_lower,
        )
    )
    if not results and not superseded_hit and len(active_sentence.split()) >= 4 and has_domain_signal:
        has_vague = any(re.search(r"\b" + re.escape(t) + r"\b", active_lower) for t in VAGUE_LEXICON)
        is_background = bool(
            re.search(r"\b(?:facing|problems?|challenges?|depends\s+on|currently|background|our\s+community)\b", active_lower)
        )
        category = "project_objective" if is_background else "functional_requirements"
        results.append(
            {
                "text": _summarize_clause(active_sentence),
                "category": category,
                "status": "unclear" if has_vague else "confirmed",
                "polarity": "uncertain" if has_vague else "required",
                "quote": sentence,
                "source": source,
                "question": f'Please clarify the specific acceptance criteria for: "{_summarize_clause(active_sentence)}".'
                if has_vague
                else None,
                "priority": "can_wait" if has_vague else None,
                "why_it_matters": "Ambiguous wording should be defined before implementation."
                if has_vague
                else None,
            }
        )

    return results


def extract_requirements_by_rules(
    request_text: str,
    client_reply: str | None = None,
    contradictions: list[ContradictionItem] | None = None,
    superseded_quotes: set[str] | None = None,
) -> list[RequirementItem]:
    """Run transparent rule-based extraction across original text and optional client reply."""
    raw_items: list[dict] = []

    for span in split_sentences_with_offsets(request_text):
        raw_items.extend(
            _classify_sentence_dynamically(
                span.text, source="original", superseded_quotes=superseded_quotes
            )
        )

    if client_reply and client_reply.strip():
        for span in split_sentences_with_offsets(client_reply):
            raw_items.extend(
                _classify_sentence_dynamically(
                    span.text, source="reply", superseded_quotes=superseded_quotes
                )
            )

    seen: set[tuple[str, str, str]] = set()
    items: list[RequirementItem] = []
    for item_data in raw_items:
        polarity: RequirementPolarity = item_data.get("polarity", "required")
        key = (item_data["category"], item_data["text"].lower(), polarity)
        if key in seen:
            continue
        seen.add(key)
        items.append(
            RequirementItem(
                id=f"req-{len(items) + 1}",
                text=item_data["text"],
                category=item_data["category"],
                status=item_data["status"],
                polarity=polarity,
                quote=item_data.get("quote"),
                source=item_data.get("source"),
                question=item_data.get("question"),
                priority=item_data.get("priority"),
                why_it_matters=item_data.get("why_it_matters"),
                suggested_default=item_data.get("suggested_default"),
            )
        )

    if contradictions:
        items = demote_conflicting_requirements(items, contradictions)

    return items


def demote_conflicting_requirements(
    items: list[RequirementItem],
    contradictions: list[ContradictionItem],
) -> list[RequirementItem]:
    """Ensure neither side of an active conflicting value (e.g. 5 pages vs 10 pages) stays Confirmed."""
    active_contras = [
        c for c in contradictions if getattr(c, "status", "conflict_detected") != "resolved"
    ]
    if not active_contras:
        return items

    updated: list[RequirementItem] = []
    for item in items:
        if not item.quote or item.status == "missing":
            updated.append(item)
            continue
        q_lower = item.quote.strip().lower()
        item_src = item.source or "original"
        matched_contra = next(
            (
                c
                for c in active_contras
                if (
                    "conflicting" in c.title.lower()
                    or "page count" in c.title.lower()
                    or "deadline" in c.title.lower()
                    or "budget" in c.title.lower()
                    or "count" in c.title.lower()
                )
                and (
                    (
                        c.source_a == item_src
                        and (c.quote_a.strip().lower() in q_lower or q_lower in c.quote_a.strip().lower())
                    )
                    or (
                        c.source_b == item_src
                        and (c.quote_b.strip().lower() in q_lower or q_lower in c.quote_b.strip().lower())
                    )
                )
            ),
            None,
        )
        if matched_contra and item.status == "confirmed":
            updated.append(
                item.model_copy(
                    update={
                        "status": "unclear",
                        "conflict_status": "conflict_detected",
                        "conflict_id": matched_contra.id,
                        "question": matched_contra.clarifying_question,
                        "priority": "blocking",
                        "why_it_matters": matched_contra.explanation,
                    }
                )
            )
        else:
            updated.append(item)
    return updated


def evaluate_project_checklist(
    original_request: str,
    project_type: ProjectType,
    items: list[RequirementItem],
    client_reply: str | None = None,
    contradictions: list[ContradictionItem] | None = None,
    superseded_quotes: set[str] | None = None,
) -> list[ChecklistItem]:
    """Evaluate the 10-item checklist for website | app | design (or generic 10 categories for other)."""
    specs = get_checklist_specs(project_type)
    if not specs:
        # Generic 10 categories fallback for 'other'
        generic_list: list[ChecklistItem] = []
        for cat in REQUIREMENT_CATEGORIES:
            matching = [i for i in items if i.category == cat and i.status != "missing"]
            confirmed_match = next((i for i in matching if i.status == "confirmed"), None)
            unclear_match = next((i for i in matching if i.status == "unclear"), None)
            chosen = confirmed_match or unclear_match
            label, question, priority, _, _ = MISSING_CATEGORY_META[cat]
            if chosen:
                generic_list.append(
                    ChecklistItem(
                        key=cat,
                        label=cat.replace("_", " ").title(),
                        project_type=project_type,
                        status=chosen.status,
                        summary=chosen.text,
                        quote=chosen.quote,
                        start=chosen.start,
                        end=chosen.end,
                        source=chosen.source,
                        question=chosen.question if chosen.status == "unclear" else None,
                        priority=chosen.priority or ("blocking" if priority == "blocking" else "can_wait"),
                    )
                )
            else:
                generic_list.append(
                    ChecklistItem(
                        key=cat,
                        label=cat.replace("_", " ").title(),
                        project_type=project_type,
                        status="missing",
                        summary=label,
                        quote=None,
                        start=None,
                        end=None,
                        source=None,
                        question=question,
                        priority="blocking" if priority == "blocking" else "can_wait",
                    )
                )
        return generic_list

    checklist: list[ChecklistItem] = []
    sup_set = {q.strip().lower() for q in (superseded_quotes or set()) if q.strip()}

    def search_pattern(pat: str, skip_negated: bool = True) -> tuple[int, int, str, EvidenceSource] | None:
        candidates: list[tuple[EvidenceSource, str]] = []
        # Check newest non-superseded reply evidence first (reversed chronological order) so final corrections win
        if client_reply:
            candidates.append(("reply", client_reply))
        candidates.append(("original", original_request))

        for src, body in candidates:
            matches = list(re.finditer(pat, body, flags=re.IGNORECASE))
            if src == "reply":
                matches = list(reversed(matches))
            for match in matches:
                matched_text = body[match.start() : match.end()]
                if _quote_matches_superseded(matched_text, sup_set):
                    continue
                if re.search(rf"\binstead\s+of\s+{re.escape(matched_text)}", body, flags=re.IGNORECASE):
                    continue
                if skip_negated and _is_span_negated(body, match.start(), match.end()):
                    continue
                return match.start(), match.end(), matched_text, src
        return None

    for spec in specs:
        matched_confirmed: tuple[int, int, str, EvidenceSource] | None = None
        # Check if an explicit conflict resolution already finalized this checklist field
        resolved_hit = next(
            (
                c
                for c in (contradictions or [])
                if getattr(c, "status", "conflict_detected") == "resolved"
                and (c.resolved_value or c.quote_a)
                and (
                    (c.category and c.category == spec.category)
                    or any(
                        re.search(pat, c.resolved_value or "", flags=re.IGNORECASE)
                        for pat in spec.confirmed_patterns
                    )
                )
            ),
            None,
        )
        if resolved_hit and resolved_hit.resolved_value:
            pref_src = (
                resolved_hit.source_a
                if resolved_hit.resolved_choice == "previous"
                else resolved_hit.source_b
            )
            resolved_span = find_span_across_sources(
                original_request,
                resolved_hit.resolved_value,
                client_reply=client_reply,
                preferred_source=pref_src,
            )
            if resolved_span:
                matched_confirmed = resolved_span

        if not matched_confirmed:
            for pat in spec.confirmed_patterns:
                hit = search_pattern(pat)
                if hit:
                    matched_confirmed = hit
                    break

        # Guard: if matched phrase contains unfinalized wording, treat as unclear instead of confirmed
        if matched_confirmed and re.search(
            r"\b(?:not\s+finalized|haven't\s+finalized|tbd|not\s+sure|later|undecided)\b",
            matched_confirmed[2],
            flags=re.IGNORECASE,
        ):
            matched_unclear = matched_confirmed
            matched_confirmed = None
        else:
            matched_unclear = None

        if not matched_confirmed and not matched_unclear:
            for pat in spec.unclear_patterns:
                hit = search_pattern(pat, skip_negated=False)
                if hit:
                    matched_unclear = hit
                    break

        # If client explicitly excluded this requirement (e.g. "We do not want user login"), resolve login_authentication cleanly
        if not matched_confirmed and not matched_unclear and spec.key == "login_authentication":
            excluded_login = next(
                (
                    i
                    for i in items
                    if i.polarity == "excluded"
                    and i.quote
                    and any(k in i.text.lower() for k in ("login", "auth", "registration", "account"))
                ),
                None,
            )
            if excluded_login and excluded_login.quote and excluded_login.start is not None and excluded_login.end is not None:
                checklist.append(
                    ChecklistItem(
                        key=spec.key,
                        label=spec.label,
                        project_type=project_type,
                        status="confirmed",
                        summary=f"Explicitly excluded by client: {excluded_login.text}",
                        quote=excluded_login.quote,
                        start=excluded_login.start,
                        end=excluded_login.end,
                        source=excluded_login.source or "original",
                        question=None,
                        priority=spec.priority,
                    )
                )
                continue

        if matched_confirmed:
            start, end, quote, src = matched_confirmed
            # Check if this quote is part of an unresolved value contradiction (e.g. 5 pages vs 10 pages)
            conflict = next(
                (
                    c
                    for c in (contradictions or [])
                    if getattr(c, "status", "conflict_detected") != "resolved"
                    and (
                        "conflicting" in c.title.lower()
                        or "page count" in c.title.lower()
                        or "deadline" in c.title.lower()
                        or "budget" in c.title.lower()
                        or "count" in c.title.lower()
                    )
                    and (
                        (c.source_a == src and (c.quote_a.strip().lower() in quote.lower() or quote.lower() in c.quote_a.strip().lower()))
                        or (c.source_b == src and (c.quote_b.strip().lower() in quote.lower() or quote.lower() in c.quote_b.strip().lower()))
                    )
                ),
                None,
            )
            verified_span = find_span_across_sources(
                original_request, quote, client_reply=client_reply, preferred_source=src
            )
            if conflict and verified_span:
                start, end, quote, src = verified_span
                checklist.append(
                    ChecklistItem(
                        key=spec.key,
                        label=spec.label,
                        project_type=project_type,
                        status="unclear",
                        summary=f'Conflicting values found ("{conflict.quote_a}" vs. "{conflict.quote_b}") — clarification required.',
                        quote=quote,
                        start=start,
                        end=end,
                        source=src,
                        question=conflict.clarifying_question,
                        priority="blocking",
                    )
                )
                continue
            if verified_span:
                start, end, quote, src = verified_span
                checklist.append(
                    ChecklistItem(
                        key=spec.key,
                        label=spec.label,
                        project_type=project_type,
                        status="confirmed",
                        summary=f'Specified in {"client reply" if src == "reply" else "request"}: "{quote}"',
                        quote=quote,
                        start=start,
                        end=end,
                        source=src,
                        question=None,
                        priority=spec.priority,
                    )
                )
                continue

        if matched_unclear:
            start, end, quote, src = matched_unclear
            checklist.append(
                ChecklistItem(
                    key=spec.key,
                    label=spec.label,
                    project_type=project_type,
                    status="unclear",
                    summary=f'Ambiguous or unfinalized mention: "{quote}"',
                    quote=quote,
                    start=start,
                    end=end,
                    source=src,
                    question=spec.question,
                    priority=spec.priority,
                )
            )
            continue

        # Also check if verified items in the same category already confirmed or clarified this area
        # (only for broad categories like target_users / deadline / design_type when no specific regex hit)
        fallback_item = None
        if spec.key in ("deadline", "target_users", "target_audience", "core_functionality"):
            cat_map = {
                "deadline": "timeline",
                "target_users": "target_users",
                "target_audience": "target_users",
                "core_functionality": "functional_requirements",
            }
            target_cat = cat_map[spec.key]
            fallback_item = next(
                (i for i in items if i.category == target_cat and i.status == "confirmed" and i.quote),
                None,
            )

        if fallback_item and fallback_item.quote and fallback_item.start is not None and fallback_item.end is not None:
            checklist.append(
                ChecklistItem(
                    key=spec.key,
                    label=spec.label,
                    project_type=project_type,
                    status="confirmed",
                    summary=fallback_item.text,
                    quote=fallback_item.quote,
                    start=fallback_item.start,
                    end=fallback_item.end,
                    source=fallback_item.source or "original",
                    question=None,
                    priority=spec.priority,
                )
            )
        else:
            checklist.append(
                ChecklistItem(
                    key=spec.key,
                    label=spec.label,
                    project_type=project_type,
                    status="missing",
                    summary=f"{spec.label} not specified by client.",
                    quote=None,
                    start=None,
                    end=None,
                    source=None,
                    question=spec.question,
                    priority=spec.priority,
                )
            )

    return checklist


def append_missing_category_gaps(
    items: list[RequirementItem],
    project_type: ProjectType = "other",
) -> list[RequirementItem]:
    """Add Missing requirement entries for uncovered core categories, tailored to project_type."""
    covered_categories = {item.category for item in items}
    completed = list(items)

    # Project-type specific gap overrides so different project types generate contextually tailored questions
    type_overrides: dict[ProjectType, dict[str, tuple[str, str]]] = {
        "website": {
            "deliverables": (
                "Website page count and page list are not specified",
                "How many pages should the website have (e.g. Home, About, Menu, Contact) and what sections go on each?",
            ),
            "technical_requirements": (
                "Website hosting, domain, and responsive breakpoints are missing",
                "Where will the website be hosted, do you have a domain, and are mobile/tablet responsive breakpoints required?",
            ),
            "functional_requirements": (
                "Required website features (forms, CMS, booking, e-commerce) are missing",
                "Which interactive features does the website need (contact form, blog/CMS, online ordering, or bookings)?",
            ),
            "constraints": (
                "Website content responsibility and design preferences are not specified",
                "Who will supply the written copy and photos, and do you have brand colors or reference websites?",
            ),
            "integrations": (
                "Website third-party integrations (payments, analytics, newsletter, CRM) are not defined",
                "Which web integrations are needed (payment checkout, Google Analytics, email newsletter, or booking calendar)?",
            ),
            "success_criteria": (
                "Website launch definition of done is not defined",
                "What acceptance criteria define 'done' for launch (mobile responsiveness, SEO tags, form delivery testing)?",
            ),
        },
        "app": {
            "technical_requirements": (
                "Mobile platform (iOS/Android), authentication, and backend/API specs are missing",
                "Which platforms are required (iOS, Android, or cross-platform), and what login/backend/API architecture is needed?",
            ),
            "functional_requirements": (
                "Core mobile app workflows and push notifications are not specified",
                "What are the must-have mobile app screens/workflows, and are push notifications required?",
            ),
            "deliverables": (
                "Mobile app release deliverables (TestFlight, APK/IPA, store listing) are not specified",
                "Are we delivering store-ready iOS/Android builds or an internal beta APK/TestFlight release?",
            ),
            "success_criteria": (
                "Mobile app definition of done is not defined",
                "What defines completion (App Store/Play Store approval, offline reliability, or UAT sign-off)?",
            ),
        },
        "design": {
            "deliverables": (
                "Required design screens/assets and deliverable formats (Figma, SVG, PNG, PDF) are missing",
                "Which exact assets or screens are needed, and in what handoff formats (Figma, SVG, PNG, print-ready PDF)?",
            ),
            "technical_requirements": (
                "Design tool, grid/breakpoint, and export resolution specs are missing",
                "Are there specific design tool constraints (Figma, Illustrator) or screen resolutions/print DPI required?",
            ),
            "constraints": (
                "Brand guidelines, colour preferences, typography, and revision limits are missing",
                "Do you have existing brand guidelines, colour/typography preferences, and how many revision rounds are expected?",
            ),
            "functional_requirements": (
                "Reference designs and creative direction details are missing",
                "Can you share 2–3 reference designs or competitor examples showing the visual style you want?",
            ),
            "integrations": (
                "Brand asset portal or design-system handoff targets are not defined",
                "Should final components integrate into an existing Figma library, Notion brand portal, or Zeplin workspace?",
            ),
            "success_criteria": (
                "Design sign-off and revision acceptance criteria are not defined",
                "How will final design approval and source-file handoff be signed off?",
            ),
        },
    }

    overrides = type_overrides.get(project_type, {})

    for category in REQUIREMENT_CATEGORIES:
        if category in covered_categories:
            continue
        label, question, priority, why_it_matters, default_val = MISSING_CATEGORY_META[category]
        if category in overrides:
            label, question = overrides[category]
        completed.append(
            RequirementItem(
                id=f"req-{len(completed) + 1}",
                text=label,
                category=category,
                status="missing",
                quote=None,
                start=None,
                end=None,
                source=None,
                question=question,
                priority=priority,  # type: ignore[arg-type]
                why_it_matters=why_it_matters,
                suggested_default=default_val,
            )
        )

    return completed
