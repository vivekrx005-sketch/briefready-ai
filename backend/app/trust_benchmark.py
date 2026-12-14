"""Built-in 20-request Trust Report benchmark executing the real BriefReady pipeline.

Never fabricates scores or hardcodes 100% verification. Every case runs through
project-type detection, extraction, verbatim evidence validation, contradiction
detection, checklist evaluation, and readiness scoring.
"""

import time
from dataclasses import dataclass

from app.analyzer import build_complete_analysis, process_client_reply
from app.schemas import (
    BenchmarkCaseResult,
    ProjectType,
    TrustBenchmarkResponse,
)


@dataclass(frozen=True)
class BenchmarkSampleCase:
    id: str
    title: str
    category: str
    request_text: str
    expected_project_type: ProjectType
    client_reply: str | None = None
    min_contradictions: int = 0
    min_vague: int = 0
    min_missing: int = 0
    expect_reply_promotions: int = 0
    min_superseded: int = 0
    required_confirmed_substrings: tuple[str, ...] = ()
    forbidden_confirmed_substrings: tuple[str, ...] = ()
    required_excluded_substrings: tuple[str, ...] = ()


BENCHMARK_CASES: tuple[BenchmarkSampleCase, ...] = (
    BenchmarkSampleCase(
        id="TC-01",
        title="AquaShare Community Water App",
        category="app + contradictions + missing specs",
        request_text=(
            "We manage a residential community with 1,200 families across 8 apartment blocks in Bengaluru. "
            "We want an application to manage our water supply from municipal connections, borewells, and private tankers.\n\n"
            "Residents should be able to view water availability, report leakage, and understand their daily consumption. "
            "The apartment management team should monitor water tank levels, track tanker deliveries, and receive alerts when water levels become low.\n\n"
            "We also want the system to predict water shortages at least 7 days in advance using AI. "
            "The application should work even in basement areas where internet connectivity is poor.\n\n"
            "We need individual consumption reports for residents, but we do not want a complicated registration process. "
            "We want to avoid expensive IoT sensors and high monthly cloud charges.\n\n"
            "The application should be ready within 15 days. Our total budget is ₹40,000. "
            "We have not finalized the sensor specifications, measurement method, payment process, or maintenance responsibilities."
        ),
        expected_project_type="app",
        min_contradictions=2,
        min_vague=3,
    ),
    BenchmarkSampleCase(
        id="TC-02",
        title="Bakery Website + Client Reply Loop",
        category="website + client reply",
        request_text="Build a website for my bakery.",
        client_reply="The website should have five pages and must be completed by 20 January 2027.",
        expected_project_type="website",
        expect_reply_promotions=2,
    ),
    BenchmarkSampleCase(
        id="TC-03",
        title="Vague Mobile App Request",
        category="app + vague",
        request_text="Build a mobile app with a simple interface.",
        expected_project_type="app",
        min_vague=1,
        min_missing=5,
    ),
    BenchmarkSampleCase(
        id="TC-04",
        title="Vague Website Request",
        category="website + vague",
        request_text="Build a website with a simple interface.",
        expected_project_type="website",
        min_vague=1,
        min_missing=5,
    ),
    BenchmarkSampleCase(
        id="TC-05",
        title="Modern Brand Identity Design",
        category="design + vague",
        request_text="Create a modern brand identity.",
        expected_project_type="design",
        min_vague=1,
        min_missing=5,
    ),
    BenchmarkSampleCase(
        id="TC-06",
        title="Salon Booking Web Portal",
        category="website + clear budget/timeline",
        request_text=(
            "We manage 50 salon customers and want a web portal so customers should be able to "
            "book appointments and receive email reminders. Ready within 3 weeks. "
            "Our total budget is $8,500."
        ),
        expected_project_type="website",
    ),
    BenchmarkSampleCase(
        id="TC-07",
        title="Static vs. E-Commerce Website Conflict",
        category="website + contradiction",
        request_text=(
            "Build a simple single-page static website with e-commerce checkout, user accounts, "
            "and 12 pages ASAP with unlimited revisions."
        ),
        expected_project_type="website",
        min_contradictions=2,
        min_vague=2,
    ),
    BenchmarkSampleCase(
        id="TC-08",
        title="Cross-Platform Gym Mobile App",
        category="app + well-scoped",
        request_text=(
            "We need a mobile app for iOS and Android for 500 gym members with phone OTP login, "
            "push notifications, and a Firebase backend. Ready within 6 weeks. Budget is $12,000."
        ),
        expected_project_type="app",
    ),
    BenchmarkSampleCase(
        id="TC-09",
        title="Dual Native App vs. Tight Budget Conflict",
        category="app + contradiction",
        request_text=(
            "Build both iOS and Android native apps for delivery drivers within 10 days on a cheap low budget."
        ),
        expected_project_type="app",
        min_contradictions=1,
        min_vague=1,
    ),
    BenchmarkSampleCase(
        id="TC-10",
        title="Fintech UI/UX Design System",
        category="design + well-scoped",
        request_text=(
            "Design a mobile UI/UX design system in Figma for fintech customers with 8 screens, "
            "SVG and PDF formats, navy blue and gold colour palette, Inter typography, and 2 revision rounds "
            "by 15 March 2027."
        ),
        expected_project_type="design",
    ),
    BenchmarkSampleCase(
        id="TC-11",
        title="Brand Scratch vs. Strict Guidelines Conflict",
        category="design + contradiction",
        request_text=(
            "Create a brand identity from scratch with a completely new look, and must match existing "
            "guidelines strictly, delivered quickly with unlimited revisions."
        ),
        expected_project_type="design",
        min_contradictions=2,
        min_vague=1,
    ),
    BenchmarkSampleCase(
        id="TC-12",
        title="Restaurant Website + Client Reply",
        category="website + client reply",
        request_text="Need a website for my restaurant.",
        client_reply=(
            "It needs six pages, mobile responsive layout, hosted on Vercel, "
            "and customers should be able to view our menu. Budget is $2,500."
        ),
        expected_project_type="website",
        expect_reply_promotions=2,
    ),
    BenchmarkSampleCase(
        id="TC-13",
        title="Student Study App + Client Reply",
        category="app + client reply",
        request_text="We want a mobile app for student study groups.",
        client_reply=(
            "Support Android and iOS, use email/password login, and send push notifications before exams. "
            "Target launch by 10 April 2027."
        ),
        expected_project_type="app",
        expect_reply_promotions=2,
    ),
    BenchmarkSampleCase(
        id="TC-14",
        title="Coffee Shop Logo + Client Reply",
        category="design + client reply",
        request_text="Need a logo design for our coffee shop.",
        client_reply=(
            "Deliverable formats should be SVG, PNG, and Figma with 3 revision rounds and earth tones colour palette."
        ),
        expected_project_type="design",
        expect_reply_promotions=2,
    ),
    BenchmarkSampleCase(
        id="TC-15",
        title="Offline Mode vs. Real-Time Push Conflict",
        category="app + contradiction",
        request_text=(
            "Build an Android mobile app that works in completely offline mode, "
            "and sends real-time push notifications to customers."
        ),
        expected_project_type="app",
        min_contradictions=1,
        min_vague=1,
    ),
    BenchmarkSampleCase(
        id="TC-16",
        title="Ambiguous Operations Workflow Request",
        category="ambiguous / other",
        request_text=(
            "We need help organizing our internal warehouse inventory workflow and reducing manual spreadsheets."
        ),
        expected_project_type="other",
        min_missing=5,
    ),
    BenchmarkSampleCase(
        id="TC-17",
        title="Ultra-Vague Startup Website",
        category="website + missing info",
        request_text=(
            "Build a modern, user-friendly website quickly. Should be fast, scalable, and affordable with nice features."
        ),
        expected_project_type="website",
        min_vague=5,
        min_missing=4,
    ),
    BenchmarkSampleCase(
        id="TC-18",
        title="Clinic Portal with Unfinalized Specs",
        category="website + unfinalized",
        request_text=(
            "Build a web portal for 200 clinic patients to book appointments. "
            "We have not finalized the payment gateway or SMS API yet, and we will send the copy later."
        ),
        expected_project_type="website",
        min_vague=1,
    ),
    BenchmarkSampleCase(
        id="TC-19",
        title="College Event Ticketing Mobile App",
        category="app + detailed",
        request_text=(
            "We want an iOS and Android mobile app for college event organizers so students should be able to "
            "scan QR tickets and receive event alerts. Budget is ₹75,000 and ready within 4 weeks."
        ),
        expected_project_type="app",
    ),
    BenchmarkSampleCase(
        id="TC-20",
        title="Skincare Packaging & Logo Suite",
        category="design + detailed",
        request_text=(
            "Design product packaging and logo suite for organic skincare customers, "
            "4 mockups in Adobe Illustrator and print-ready PDF, budget $3,000, ready within 3 weeks."
        ),
        expected_project_type="design",
    ),
    BenchmarkSampleCase(
        id="TC-21",
        title="Budget Supersession Chain (₹36k -> ₹48k -> ₹55k)",
        category="superseded + client reply",
        request_text="Build a website for my bakery. The budget is ₹36,000.",
        client_reply=(
            "Correction: budget is ₹48,000 instead of ₹36,000.\n\n"
            "Updated budget: our final approved budget is ₹55,000."
        ),
        expected_project_type="website",
        min_superseded=2,
        required_confirmed_substrings=("₹55,000",),
        forbidden_confirmed_substrings=("36,000", "48,000"),
    ),
    BenchmarkSampleCase(
        id="TC-22",
        title="Deadline Supersession Chain (12 Mar -> 28 Mar -> 5 Apr)",
        category="superseded + client reply",
        request_text="Build a website for my bakery. Deadline: 12 March 2027.",
        client_reply=(
            "Correction: deadline is 28 March 2027 instead of 12 March 2027.\n\n"
            "Updated deadline: 5 April 2027."
        ),
        expected_project_type="website",
        min_superseded=2,
        required_confirmed_substrings=("5 April 2027",),
        forbidden_confirmed_substrings=("12 March", "28 March"),
    ),
    BenchmarkSampleCase(
        id="TC-23",
        title="Page Count Supersession (Five -> Eight Pages)",
        category="superseded + client reply",
        request_text="Build a website for my bakery. It should have five pages.",
        client_reply="Correction: make it eight pages instead of five pages.",
        expected_project_type="website",
        min_superseded=1,
        required_confirmed_substrings=("eight pages",),
        forbidden_confirmed_substrings=("five pages",),
    ),
    BenchmarkSampleCase(
        id="TC-24",
        title="Platform Supersession (Android & iOS -> iOS Only)",
        category="superseded + exclusion",
        request_text="Build a mobile app for Android and iOS.",
        client_reply="Correction: switch to iOS only instead of Android and iOS.",
        expected_project_type="app",
        min_superseded=1,
        required_confirmed_substrings=("ios only",),
        forbidden_confirmed_substrings=("android and ios",),
        required_excluded_substrings=("android",),
    ),
    BenchmarkSampleCase(
        id="TC-25",
        title="Single-Step Budget Correction (₹30k -> ₹45k)",
        category="superseded + client reply",
        request_text="Build a salon website. The budget is ₹30,000.",
        client_reply="Correction: our final approved budget is ₹45,000 instead of ₹30,000.",
        expected_project_type="website",
        min_superseded=1,
        required_confirmed_substrings=("₹45,000",),
        forbidden_confirmed_substrings=("30,000",),
    ),
    BenchmarkSampleCase(
        id="TC-26",
        title="Ambiguous Budget Conflict Preserved",
        category="contradiction + client reply",
        request_text="Build a website for my bakery. The budget is ₹30,000.",
        client_reply="Our budget is ₹45,000.",
        expected_project_type="website",
        min_contradictions=1,
        forbidden_confirmed_substrings=("45,000", "30,000"),
    ),
    BenchmarkSampleCase(
        id="TC-27",
        title="Revision Limit Supersession (2 -> 4 Revisions)",
        category="design + superseded",
        request_text="Design a brand identity and logo with 2 revisions.",
        client_reply="Correction: revised scope includes 4 revisions instead of 2 revisions.",
        expected_project_type="design",
        min_superseded=1,
        required_confirmed_substrings=("4 revisions",),
        forbidden_confirmed_substrings=("2 revisions",),
    ),
    BenchmarkSampleCase(
        id="TC-28",
        title="Explicit Payments & Login Exclusion",
        category="website + negation",
        request_text="We need a website for our bakery. We do not want online payments or user login. The budget is ₹30,000.",
        expected_project_type="website",
        required_excluded_substrings=("payments", "login"),
        forbidden_confirmed_substrings=("online payments integration", "user login required"),
    ),
    BenchmarkSampleCase(
        id="TC-29",
        title="Contrast Clause: Login Required, No Payments",
        category="website + clause negation",
        request_text="Build a website for our bakery. We need login but no online payments.",
        expected_project_type="website",
        required_confirmed_substrings=("login",),
        required_excluded_substrings=("payments",),
    ),
    BenchmarkSampleCase(
        id="TC-30",
        title="No Android App, Only iOS",
        category="app + clause negation",
        request_text="Build a delivery mobile app. No Android app, only iOS.",
        expected_project_type="app",
        required_confirmed_substrings=("ios",),
        required_excluded_substrings=("android",),
    ),
    BenchmarkSampleCase(
        id="TC-31",
        title="Negated Website Turned Into Mobile App",
        category="app + project-type negation",
        request_text="We do not want a website. We need a mobile app for bakery deliveries.",
        expected_project_type="app",
        required_excluded_substrings=("website",),
    ),
    BenchmarkSampleCase(
        id="TC-32",
        title="Uncertain Login Requirement Held",
        category="website + uncertain",
        request_text="Build a website for our bakery. We have not decided whether login is needed.",
        expected_project_type="website",
        forbidden_confirmed_substrings=("login is needed", "login required"),
    ),
    BenchmarkSampleCase(
        id="TC-33",
        title="Optional Future Login Feature",
        category="website + optional future",
        request_text="Build a website for my bakery. We don't need login now, but may add it later.",
        expected_project_type="website",
        forbidden_confirmed_substrings=("login required",),
    ),
    BenchmarkSampleCase(
        id="TC-34",
        title="Not Only Login But Also Payments",
        category="app + positive inversion",
        request_text="Build an e-commerce mobile app. Not only login but also payment integration is required.",
        expected_project_type="app",
        required_confirmed_substrings=("login",),
    ),
    BenchmarkSampleCase(
        id="TC-35",
        title="Business Context Bakery != Target Audience",
        category="website + semantic audience",
        request_text="Build a website for my bakery.",
        expected_project_type="website",
        min_missing=6,
        forbidden_confirmed_substrings=("target users & audience: my bakery",),
    ),
    BenchmarkSampleCase(
        id="TC-36",
        title="Bakery Website With Local Customers Audience",
        category="website + explicit audience",
        request_text="Build a website for my bakery so local customers can order cakes.",
        expected_project_type="website",
        required_confirmed_substrings=("local customers",),
    ),
    BenchmarkSampleCase(
        id="TC-37",
        title="Content Responsibility Synonym: Supply Images",
        category="website + reply synonym",
        request_text="Build a website for my bakery.",
        client_reply="Our team will supply images and written copy.",
        expected_project_type="website",
        expect_reply_promotions=1,
        required_confirmed_substrings=("supply",),
    ),
    BenchmarkSampleCase(
        id="TC-38",
        title="Content Responsibility Synonym: Website Copy",
        category="website + reply synonym",
        request_text="Build a website for my bakery.",
        client_reply="I'll send you the website copy.",
        expected_project_type="website",
        expect_reply_promotions=1,
        required_confirmed_substrings=("website copy",),
    ),
    BenchmarkSampleCase(
        id="TC-39",
        title="Irrelevant Aesthetic Preference Isolated",
        category="website + irrelevant reply",
        request_text="Build a website for my bakery.",
        client_reply="I like green mountains and morning coffee.",
        expected_project_type="website",
        expect_reply_promotions=0,
    ),
    BenchmarkSampleCase(
        id="TC-40",
        title="Short Deadline Correction Without Year (12 Mar -> 5 Apr)",
        category="website + superseded dates",
        request_text="Build a bakery website due 12 March.",
        client_reply="Correction: 28 March instead of 12 March.\n\nActually, make it 5 April.",
        expected_project_type="website",
        min_superseded=2,
        required_confirmed_substrings=("5 april",),
        forbidden_confirmed_substrings=("12 march", "28 march"),
    ),
    BenchmarkSampleCase(
        id="TC-41",
        title="Explicit Feature Replacement (Replace X With Y)",
        category="website + feature supersession",
        request_text="Build a bakery website with static gallery.",
        client_reply="Correction: replace static gallery with live cake customizer.",
        expected_project_type="website",
        min_superseded=1,
        forbidden_confirmed_substrings=("deliverable scope size: static gallery",),
    ),
    BenchmarkSampleCase(
        id="TC-42",
        title="Multi-Round Bakery Full Flow (Budget + Content + Exclusions)",
        category="website + multi-reply",
        request_text="Build a website for my bakery.",
        client_reply=(
            "The website should have five pages and must be completed by 20 January 2027.\n\n"
            "Our budget is ₹75,000. We will provide all website text and photos.\n\n"
            "We do not want online payments or user login."
        ),
        expected_project_type="website",
        expect_reply_promotions=4,
        required_confirmed_substrings=("five pages", "20 january 2027", "₹75,000"),
        required_excluded_substrings=("payments", "login"),
    ),
    BenchmarkSampleCase(
        id="TC-43",
        title="Page Count Contradiction (Five vs Ten Without Correction)",
        category="contradiction + reply",
        request_text="Website should have five pages.",
        client_reply="Website should have ten pages instead of five.",
        expected_project_type="website",
        min_contradictions=1,
        forbidden_confirmed_substrings=("five pages", "ten pages"),
    ),
    BenchmarkSampleCase(
        id="TC-44",
        title="Mobile App Push Notification & Offline Risk",
        category="app + vague + risk",
        request_text="Build an offline-first courier mobile app with push notifications for local drivers, cheap budget.",
        expected_project_type="app",
        min_vague=1,
        required_confirmed_substrings=("drivers",),
    ),
    BenchmarkSampleCase(
        id="TC-45",
        title="SaaS UI/UX Design Kit Request",
        category="design + ui/ux",
        request_text="Design a SaaS analytics UI/UX in Figma for founders, dark theme, 10 screens, 3 revisions, SVG and PNG formats.",
        expected_project_type="design",
        required_confirmed_substrings=("10 screens", "3 revisions"),
    ),
    BenchmarkSampleCase(
        id="TC-46",
        title="Design Brand Kit Ambiguous Colors & Fonts",
        category="design + reply",
        request_text="Create a brand identity and logo for our tea brand.",
        client_reply="Use warm earth tones, serif typography, and deliver Figma plus print-ready PDF by 15 February 2027.",
        expected_project_type="design",
        expect_reply_promotions=2,
        required_confirmed_substrings=("15 february 2027",),
    ),
    BenchmarkSampleCase(
        id="TC-47",
        title="Healthcare Appointment App Conflict",
        category="app + contradiction",
        request_text="Build a React Native healthcare app for 300 patients with simple interface and all features ready within 5 days, budget $500.",
        expected_project_type="app",
        min_contradictions=1,
        min_vague=1,
    ),
    BenchmarkSampleCase(
        id="TC-48",
        title="Hosting Correction (WordPress -> Vercel)",
        category="website + superseded hosting",
        request_text="Build a 4-page marketing website hosted on WordPress.",
        client_reply="Updated platform: host on Vercel instead of WordPress.",
        expected_project_type="website",
        min_superseded=1,
        required_confirmed_substrings=("vercel",),
        forbidden_confirmed_substrings=("wordpress",),
    ),
    BenchmarkSampleCase(
        id="TC-49",
        title="USD to INR Currency Replacement",
        category="website + currency correction",
        request_text="Build a dental clinic website. Budget is $1,500.",
        client_reply="Correction: final approved budget is ₹1,25,000 instead of $1,500.",
        expected_project_type="website",
        min_superseded=1,
        required_confirmed_substrings=("₹1,25,000",),
        forbidden_confirmed_substrings=("1,500",),
    ),
    BenchmarkSampleCase(
        id="TC-50",
        title="Internal Workflow Automation (Other Category)",
        category="other + operations",
        request_text="Automate monthly invoice reconciliation across our warehouse spreadsheets with Excel export by 30 November 2026.",
        expected_project_type="other",
        required_confirmed_substrings=("30 november 2026",),
    ),
    BenchmarkSampleCase(
        id="TC-51",
        title="E-Commerce Bakery Ordering Website",
        category="website + ordering",
        request_text="Build an e-commerce website for shoppers to order artisan breads, hosted on Shopify, deadline 18 August 2027, budget ₹90,000.",
        expected_project_type="website",
        required_confirmed_substrings=("shoppers", "₹90,000", "18 august 2027"),
    ),
    BenchmarkSampleCase(
        id="TC-52",
        title="Dual Platform Fitness App With Revision Correction",
        category="app + design + superseded",
        request_text="Build an iOS and Android fitness tracker app for gym members. Include 1 revision and budget ₹85,000.",
        client_reply="Correction: include 3 revisions instead of 1 revision. Deadline is 10 May 2027.",
        expected_project_type="app",
        min_superseded=1,
        required_confirmed_substrings=("3 revisions", "10 may 2027", "₹85,000"),
        forbidden_confirmed_substrings=("1 revision",),
    ),
)


def _verify_quote_invariants(
    original_request: str,
    client_reply: str | None,
    items: list,
    contradictions: list,
) -> list[str]:
    """Check that every Confirmed item and Contradiction has exact verbatim offsets."""
    failures: list[str] = []
    for item in items:
        if item.status == "confirmed":
            if not item.quote or item.start is None or item.end is None:
                failures.append(f"Confirmed item '{item.text}' lacked quote/offsets.")
                continue
            target_text = (
                client_reply
                if item.source == "reply" and client_reply is not None
                else original_request
            )
            sliced = target_text[item.start : item.end]
            if sliced != item.quote:
                failures.append(
                    f"Offset mismatch for '{item.quote}': sliced {sliced!r}."
                )
        elif item.status == "missing" and item.quote is not None:
            failures.append(f"Missing item '{item.text}' should not have a quote.")

    for contra in contradictions:
        src_a = client_reply if contra.source_a == "reply" and client_reply else original_request
        src_b = client_reply if contra.source_b == "reply" and client_reply else original_request
        if contra.quote_a not in src_a or contra.quote_b not in src_b:
            failures.append(f"Contradiction '{contra.title}' lacked verbatim quotes.")

    return failures


def run_trust_benchmark(provider: str = "demo") -> TrustBenchmarkResponse:
    """Execute all 20 sample requests through the real BriefReady analysis & validation pipeline."""
    started = time.perf_counter()
    results: list[BenchmarkCaseResult] = []
    total_claims = 0
    total_verified = 0
    total_rejected = 0
    readiness_sum = 0

    for case in BENCHMARK_CASES:
        failures: list[str] = []

        if case.client_reply:
            reply_res = process_client_reply(
                original_request=case.request_text,
                client_reply=case.client_reply,
                provider_override=provider,
            )
            analysis = reply_res.analysis
            if (
                case.expect_reply_promotions > 0
                and len(reply_res.moved_to_confirmed) < case.expect_reply_promotions
            ):
                failures.append(
                    f"Expected >= {case.expect_reply_promotions} reply promotions, got {len(reply_res.moved_to_confirmed)}."
                )
            if not analysis.contradictions and reply_res.after_score < reply_res.before_score:
                failures.append(
                    f"Expected readiness not to decrease after valid reply ({reply_res.before_score} -> {reply_res.after_score})."
                )
        else:
            analysis = build_complete_analysis(
                case.request_text,
                provider_override=provider,
            )

        if len(analysis.superseded_items) < case.min_superseded:
            failures.append(
                f"Expected >= {case.min_superseded} superseded items, got {len(analysis.superseded_items)}."
            )

        active_confirmed_req = [
            i.text.lower()
            for i in analysis.items
            if i.status == "confirmed" and getattr(i, "polarity", "required") != "excluded"
        ]
        active_confirmed_chk = [
            f"{c.summary} {c.quote or ''}".lower()
            for c in analysis.checklist
            if c.status == "confirmed"
        ]
        active_excluded_req = [
            i.text.lower()
            for i in analysis.items
            if i.status == "confirmed" and getattr(i, "polarity", "required") == "excluded"
        ]

        for req_sub in case.required_confirmed_substrings:
            sub_low = req_sub.lower()
            if not any(sub_low in t for t in active_confirmed_req + active_confirmed_chk):
                failures.append(f"Expected active confirmed scope to include '{req_sub}'.")

        for forb_sub in case.forbidden_confirmed_substrings:
            sub_low = forb_sub.lower()
            if any(sub_low in t for t in active_confirmed_req):
                failures.append(f"Forbidden/superseded text remained in active confirmed scope: '{forb_sub}'.")

        for excl_sub in case.required_excluded_substrings:
            sub_low = excl_sub.lower()
            if not any(sub_low in t for t in active_excluded_req):
                failures.append(f"Expected explicit exclusion containing '{excl_sub}'.")

        if analysis.detected_project_type != case.expected_project_type:
            failures.append(
                f"Expected project type '{case.expected_project_type}', got '{analysis.detected_project_type}'."
            )

        if len(analysis.contradictions) < case.min_contradictions:
            failures.append(
                f"Expected >= {case.min_contradictions} contradictions, got {len(analysis.contradictions)}."
            )

        if len(analysis.vague_phrases) < case.min_vague:
            failures.append(
                f"Expected >= {case.min_vague} vague phrases, got {len(analysis.vague_phrases)}."
            )

        if analysis.readiness.missing_count < case.min_missing:
            failures.append(
                f"Expected >= {case.min_missing} missing items, got {analysis.readiness.missing_count}."
            )

        if not (0 <= analysis.readiness.score <= 100):
            failures.append(f"Readiness score out of bounds: {analysis.readiness.score}.")

        failures.extend(
            _verify_quote_invariants(
                case.request_text,
                case.client_reply,
                analysis.items,
                analysis.contradictions,
            )
        )

        # Verify Trust Report invariant: every verified claim has quote, every rejected claim has reason
        for vc in analysis.trust_report.verified_claims:
            if not vc.quote:
                failures.append(f"Verified claim '{vc.claim_text}' missing quote.")
        for rc in analysis.trust_report.rejected_claims:
            if not rc.reason:
                failures.append(f"Rejected claim '{rc.claim_text}' missing reason.")

        passed = len(failures) == 0
        tr = analysis.trust_report
        total_claims += tr.total_claims_checked
        total_verified += tr.verified_claims_count
        total_rejected += tr.rejected_claims_count
        readiness_sum += analysis.readiness.score

        preview = case.request_text.replace("\n", " ").strip()
        if len(preview) > 110:
            preview = preview[:107].rstrip() + "..."

        checks_parts = [
            f"Type={analysis.detected_project_type}",
            f"Readiness={analysis.readiness.score}%",
            f"Verified={tr.verified_claims_count}/{tr.total_claims_checked}",
        ]
        if case.client_reply:
            checks_parts.append("ReplyLoop=OK" if passed else "ReplyLoop=Check")
        if analysis.contradictions:
            checks_parts.append(f"Conflicts={len(analysis.contradictions)}")

        results.append(
            BenchmarkCaseResult(
                id=case.id,
                title=case.title,
                category=case.category,
                request_preview=preview,
                has_reply=bool(case.client_reply),
                detected_project_type=analysis.detected_project_type,
                expected_project_type=case.expected_project_type,
                readiness_score=analysis.readiness.score,
                confirmed_count=analysis.readiness.confirmed_count,
                unclear_count=analysis.readiness.unclear_count,
                missing_count=analysis.readiness.missing_count,
                contradictions_count=len(analysis.contradictions),
                verified_claims_count=tr.verified_claims_count,
                rejected_claims_count=tr.rejected_claims_count,
                verification_rate=tr.verification_rate,
                passed=passed,
                checks_summary=" • ".join(checks_parts),
                failure_reasons=failures,
            )
        )

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    passed_count = sum(1 for r in results if r.passed)
    failed_count = len(results) - passed_count
    overall_pass_rate = round((passed_count / len(results)) * 100.0, 1) if results else 0.0
    overall_verif_rate = (
        round((total_verified / total_claims) * 100.0, 1) if total_claims > 0 else 0.0
    )
    avg_readiness = round(readiness_sum / len(results), 1) if results else 0.0

    return TrustBenchmarkResponse(
        total_tests=len(results),
        passed_tests=passed_count,
        failed_tests=failed_count,
        overall_pass_rate=overall_pass_rate,
        total_claims_checked=total_claims,
        total_verified_claims=total_verified,
        total_rejected_claims=total_rejected,
        overall_verification_rate=overall_verif_rate,
        average_readiness_score=avg_readiness,
        execution_ms=elapsed_ms,
        results=results,
    )
