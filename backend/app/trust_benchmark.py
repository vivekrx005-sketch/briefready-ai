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
            if len(reply_res.moved_to_confirmed) < case.expect_reply_promotions:
                failures.append(
                    f"Expected >= {case.expect_reply_promotions} reply promotions, got {len(reply_res.moved_to_confirmed)}."
                )
            if reply_res.after_score < reply_res.before_score:
                failures.append(
                    f"Expected readiness not to decrease after valid reply ({reply_res.before_score} -> {reply_res.after_score})."
                )
        else:
            analysis = build_complete_analysis(
                case.request_text,
                provider_override=provider,
            )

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
