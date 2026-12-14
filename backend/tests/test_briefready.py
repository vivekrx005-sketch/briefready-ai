"""Comprehensive tests for BriefReady backend (Round 2 + Round 3 features, validator, scoring, benchmark, API)."""

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Ensure backend/ is importable when running pytest from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.evidence_validator import (
    verify_contradictions_evidence,
    verify_requirements_evidence,
    verify_requirements_with_audit,
)
from app.main import app
from app.schemas import ContradictionItem, RequirementItem

os.environ["LLM_PROVIDER"] = "demo"
client = TestClient(app)

AQUASHARE_REQUEST = (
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
)


def _assert_all_quotes_verified(
    original_request: str,
    data: dict,
    client_reply: str | None = None,
) -> None:
    """Core invariant: no Confirmed item may exist without an exact verbatim quote & valid offsets."""
    for item in data["items"]:
        if item["status"] == "confirmed":
            assert item["quote"], f"Confirmed item missing quote: {item}"
            assert item["start"] is not None and item["end"] is not None
            target = (
                client_reply
                if item.get("source") == "reply" and client_reply is not None
                else original_request
            )
            sliced = target[item["start"] : item["end"]]
            assert sliced == item["quote"], (
                f"Offset slice {sliced!r} != quote {item['quote']!r}"
            )
        if item["status"] == "missing":
            assert item["quote"] is None

    for c in data["contradictions"]:
        src_a = (
            client_reply
            if c.get("source_a") == "reply" and client_reply is not None
            else original_request
        )
        src_b = (
            client_reply
            if c.get("source_b") == "reply" and client_reply is not None
            else original_request
        )
        assert c["quote_a"] in src_a
        assert c["quote_b"] in src_b


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_1_aquashare_dynamic_analysis() -> None:
    resp = client.post("/analyze", json={"request_text": AQUASHARE_REQUEST})
    assert resp.status_code == 200
    data = resp.json()

    assert data["analysis_mode"] == "demo_rules"
    assert any("Demo Mode" in n for n in data["notices"])
    _assert_all_quotes_verified(AQUASHARE_REQUEST, data)

    for item in data["items"]:
        if "sensor specifications" in item["text"].lower():
            assert item["status"] != "confirmed"

    confirmed_texts = " ".join(i["text"] for i in data["items"] if i["status"] == "confirmed")
    assert "40,000" in confirmed_texts
    assert "15 days" in confirmed_texts

    vague_words = {v["phrase"].lower() for v in data["vague_phrases"]}
    assert "poor" in vague_words
    assert "complicated" in vague_words
    assert "expensive" in vague_words

    assert len(data["contradictions"]) >= 2
    assert any(r["risk_level"] == "High" for r in data["risks"])
    assert data["readiness"]["blocking_question_count"] >= 3
    assert all(q["why_it_matters"] for q in data["questions"])
    assert 0 <= data["readiness"]["score"] <= 100
    assert "Score" in data["readiness"]["explanation"]


def test_2_short_vague_request() -> None:
    text = "Build a modern website quickly."
    resp = client.post("/analyze", json={"request_text": text})
    assert resp.status_code == 200
    data = resp.json()

    _assert_all_quotes_verified(text, data)
    vague = {v["phrase"].lower() for v in data["vague_phrases"]}
    assert "modern" in vague
    assert "quickly" in vague
    assert data["readiness"]["missing_count"] >= 5
    assert data["readiness"]["score"] < 50


def test_3_contradictory_request() -> None:
    text = (
        "Build a simple, cheap website with all features, premium design, "
        "and unlimited revisions ASAP."
    )
    resp = client.post("/analyze", json={"request_text": text})
    assert resp.status_code == 200
    data = resp.json()

    _assert_all_quotes_verified(text, data)
    assert len(data["contradictions"]) >= 2
    assert any(r["risk_level"] == "High" for r in data["risks"])


def test_4_clear_budget_and_timeline_request() -> None:
    text = (
        "We manage 50 salon customers and want a web portal so customers should be able to "
        "book appointments and receive email reminders. Ready within 3 weeks. "
        "Our total budget is $8,500."
    )
    resp = client.post("/analyze", json={"request_text": text})
    assert resp.status_code == 200
    data = resp.json()

    _assert_all_quotes_verified(text, data)
    confirmed_cats = {i["category"] for i in data["items"] if i["status"] == "confirmed"}
    assert "budget" in confirmed_cats
    assert "timeline" in confirmed_cats
    assert "target_users" in confirmed_cats

    vague_resp = client.post("/analyze", json={"request_text": "Build a modern website quickly."})
    assert data["readiness"]["score"] > vague_resp.json()["readiness"]["score"]


def test_5_empty_and_oversized_requests() -> None:
    empty_resp = client.post("/analyze", json={"request_text": "   "})
    assert empty_resp.status_code == 422

    too_long = "a" * 8001
    long_resp = client.post("/analyze", json={"request_text": too_long})
    assert long_resp.status_code == 422


def test_evidence_validator_demotes_fabricated_quotes() -> None:
    req = "We need a mobile app for tracking deliveries."
    hallucinated = [
        RequirementItem(
            id="req-1",
            text="Stripe payment integration confirmed",
            category="integrations",
            status="confirmed",
            quote="integrate Stripe Checkout and Apple Pay",
        ),
        RequirementItem(
            id="req-2",
            text="Delivery tracking app",
            category="project_objective",
            status="confirmed",
            quote="mobile app for tracking deliveries",
        ),
    ]
    verified, notices = verify_requirements_evidence(req, hallucinated)
    assert verified[0].status == "unclear"
    assert verified[0].quote is None
    assert verified[1].status == "confirmed"
    assert verified[1].start is not None
    assert len(notices) == 1

    fake_contra = [
        ContradictionItem(
            id="c-1",
            title="Fake conflict",
            statement_a="A",
            quote_a="nonexistent quote",
            statement_b="B",
            quote_b="tracking deliveries",
            explanation="test",
            clarifying_question="test?",
        )
    ]
    assert verify_contradictions_evidence(req, fake_contra) == []


def test_ai_provider_failure_falls_back_cleanly(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    resp = client.post("/analyze", json={"request_text": "Build a modern website quickly."})
    assert resp.status_code == 200
    data = resp.json()
    assert data["analysis_mode"] == "demo_rules"
    assert any("unavailable" in n.lower() for n in data["notices"])


def test_status_and_deliverable_ml_evaluation() -> None:
    status_resp = client.get("/status")
    assert status_resp.status_code == 200
    assert "scikit-learn" in status_resp.json()["ml_engine"]

    confirmed_eval = client.post(
        "/deliverables/evaluate",
        json={
            "request_text": AQUASHARE_REQUEST,
            "label": "Resident leakage reporting and daily water consumption view",
            "provider": "demo",
        },
    )
    assert confirmed_eval.status_code == 200
    c_data = confirmed_eval.json()
    assert c_data["deliverable"]["status"] == "confirmed"
    assert c_data["deliverable"]["source_quote"] in AQUASHARE_REQUEST
    assert c_data["deliverable"]["start"] is not None

    assumed_eval = client.post(
        "/deliverables/evaluate",
        json={
            "request_text": AQUASHARE_REQUEST,
            "label": "Blockchain loyalty reward tokens",
            "provider": "demo",
        },
    )
    assert assumed_eval.status_code == 200
    a_data = assumed_eval.json()
    assert a_data["deliverable"]["status"] == "assumed"
    assert a_data["deliverable"]["source_quote"] is None
    assert a_data["suggested_question"] is not None
    assert a_data["suggested_risk"] is not None
    assert a_data["assumption_note"] is not None


def test_background_problems_not_turned_into_deliverables() -> None:
    text = (
        "We are facing serious water-management problems. "
        "Our community depends on borewells, municipal water supply and private water tankers. "
        "Residents should be able to view daily water consumption on a dashboard."
    )
    resp = client.post("/analyze", json={"request_text": text})
    assert resp.status_code == 200
    labels = [d["label"].lower() for d in resp.json()["deliverables"]]
    assert not any("serious water-management problems" in lbl for lbl in labels)
    assert any("dashboard" in lbl or "consumption" in lbl for lbl in labels)


# ---------------------------------------------------------------------------
# ROUND 3 COMPREHENSIVE TESTS (Project Types, Reply Loop, Trust Report, Edge Cases)
# ---------------------------------------------------------------------------


def test_project_type_detection_all_categories() -> None:
    app_resp = client.post(
        "/project-type/detect",
        json={"request_text": "Build a mobile app with a simple interface."},
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["project_type"] == "app"

    web_resp = client.post(
        "/project-type/detect",
        json={"request_text": "Build a website with a simple interface."},
    )
    assert web_resp.status_code == 200
    assert web_resp.json()["project_type"] == "website"

    design_resp = client.post(
        "/project-type/detect",
        json={"request_text": "Create a modern brand identity."},
    )
    assert design_resp.status_code == 200
    assert design_resp.json()["project_type"] == "design"

    other_resp = client.post(
        "/project-type/detect",
        json={"request_text": "Help optimize internal warehouse operations and spreadsheets."},
    )
    assert other_resp.status_code == 200
    assert other_resp.json()["project_type"] == "other"


def test_project_type_checklists_and_contextual_questions() -> None:
    app_data = client.post(
        "/analyze", json={"request_text": "Build a mobile app with a simple interface."}
    ).json()
    web_data = client.post(
        "/analyze", json={"request_text": "Build a website with a simple interface."}
    ).json()
    design_data = client.post(
        "/analyze", json={"request_text": "Create a modern brand identity."}
    ).json()

    app_labels = [c["label"] for c in app_data["checklist"]]
    web_labels = [c["label"] for c in web_data["checklist"]]
    design_labels = [c["label"] for c in design_data["checklist"]]

    assert app_labels == [
        "Android/iOS/platform",
        "Core functionality",
        "Target users",
        "Login/authentication requirements",
        "Backend requirements",
        "API requirements",
        "Notifications",
        "Design requirements",
        "Deadline",
        "Definition of done",
    ]
    assert web_labels == [
        "Number of pages",
        "Target audience",
        "Website purpose",
        "Required features",
        "Design preferences",
        "Content responsibility",
        "Hosting requirements",
        "Responsive requirements",
        "Deadline",
        "Definition of done",
    ]
    assert design_labels == [
        "Design type",
        "Target audience",
        "Brand guidelines",
        "Required screens/assets",
        "Colour preferences",
        "Typography",
        "Reference designs",
        "Deliverable formats",
        "Revision limits",
        "Deadline",
    ]

    app_qs = {q["question"] for q in app_data["questions"]}
    web_qs = {q["question"] for q in web_data["questions"]}
    design_qs = {q["question"] for q in design_data["questions"]}
    assert app_qs != web_qs
    assert design_qs != web_qs
    assert any("iOS" in q or "Android" in q for q in app_qs)
    assert any("pages" in q.lower() for q in web_qs)
    assert any("formats" in q.lower() or "figma" in q.lower() for q in design_qs)


def test_manual_project_type_override_updates_checklist() -> None:
    resp = client.post(
        "/project-type/checklist",
        json={
            "request_text": "Build a simple digital experience for our café.",
            "project_type": "design",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_type"] == "design"
    assert any(c["label"] == "Typography" for c in data["checklist"])
    assert any("Manually set" in data["project_type_reason"] for _ in [1])


def test_client_reply_loop_bakery_acceptance() -> None:
    original = "Build a website for my bakery."
    reply = "The website should have five pages and must be completed by 20 January 2027."

    resp = client.post(
        "/analyze/reply",
        json={"original_request": original, "client_reply": reply},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["original_request"] == original
    assert data["client_reply"] == reply
    assert data["after_score"] > data["before_score"]
    assert data["score_delta"] > 0

    moved_labels = {t["label"].lower() for t in data["moved_to_confirmed"]}
    assert "number of pages" in moved_labels
    assert "deadline" in moved_labels

    for t in data["moved_to_confirmed"]:
        assert t["to_status"] == "confirmed"
        assert t["source"] == "reply"
        assert t["quote"] is not None
        assert reply[t["start"] : t["end"]] == t["quote"]

    _assert_all_quotes_verified(original, data["analysis"], client_reply=reply)
    assert len(data["still_missing"]) >= 1
    assert "Moved" in data["change_summary"] or "moved" in data["change_summary"]


def test_client_reply_validation_and_repeated_reply() -> None:
    empty_reply = client.post(
        "/analyze/reply",
        json={"original_request": "Build a website for my bakery.", "client_reply": "   "},
    )
    assert empty_reply.status_code == 422

    # Repeated replies accumulate cleanly without losing original request
    first = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build a website for my bakery.",
            "client_reply": "The website should have five pages.",
        },
    ).json()
    second = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build a website for my bakery.",
            "client_reply": "The website should have five pages.\n\nMust be completed by 20 January 2027.",
            "previous_readiness_score": first["after_score"],
        },
    ).json()
    assert second["after_score"] >= first["after_score"]
    _assert_all_quotes_verified(
        "Build a website for my bakery.",
        second["analysis"],
        client_reply=second["client_reply"],
    )


def test_recalculate_enforces_honesty_rule() -> None:
    original = "Build a website for my bakery."
    initial = client.post("/analyze", json={"request_text": original}).json()

    # Attempt to force a missing item (without quote) into confirmed
    tampered_items = []
    for it in initial["items"]:
        copy_it = dict(it)
        if copy_it["status"] == "missing":
            copy_it["status"] = "confirmed"
        tampered_items.append(copy_it)

    recalc = client.post(
        "/brief/recalculate",
        json={
            "original_request": original,
            "project_type": initial["project_type"],
            "items": tampered_items,
            "contradictions": initial["contradictions"],
            "vague_phrases": initial["vague_phrases"],
        },
    )
    assert recalc.status_code == 200
    r_data = recalc.json()
    # Unquoted confirmed items must be demoted back to unclear!
    for it in r_data["items"]:
        if it["status"] == "confirmed":
            assert it["quote"]
    assert len(r_data["notices"]) >= 1
    assert r_data["trust_report"]["rejected_claims_count"] >= 1


def test_contradictions_across_original_and_reply() -> None:
    resp = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build an Android mobile app in completely offline mode.",
            "client_reply": "We also need real-time push notifications for every order.",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["new_contradictions"]) >= 1
    assert data["new_contradictions"][0]["source_a"] == "original"
    assert data["new_contradictions"][0]["source_b"] == "reply"


def test_long_valid_request_and_control_chars() -> None:
    base = "Build a responsive website with five pages and a contact form. Budget is $5,000. Ready within 3 weeks. "
    long_valid = (base * 75)[:7900] + "\x00"
    resp = client.post("/analyze", json={"request_text": long_valid})
    assert resp.status_code == 200
    data = resp.json()
    assert 0 <= data["readiness"]["score"] <= 100
    assert data["project_type"] == "website"


def test_trust_report_audit_and_rejection_reasons() -> None:
    req = "Build a mobile app for delivery drivers."
    items = [
        RequirementItem(
            id="req-1",
            text="Delivery drivers target users",
            category="target_users",
            status="confirmed",
            quote="for delivery drivers",
        ),
        RequirementItem(
            id="req-2",
            text="Hallucinated payment integration",
            category="integrations",
            status="confirmed",
            quote="integrate Razorpay UPI",
        ),
        RequirementItem(
            id="req-3",
            text="Unfinalized map provider",
            category="technical_requirements",
            status="confirmed",
            quote="not finalized",
        ),
    ]
    verified, notices, (v_claims, r_claims) = verify_requirements_with_audit(req, items)
    assert len(v_claims) == 1
    assert len(r_claims) == 2
    assert all(rc.reason for rc in r_claims)
    assert verified[1].status == "unclear"
    assert verified[2].status == "unclear"
    assert len(notices) == 2


def test_trust_report_20_request_benchmark_endpoint() -> None:
    samples_resp = client.get("/trust-report/samples")
    assert samples_resp.status_code == 200
    assert len(samples_resp.json()) >= 50

    bench_resp = client.post("/trust-report/benchmark")
    assert bench_resp.status_code == 200
    b = bench_resp.json()

    assert b["total_tests"] >= 50
    assert b["passed_tests"] == b["total_tests"]
    assert b["failed_tests"] == 0
    assert b["total_claims_checked"] > 0
    assert b["total_verified_claims"] > 0
    assert b["total_rejected_claims"] > 0
    assert 0.0 < b["overall_verification_rate"] < 100.0
    assert len(b["results"]) == b["total_tests"]
    assert all(r["passed"] for r in b["results"])


# =====================================================================
# ROUND 3 AUDIT & FIX TESTS (CASES A - L + SECURITY)
# =====================================================================


def test_audit_a_normal_client_reply_and_exact_counter_consistency() -> None:
    """Case A + J: Normal client reply moves items to Confirmed cleanly with exact 1-to-1 counter."""
    initial = client.post(
        "/analyze",
        json={"request_text": "Build a website for my bakery.", "provider": "demo"},
    ).json()
    confirmed_initial = len([i for i in initial["items"] if i["status"] == "confirmed"])

    reply_resp = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build a website for my bakery.",
            "client_reply": "The website should have five pages and must be completed by 20 January 2027.",
            "previous_readiness_score": initial["readiness"]["score"],
            "provider": "demo",
        },
    )
    assert reply_resp.status_code == 200
    body = reply_resp.json()

    assert body["original_request"] == "Build a website for my bakery."
    assert body["confirmed_before"] == confirmed_initial
    assert body["confirmed_after"] == len(
        [i for i in body["analysis"]["items"] if i["status"] == "confirmed"]
    )
    assert (
        body["confirmed_after"] - body["confirmed_before"]
        == len(body["moved_to_confirmed"])
    )
    assert body["after_score"] > body["before_score"]
    assert any(t["source"] == "reply" for t in body["moved_to_confirmed"])


def test_audit_b_contradictory_client_reply_preserves_both_and_asks_clarification() -> None:
    """Case B: 'five pages' vs 'ten pages instead of five' detects conflict, marks unclear, asks client."""
    orig = "Website should have five pages."
    reply = "Website should have ten pages instead of five."

    resp = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": reply,
            "provider": "demo",
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    contradictions = data["analysis"]["contradictions"]
    assert len(contradictions) >= 1
    assert any(
        ("five" in c["quote_a"].lower() or "ten" in c["quote_a"].lower())
        and ("five" in c["quote_b"].lower() or "ten" in c["quote_b"].lower())
        for c in contradictions
    )
    assert any(
        "which" in c["clarifying_question"].lower() or "correct" in c["clarifying_question"].lower()
        for c in contradictions
    )

    # Neither conflicting page count may be auto-confirmed
    confirmed_texts = [
        i["text"].lower()
        for i in data["analysis"]["items"]
        if i["status"] == "confirmed"
    ]
    assert not any("five pages" in t or "ten pages" in t for t in confirmed_texts)

    # Checklist entry for Number of pages must stay unclear (need clarification)
    pages_row = next(
        row for row in data["analysis"]["checklist"] if row["key"] == "number_of_pages"
    )
    assert pages_row["status"] == "unclear"


def test_audit_c_irrelevant_client_reply_detection() -> None:
    """Case C: 'I like blue colour and mountains.' records design pref only; pure chatter confirms 0."""
    orig = "Build a website for my bakery."
    r1 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": "I like blue colour and mountains.",
            "provider": "demo",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    confirmed = [i for i in d1["analysis"]["items"] if i["status"] == "confirmed"]
    # Should not invent mountain/trekking/backend confirmations; at most blue colour design preference
    for item in confirmed:
        assert "mountain" not in item["text"].lower()
    design_pref_confirmed = any("blue colour" in (item.get("quote") or "").lower() for item in confirmed)
    assert design_pref_confirmed

    # Purely irrelevant non-software chatter must yield 0 moved_to_confirmed
    r2 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": "I ate pizza yesterday with my cousin.",
            "provider": "demo",
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert len(d2["moved_to_confirmed"]) == 0
    assert d2["confirmed_before"] == d2["confirmed_after"]


def test_audit_d_repeated_reply_prevents_double_counting() -> None:
    """Case D: Passing previous_reply counts only actual state transitions across rounds."""
    orig = "Build a website for my bakery."
    round1 = "The website should have five pages."
    round2 = f"{round1}\n\nDeadline is 20 January 2027."

    r1 = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": round1, "provider": "demo"},
    ).json()

    # Exact duplicate round should produce 0 transitions
    dup = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": round1,
            "previous_reply": round1,
            "previous_readiness_score": r1["after_score"],
            "provider": "demo",
        },
    ).json()
    assert dup["confirmed_before"] == dup["confirmed_after"]
    assert len(dup["moved_to_confirmed"]) == 0

    # Round 2 adds only the deadline on top of round1
    r2 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": round2,
            "previous_reply": round1,
            "previous_readiness_score": r1["after_score"],
            "provider": "demo",
        },
    ).json()
    assert r2["confirmed_before"] == r1["confirmed_after"]
    assert r2["confirmed_after"] - r2["confirmed_before"] == len(r2["moved_to_confirmed"])
    assert len(r2["moved_to_confirmed"]) >= 1


def test_audit_e_and_f_empty_and_long_client_replies() -> None:
    """Case E + F: Empty/whitespace reply rejected 422; very long valid reply handled; >15000 rejected."""
    empty_resp = client.post(
        "/analyze/reply",
        json={"original_request": "Build a bakery site.", "client_reply": "   \n  "},
    )
    assert empty_resp.status_code == 422

    # Valid long reply under 15,000 chars should succeed cleanly
    long_reply = ("Please include a gallery and contact form. " * 250).strip()
    assert 8000 < len(long_reply) < 15000
    long_resp = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build a bakery website.",
            "client_reply": long_reply,
            "provider": "demo",
        },
    )
    assert long_resp.status_code == 200

    # Oversized reply > 15,000 chars should be rejected with 422
    too_long_resp = client.post(
        "/analyze/reply",
        json={"original_request": "Build a bakery site.", "client_reply": "x" * 15005},
    )
    assert too_long_resp.status_code == 422


def test_audit_g_h_i_l_multiple_missing_trust_recalc_and_risk_resolution() -> None:
    """Cases G, H, I, L: Resolving multiple missing items updates Trust Report, readiness, and reduces risks."""
    orig = "Build a website for my shop."
    initial = client.post("/analyze", json={"request_text": orig, "provider": "demo"}).json()

    reply = (
        "The website should have 6 pages for local shoppers to browse products, "
        "include online checkout and contact form, copy and photos provided by us, "
        "hosted on Vercel, mobile responsive, completed by 15 March 2027, "
        "and considered done when all checkout tests pass."
    )
    updated = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": reply,
            "previous_readiness_score": initial["readiness"]["score"],
            "provider": "demo",
        },
    ).json()

    assert len(updated["moved_to_confirmed"]) >= 4
    assert updated["after_score"] > updated["before_score"]
    assert updated["analysis"]["trust_report"]["verified_claims_count"] > initial["trust_report"]["verified_claims_count"]
    assert "contradictions_count" in updated["analysis"]["trust_report"]

    # Risk titles must be deduplicated and resolved risks tracked
    risk_titles = [(r["title"].lower(), r["evidence_or_gap"].lower()) for r in updated["analysis"]["risks"]]
    assert len(risk_titles) == len(set(risk_titles))
    assert updated["after_risks_count"] <= updated["before_risks_count"]
    assert updated["resolved_risks_count"] >= 0

    # State recalculation endpoint consistency
    recalc = client.post(
        "/brief/recalculate",
        json={
            "original_request": orig,
            "client_reply": reply,
            "project_type": updated["analysis"]["project_type"],
            "items": updated["analysis"]["items"],
            "contradictions": updated["analysis"]["contradictions"],
            "vague_phrases": updated["analysis"]["vague_phrases"],
        },
    )
    assert recalc.status_code == 200
    assert recalc.json()["readiness"]["score"] == updated["after_score"]


def test_audit_k_project_type_classification_and_relevant_questions() -> None:
    """Case K: Classify Website, E-commerce, Android/iOS app, UI/UX design, AI app, Dashboard without sensor noise."""
    cases = [
        ("Build a marketing website for my bakery.", "website"),
        ("Build an e-commerce website with product catalog and cart.", "website"),
        ("Build an Android and iOS mobile app with push notifications.", "app"),
        ("Create a UI/UX design system and Figma prototype.", "design"),
        ("Build an AI-powered customer support mobile app using React Native.", "app"),
        ("Build an analytics admin dashboard for sales metrics.", "website"),
    ]
    for prompt, expected_type in cases:
        resp = client.post("/analyze", json={"request_text": prompt, "provider": "demo"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["detected_project_type"] == expected_type, f"Mismatch for: {prompt}"

        # Websites and Design projects must NEVER ask about device sensors
        if expected_type in ("website", "design"):
            all_q = " ".join(q["question"].lower() for q in data["questions"])
            assert "sensor" not in all_q


def test_audit_security_api_key_redaction() -> None:
    """Security audit: LLM error messages must never expose API keys in notices."""
    from app.analyzer import _sanitize_error_message

    raw_err = "HTTP 400 from https://generativelanguage.googleapis.com/v1?key=AIzaSySecretKey1234567890"
    cleaned = _sanitize_error_message(raw_err)
    assert "AIzaSySecretKey1234567890" not in cleaned
    assert "[REDACTED]" in cleaned

    raw_anthropic = "Authorization Bearer sk-ant-api03-secret-token-value rejected"
    assert "sk-ant-api03-secret-token-value" not in _sanitize_error_message(raw_anthropic)


def test_vercel_api_prefix_routes_and_pure_python_tfidf_fallback() -> None:
    """Verify /api/* dual routes for Vercel Serverless and pure-Python TF-IDF fallback."""
    from app.ml_matcher import _pure_python_tfidf_sims

    status_resp = client.get("/api/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["ok"] is True

    analyze_resp = client.post(
        "/api/analyze",
        json={"request_text": "Build a website for my bakery.", "provider": "demo"},
    )
    assert analyze_resp.status_code == 200
    assert analyze_resp.json()["detected_project_type"] == "website"

    sims = _pure_python_tfidf_sims(
        ["Build a bakery menu page and contact form", "Deliver Android push alerts"],
        "bakery menu page",
    )
    assert len(sims) == 2
    assert sims[0] > sims[1]


def test_reply_loop_numerical_and_date_contradictions_exact_spec() -> None:
    """User spec: 5 pages + 20 Jan 2027 vs 10 pages + 30 Mar 2027 -> CONFLICT DETECTED, preserved, never confirmed."""
    orig = "* Website must have 5 pages.\n* Deadline: 20 January 2027."
    initial = client.post(
        "/analyze",
        json={"request_text": orig, "provider": "demo"},
    ).json()
    confirmed_initial = len([i for i in initial["items"] if i["status"] == "confirmed"])
    assert confirmed_initial >= 2

    reply = "* Website should have 10 pages.\n* Deadline: 30 March 2027."
    reply_resp = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": reply,
            "previous_readiness_score": initial["readiness"]["score"],
            "provider": "demo",
        },
    )
    assert reply_resp.status_code == 200
    body = reply_resp.json()

    # Neither 10 pages nor 30 March 2027 may be accepted as newly confirmed
    assert body["moved_to_confirmed"] == []
    assert len(body["new_contradictions"]) == 2
    titles = " | ".join(c["title"].lower() for c in body["new_contradictions"])
    assert "5 pages" in titles and "10 pages" in titles
    assert "20 january 2027" in titles and "30 march 2027" in titles

    for contra in body["new_contradictions"]:
        assert contra["status"] == "conflict_detected"
        assert contra["previous_answer"]
        assert contra["new_answer"]
        assert contra["clarifying_question"]

    # Conflicting requirements marked conflict_detected & kept unclear (both preserved, none confirmed)
    conflict_items = [
        i for i in body["analysis"]["items"] if i.get("conflict_status") == "conflict_detected"
    ]
    assert len(conflict_items) >= 2
    assert all(i["status"] == "unclear" for i in conflict_items)

    # Risk Radar must include High risk items for the active conflicts
    assert any(r["risk_level"] == "High" and "conflicting" in r["title"].lower() for r in body["analysis"]["risks"])


def test_reply_loop_multi_round_conflict_and_duplicate_guard() -> None:
    """Confirm in Round 1, introduce conflicting reply in Round 2, and block duplicate inflation."""
    orig = "Build a website for my bakery."
    round1 = "* Website must have 5 pages.\n* Deadline: 20 January 2027."
    round2_new = "* Website should have 10 pages.\n* Deadline: 30 March 2027."
    combined_round2 = f"{round1}\n\n{round2_new}"

    r1 = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": round1, "provider": "demo"},
    ).json()
    assert len(r1["moved_to_confirmed"]) >= 2

    r2 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": combined_round2,
            "previous_reply": round1,
            "previous_readiness_score": r1["after_score"],
            "provider": "demo",
        },
    ).json()
    assert r2["moved_to_confirmed"] == []
    assert len(r2["new_contradictions"]) == 2
    assert r2["confirmed_after"] < r2["confirmed_before"]

    # Duplicate submission of the exact same round2 text must not change counters
    dup = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": combined_round2,
            "previous_reply": combined_round2,
            "previous_readiness_score": r2["after_score"],
            "provider": "demo",
        },
    ).json()
    assert dup["confirmed_before"] == dup["confirmed_after"]
    assert dup["moved_to_confirmed"] == []


def test_explicit_conflict_resolution_updates_confirmed_readiness_and_risks() -> None:
    """Resolving detected page and date conflicts promotes chosen answers and raises readiness."""
    orig = "* Website must have 5 pages.\n* Deadline: 20 January 2027."
    reply = "* Website should have 10 pages.\n* Deadline: 30 March 2027."

    r = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": reply, "provider": "demo"},
    ).json()
    analysis = r["analysis"]
    contras = analysis["contradictions"]
    assert len(contras) == 2

    page_c = next(c for c in contras if "page" in c["title"].lower())
    date_c = next(c for c in contras if "deadline" in c["title"].lower())

    # Resolve page count in favor of New Answer ("10 pages")
    res1 = client.post(
        "/brief/resolve-conflict",
        json={
            "original_request": orig,
            "client_reply": reply,
            "project_type": analysis["project_type"],
            "items": analysis["items"],
            "contradictions": contras,
            "vague_phrases": analysis["vague_phrases"],
            "conflict_id": page_c["id"],
            "chosen_side": "new",
        },
    )
    assert res1.status_code == 200
    d1 = res1.json()
    assert d1["chosen_answer"] == "10 pages"
    assert d1["readiness"]["score"] >= analysis["readiness"]["score"]
    assert any(
        c["id"] == page_c["id"] and c["status"] == "resolved" and c["resolved_choice"] == "new"
        for c in d1["contradictions"]
    )
    pages_chk = next(c for c in d1["checklist"] if c["key"] == "number_of_pages")
    assert pages_chk["status"] == "confirmed"
    assert "10 pages" in (pages_chk["quote"] or "")

    # Now resolve deadline conflict in favor of Previous Answer ("Deadline: 20 January 2027")
    res2 = client.post(
        "/brief/resolve-conflict",
        json={
            "original_request": orig,
            "client_reply": reply,
            "project_type": analysis["project_type"],
            "items": d1["items"],
            "contradictions": d1["contradictions"],
            "vague_phrases": analysis["vague_phrases"],
            "conflict_id": date_c["id"],
            "chosen_side": "previous",
        },
    )
    assert res2.status_code == 200
    d2 = res2.json()
    assert "20 January 2027" in d2["chosen_answer"]
    assert d2["readiness"]["score"] > analysis["readiness"]["score"]
    assert d2["trust_report"]["contradictions_count"] == 0
    assert not any(
        r["risk_level"] == "High" and "conflicting" in r["title"].lower()
        for r in d2["risks"]
    )
    dl_chk = next(c for c in d2["checklist"] if c["key"] == "deadline")
    assert dl_chk["status"] == "confirmed"
    assert "20 January 2027" in (dl_chk["quote"] or "")


# =====================================================================
# ROUND 3 COMPETITION REGRESSION SUITE (SCENARIOS 01 - 30+)
# =====================================================================


def _recalc_edited_claim(original_request: str, edited_text: str, client_reply: str | None = None) -> dict:
    init = client.post(
        "/analyze",
        json={"request_text": original_request, "provider": "demo"},
    ).json()
    target = dict(init["items"][0])
    target["text"] = edited_text
    target["manually_edited"] = True
    target["original_text"] = init["items"][0]["text"]
    resp = client.post(
        "/brief/recalculate",
        json={
            "original_request": original_request,
            "client_reply": client_reply,
            "project_type": init["project_type"],
            "items": [target] + init["items"][1:],
            "contradictions": init["contradictions"],
            "vague_phrases": init["vague_phrases"],
        },
    )
    assert resp.status_code == 200
    return {"initial": init, "recalculated": resp.json()}


def test_reg_01_unsupported_audience_manually_added_is_rejected() -> None:
    """Scenario 01: Manually editing item to unsupported audience rejects claim and excludes from Confirmed Scope."""
    res = _recalc_edited_claim(
        "We need a website for our bakery.",
        "Target users: 800 university students",
    )
    r = res["recalculated"]
    edited = r["items"][0]
    assert edited["verification_state"] == "rejected"
    assert edited["status"] == "unclear"
    assert edited["rejection_reason"]
    assert r["trust_report"]["rejected_claims_count"] >= 1
    assert r["trust_report"]["unsupported_edits_count"] >= 1
    assert r["readiness"]["score"] <= res["initial"]["readiness"]["score"]
    assert not any("800 university students" in line for line in r["final_brief"]["confirmed_scope"])


def test_reg_02_unsupported_budget_manually_added_is_rejected() -> None:
    """Scenario 02: Unsupported manually added currency/budget is rejected."""
    res = _recalc_edited_claim(
        "Build a website for my bakery.",
        "Budget: ₹95,000",
    )
    edited = res["recalculated"]["items"][0]
    assert edited["verification_state"] == "rejected"
    assert edited["status"] != "confirmed"


def test_reg_03_unsupported_deadline_manually_added_is_rejected() -> None:
    """Scenario 03: Unsupported manually added deadline date is rejected."""
    res = _recalc_edited_claim(
        "Build a website for my bakery.",
        "Deadline: 31 December 2028",
    )
    edited = res["recalculated"]["items"][0]
    assert edited["verification_state"] == "rejected"
    assert edited["status"] != "confirmed"


def test_reg_04_unsupported_platform_manually_added_is_rejected() -> None:
    """Scenario 04: Unsupported manually added platform claim is rejected."""
    res = _recalc_edited_claim(
        "Build a website for my bakery.",
        "Platforms: Native iOS and Android offline mobile app",
    )
    edited = res["recalculated"]["items"][0]
    assert edited["verification_state"] == "rejected"
    assert edited["status"] != "confirmed"


def test_reg_05_changed_numeric_quantity_with_old_quote_is_rejected() -> None:
    """Scenario 05: Editing '5 pages' into '25 pages' while retaining old quote fails numeric check."""
    res = _recalc_edited_claim(
        "Build a 5-page bakery website.",
        "Website must include 25 pages.",
    )
    edited = res["recalculated"]["items"][0]
    assert edited["verification_state"] == "rejected"
    assert edited["status"] == "unclear"


def test_reg_06_positive_claim_supported_by_negative_evidence_is_rejected() -> None:
    """Scenario 06: Positive claim paired with negative client quote fails polarity verification."""
    orig = "Build a bakery website. We do not want online payments."
    init = client.post("/analyze", json={"request_text": orig, "provider": "demo"}).json()
    bad_item = {
        "id": "edited-pos-neg",
        "text": "Required feature: Online payments integration",
        "category": "features",
        "status": "confirmed",
        "polarity": "required",
        "quote": "We do not want online payments.",
        "start": orig.index("We do not want online payments."),
        "end": orig.index("We do not want online payments.") + len("We do not want online payments."),
        "source": "original",
        "manually_edited": True,
        "original_text": "Online payments excluded",
    }
    resp = client.post(
        "/brief/recalculate",
        json={
            "original_request": orig,
            "project_type": init["project_type"],
            "items": [bad_item],
            "contradictions": [],
            "vague_phrases": [],
        },
    ).json()
    assert resp["items"][0]["verification_state"] == "rejected"
    assert resp["items"][0]["status"] != "confirmed"


def test_reg_07_08_explicitly_excluded_payments_and_login() -> None:
    """Scenarios 07 & 08: Excluded payments/login appear as out-of-scope exclusions, never required deliverables."""
    text = "We need a website for our bakery. We do not want online payments or user login. The budget is ₹30,000."
    data = client.post("/analyze", json={"request_text": text, "provider": "demo"}).json()

    excluded = [i for i in data["items"] if i.get("polarity") == "excluded"]
    assert len(excluded) >= 1
    assert any(
        "payment" in i["text"].lower() or "login" in i["text"].lower()
        for i in excluded
    )
    # Must NOT produce required login/payment items or tasks
    required_login_or_pay = [
        i
        for i in data["items"]
        if i["status"] == "confirmed"
        and i.get("polarity", "required") == "required"
        and ("login" in i["text"].lower() or "online payments" in i["text"].lower())
    ]
    assert required_login_or_pay == []
    assert any(
        "payment" in line.lower() or "login" in line.lower()
        for line in data["final_brief"]["confirmed_exclusions"]
    )


def test_reg_09_login_required_but_payments_excluded() -> None:
    """Scenario 09: Clause-level negation separates 'We need login but no online payments.'"""
    text = "Build a website for our bakery. We need login but no online payments."
    data = client.post("/analyze", json={"request_text": text, "provider": "demo"}).json()
    login_items = [i for i in data["items"] if "login" in i["text"].lower()]
    pay_items = [i for i in data["items"] if "payment" in i["text"].lower()]
    assert any(i.get("polarity") == "required" and i["status"] == "confirmed" for i in login_items)
    assert any(i.get("polarity") == "excluded" for i in pay_items)


def test_reg_10_ios_required_and_android_excluded() -> None:
    """Scenario 10: 'No Android app, only iOS' keeps iOS required and Android excluded."""
    text = "Build a bakery ordering mobile app. No Android app, only iOS."
    data = client.post("/analyze", json={"request_text": text, "provider": "demo"}).json()
    assert data["project_type"] == "app"
    ios_items = [i for i in data["items"] if "ios" in i["text"].lower()]
    android_items = [i for i in data["items"] if "android" in i["text"].lower()]
    assert any(i.get("polarity") == "required" for i in ios_items)
    assert any(i.get("polarity") == "excluded" for i in android_items)


def test_reg_11_uncertain_login_requirement() -> None:
    """Scenario 11: 'We have not decided whether login is needed.' marks login uncertain/unclear."""
    text = "Build a website for our bakery. We have not decided whether login is needed."
    data = client.post("/analyze", json={"request_text": text, "provider": "demo"}).json()
    uncertain = [
        i
        for i in data["items"]
        if "login" in i["text"].lower()
        and (i.get("polarity") == "uncertain" or i["status"] == "unclear")
    ]
    assert len(uncertain) >= 1
    assert not any(
        i["status"] == "confirmed" and i.get("polarity") == "required" and "login" in i["text"].lower()
        for i in data["items"]
    )


def test_reg_12_optional_future_feature_and_negated_project_type() -> None:
    """Scenario 12 + mixed signals: Optional future phase vs negated website."""
    text1 = "Build a website for my bakery. We don't need login now, but may add it later."
    d1 = client.post("/analyze", json={"request_text": text1, "provider": "demo"}).json()
    assert any(i.get("polarity") == "optional_future" for i in d1["items"])

    text2 = "We do not want a website. We need a mobile app for bakery deliveries."
    d2 = client.post("/analyze", json={"request_text": text2, "provider": "demo"}).json()
    assert d2["project_type"] == "app"

    text3 = "Build an e-commerce app. Not only login but also payment integration is required."
    d3 = client.post("/analyze", json={"request_text": text3, "provider": "demo"}).json()
    required_conf = [i["text"].lower() for i in d3["items"] if i["status"] == "confirmed" and i.get("polarity") == "required"]
    assert any("login" in t or "payment" in t for t in required_conf)


def test_reg_13_bakery_business_vs_missing_target_audience() -> None:
    """Scenario 13: 'Build a website for my bakery.' keeps target audience Missing."""
    data = client.post(
        "/analyze",
        json={"request_text": "Build a website for my bakery.", "provider": "demo"},
    ).json()
    assert data["project_type"] == "website"
    audience_chk = next(c for c in data["checklist"] if c["key"] == "target_audience")
    assert audience_chk["status"] == "missing"
    assert not any(
        i["category"] == "target_users" and i["status"] == "confirmed"
        for i in data["items"]
    )


def test_reg_14_explicitly_identified_local_customers_audience() -> None:
    """Scenario 14: Explicitly specifying 'so local customers can order cakes' confirms target audience."""
    data = client.post(
        "/analyze",
        json={
            "request_text": "Build a website for my bakery so local customers can order cakes.",
            "provider": "demo",
        },
    ).json()
    audience_chk = next(c for c in data["checklist"] if c["key"] == "target_audience")
    assert audience_chk["status"] == "confirmed"
    assert "local customers" in (audience_chk["quote"] or "").lower()


def test_reg_15_16_17_multiple_replies_content_synonyms_and_partial_resolution() -> None:
    """Scenarios 15, 16 & 17: Consecutive replies, all 6 content synonyms, and partial checklist resolution."""
    orig = "Build a website for my bakery."
    r1 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": "The website should have five pages and must be completed by 20 January 2027.",
            "provider": "demo",
        },
    ).json()
    r2_text = (
        "The website should have five pages and must be completed by 20 January 2027.\n\n"
        "Our budget is ₹75,000. We will provide all website text and photos."
    )
    r2 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": r2_text,
            "previous_reply": "The website should have five pages and must be completed by 20 January 2027.",
            "reply_history": r1["reply_history"],
            "previous_readiness_score": r1["after_score"],
            "provider": "demo",
        },
    ).json()

    assert len(r2["reply_history"]) >= 2
    chk = {c["key"]: c["status"] for c in r2["analysis"]["checklist"]}
    assert chk["number_of_pages"] == "confirmed"
    assert chk["deadline"] == "confirmed"
    assert chk["content_responsibility"] == "confirmed"
    assert chk["design_preferences"] == "missing"  # partial resolution keeps unanswered items missing
    assert not any("content" in q["category"].lower() for q in r2["analysis"]["questions"])

    synonyms = [
        "We will provide the content.",
        "Our team will supply images.",
        "I'll send you the website copy.",
        "All photos and text will be provided by us.",
        "The client will handle content.",
        "We already have the written material.",
    ]
    for phrase in synonyms:
        syn_res = client.post(
            "/analyze/reply",
            json={"original_request": orig, "client_reply": phrase, "provider": "demo"},
        ).json()
        syn_chk = next(
            c for c in syn_res["analysis"]["checklist"] if c["key"] == "content_responsibility"
        )
        assert syn_chk["status"] == "confirmed", f"Content synonym failed: {phrase}"


def test_reg_18_explicit_budget_correction_supersedes_without_conflict() -> None:
    """Scenario 18: Explicit correction updates budget cleanly and preserves old value as superseded."""
    orig = "Build a website for my bakery. The budget is ₹30,000."
    reply = "Correction: our final approved budget is ₹45,000 instead of ₹30,000."
    res = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": reply, "provider": "demo"},
    ).json()

    assert len(res["superseded_requirements"]) >= 1
    assert any("30,000" in s["previous_quote"] and "45,000" in s["new_quote"] for s in res["superseded_requirements"])
    assert not any("budget" in c["title"].lower() for c in res["analysis"]["contradictions"])
    assert any(
        i["status"] == "confirmed" and "45,000" in i["text"]
        for i in res["analysis"]["items"]
    )


def test_reg_19_ambiguous_conflicting_budgets_flag_contradiction() -> None:
    """Scenario 19: Unexplained budget change flags a contradiction without overwriting."""
    orig = "Build a website for my bakery. The budget is ₹30,000."
    reply = "Our budget is ₹45,000."
    res = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": reply, "provider": "demo"},
    ).json()

    assert any("budget" in c["title"].lower() for c in res["analysis"]["contradictions"])
    assert not any(
        i["status"] == "confirmed" and "45,000" in i["text"]
        for i in res["analysis"]["items"]
    )


def test_reg_20_superseded_deadline_via_explicit_correction() -> None:
    """Scenario 20: Explicit deadline correction supersedes old date cleanly."""
    orig = "Build a bakery website. Deadline: 20 January 2027."
    reply = "Correction: updated deadline is 15 March 2027 instead of 20 January 2027."
    res = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": reply, "provider": "demo"},
    ).json()

    assert any("20 January 2027" in s["previous_quote"] and "15 March 2027" in s["new_quote"] for s in res["superseded_requirements"])
    dl_chk = next(c for c in res["analysis"]["checklist"] if c["key"] == "deadline")
    assert dl_chk["status"] == "confirmed"
    assert "15 March 2027" in (dl_chk["quote"] or "")


def test_reg_21_22_duplicate_reply_and_repeated_evidence_text() -> None:
    """Scenarios 21 & 22: Duplicate/repeated text maintains accurate offsets & zero duplicated items."""
    orig = "Build a bakery website for local customers."
    reply = "Five pages needed. Five pages needed."
    res = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": reply,
            "previous_reply": "Five pages needed.",
            "provider": "demo",
        },
    ).json()
    for item in res["analysis"]["items"]:
        if item["status"] == "confirmed" and item.get("quote") and item["start"] is not None:
            src_text = orig if item.get("source") == "original" else reply
            assert src_text[item["start"]:item["end"]] == item["quote"]


def test_reg_23_24_manual_type_override_and_clean_subsequent_project() -> None:
    """Scenarios 23 & 24: Type switch updates checklist without leaking unrelated categories or prior briefs."""
    orig = "Build something for my business with a clean layout."
    switched = client.post(
        "/project-type/checklist",
        json={"request_text": orig, "project_type": "app", "provider": "demo"},
    ).json()
    assert switched["project_type"] == "app"
    keys = {c["key"] for c in switched["checklist"]}
    assert "platform" in keys
    assert "number_of_pages" not in keys

    fresh = client.post(
        "/analyze",
        json={"request_text": "Create a modern brand identity logo and colour palette.", "provider": "demo"},
    ).json()
    assert fresh["project_type"] == "design"
    assert not any("bakery" in i["text"].lower() for i in fresh["items"])


def test_reg_25_26_empty_claims_trust_state_and_blocked_unverified_confirmed_move() -> None:
    """Scenarios 25 & 26: Zero-claim Trust Report avoids fake 100%, and unsupported moves to Confirmed fail."""
    empty_recalc = client.post(
        "/brief/recalculate",
        json={
            "original_request": "Build a website for my bakery.",
            "project_type": "website",
            "items": [],
            "contradictions": [],
            "vague_phrases": [],
        },
    ).json()
    assert empty_recalc["trust_report"]["total_claims_checked"] == 0
    assert empty_recalc["trust_report"]["verification_rate"] == 0.0
    assert "no claims" in (empty_recalc["trust_report"].get("status_message") or "").lower()

    fake_move = client.post(
        "/brief/recalculate",
        json={
            "original_request": "Build a website for my bakery.",
            "project_type": "website",
            "items": [
                {
                    "id": "fake-conf",
                    "text": "Target users: 500 corporate enterprise admins",
                    "category": "target_users",
                    "status": "confirmed",
                    "quote": None,
                    "start": None,
                    "end": None,
                }
            ],
            "contradictions": [],
            "vague_phrases": [],
        },
    ).json()
    assert fake_move["items"][0]["status"] != "confirmed"


def test_reg_27_28_29_30_revalidation_exports_and_budget_conflict_resolution() -> None:
    """Scenarios 27-30: Restored edit revalidation, synchronized final_brief export fields, and conflict resolution."""
    orig = "Build a website for my bakery. The budget is ₹30,000."
    reply = "Our budget is ₹45,000. We do not want online payments."
    rep = client.post(
        "/analyze/reply",
        json={"original_request": orig, "client_reply": reply, "provider": "demo"},
    ).json()
    analysis = rep["analysis"]
    budget_conflict = next(c for c in analysis["contradictions"] if "budget" in c["title"].lower())

    resolved = client.post(
        "/brief/resolve-conflict",
        json={
            "original_request": orig,
            "client_reply": reply,
            "project_type": analysis["project_type"],
            "items": analysis["items"],
            "contradictions": analysis["contradictions"],
            "vague_phrases": analysis["vague_phrases"],
            "conflict_id": budget_conflict["id"],
            "chosen_side": "new",
        },
    ).json()
    assert "45,000" in resolved["chosen_answer"]
    assert resolved["trust_report"]["contradictions_count"] == 0
    assert resolved["readiness"]["score"] >= analysis["readiness"]["score"]
    assert any("payment" in line.lower() for line in resolved["final_brief"]["confirmed_exclusions"])

    # Scenario 27/29: simulate reopening an edited brief with an unsupported edit
    bad_edit = dict(resolved["items"][0])
    bad_edit["text"] = "Target users: 800 university students"
    bad_edit["manually_edited"] = True
    bad_edit["original_text"] = resolved["items"][0]["text"]
    reopened = client.post(
        "/brief/recalculate",
        json={
            "original_request": orig,
            "client_reply": reply,
            "project_type": "website",
            "items": [bad_edit] + resolved["items"][1:],
            "contradictions": resolved["contradictions"],
            "vague_phrases": analysis["vague_phrases"],
        },
    ).json()
    assert reopened["items"][0]["verification_state"] == "rejected"
    assert not any("800 university students" in line for line in reopened["final_brief"]["confirmed_scope"])


# =====================================================================
# MANDATORY SUPERSEDED SYNCHRONIZATION TESTS (CHAINS + EXPORTS + RELOAD)
# =====================================================================


def test_mandatory_budget_chain_36k_48k_55k_only_55k_actively_confirmed() -> None:
    """₹36,000 -> ₹48,000 -> ₹55,000 keeps ONLY ₹55,000 actively confirmed without inflating readiness/counts."""
    orig = "Build a website for my bakery. The budget is ₹36,000."
    init = client.post("/analyze", json={"request_text": orig, "provider": "demo"}).json()

    r1_txt = "Correction: our final approved budget is ₹48,000 instead of ₹36,000."
    r1 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": r1_txt,
            "previous_readiness_score": init["readiness"]["score"],
            "provider": "demo",
        },
    ).json()

    # After step 1: only ₹48,000 active, never both ₹36,000 and ₹48,000!
    active_conf_1 = [i["text"] for i in r1["analysis"]["items"] if i["status"] == "confirmed"]
    assert any("48,000" in t for t in active_conf_1)
    assert not any("36,000" in t for t in active_conf_1)
    assert r1["confirmed_after"] == r1["confirmed_before"]
    assert r1["after_score"] == r1["before_score"]
    assert not any("36,000" in line for line in r1["analysis"]["final_brief"]["budget_and_timeline"])
    assert not any("36,000" in line for line in r1["analysis"]["final_brief"]["confirmed_scope"])

    # Step 2: ₹48,000 -> ₹55,000
    r2_txt = f"{r1_txt}\n\nUpdated budget: ₹55,000."
    r2 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": r2_txt,
            "previous_reply": r1_txt,
            "reply_history": r1["reply_history"],
            "previous_readiness_score": r1["after_score"],
            "provider": "demo",
        },
    ).json()

    active_conf_2 = [i["text"] for i in r2["analysis"]["items"] if i["status"] == "confirmed"]
    assert any("55,000" in t for t in active_conf_2)
    assert not any("36,000" in t or "48,000" in t for t in active_conf_2)
    assert r2["confirmed_after"] == r1["confirmed_after"]
    assert r2["after_score"] == r1["after_score"]
    assert len(r2["superseded_requirements"]) >= 2
    assert r2["analysis"]["trust_report"]["superseded_claims_count"] >= 2
    assert not any("36,000" in c.get("quote", "") or "48,000" in c.get("quote", "") for c in r2["analysis"]["trust_report"]["verified_claims"])
    assert not any("36,000" in line or "48,000" in line for line in r2["analysis"]["final_brief"]["budget_and_timeline"])
    assert any("55,000" in line for line in r2["analysis"]["final_brief"]["budget_and_timeline"])

    # Simulate browser reload / recalculate persistence parity
    recalc = client.post(
        "/brief/recalculate",
        json={
            "original_request": orig,
            "client_reply": r2_txt,
            "project_type": "website",
            "items": r2["analysis"]["items"],
            "contradictions": r2["analysis"]["contradictions"],
            "vague_phrases": r2["analysis"]["vague_phrases"],
        },
    ).json()
    assert not any("36,000" in i["text"] or "48,000" in i["text"] for i in recalc["items"] if i["status"] == "confirmed")
    assert any("55,000" in i["text"] for i in recalc["items"] if i["status"] == "confirmed")


def test_mandatory_deadline_chain_12mar_28mar_5apr_only_5apr_confirmed() -> None:
    """12 March 2027 -> 28 March 2027 -> 5 April 2027 keeps ONLY 5 April 2027 actively confirmed."""
    orig = "Build a website for my bakery. Deadline: 12 March 2027."
    init = client.post("/analyze", json={"request_text": orig, "provider": "demo"}).json()

    r1_txt = "Correction: revised deadline is 28 March 2027 instead of 12 March 2027."
    r1 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": r1_txt,
            "previous_readiness_score": init["readiness"]["score"],
            "provider": "demo",
        },
    ).json()
    active_1 = [i["text"] for i in r1["analysis"]["items"] if i["status"] == "confirmed"]
    assert any("28 March 2027" in t for t in active_1)
    assert not any("12 March 2027" in t for t in active_1)
    dl_chk_1 = next(c for c in r1["analysis"]["checklist"] if c["key"] == "deadline")
    assert "28 March 2027" in (dl_chk_1["quote"] or "")

    r2_txt = f"{r1_txt}\n\nUpdated deadline: 5 April 2027."
    r2 = client.post(
        "/analyze/reply",
        json={
            "original_request": orig,
            "client_reply": r2_txt,
            "previous_reply": r1_txt,
            "reply_history": r1["reply_history"],
            "previous_readiness_score": r1["after_score"],
            "provider": "demo",
        },
    ).json()
    active_2 = [i["text"] for i in r2["analysis"]["items"] if i["status"] == "confirmed"]
    assert any("5 April 2027" in t for t in active_2)
    assert not any("12 March 2027" in t or "28 March 2027" in t for t in active_2)
    dl_chk_2 = next(c for c in r2["analysis"]["checklist"] if c["key"] == "deadline")
    assert "5 April 2027" in (dl_chk_2["quote"] or "")
    assert r2["confirmed_after"] == init["readiness"]["confirmed_count"]
    assert not any("12 March 2027" in line or "28 March 2027" in line for line in r2["analysis"]["final_brief"]["budget_and_timeline"])


def test_mandatory_pages_and_platform_corrections_plus_excluded_questions_removed() -> None:
    """Five pages -> Eight pages; Android and iOS -> iOS only; excluded items never spawn follow-up questions."""
    # Five pages -> Eight pages
    pages_res = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build a website for my bakery. The site needs five pages.",
            "client_reply": "Correction: make it eight pages instead of five pages.",
            "provider": "demo",
        },
    ).json()
    active_pages = [i["text"].lower() for i in pages_res["analysis"]["items"] if i["status"] == "confirmed"]
    assert any("eight pages" in t for t in active_pages)
    assert not any("five pages" in t for t in active_pages)
    pg_chk = next(c for c in pages_res["analysis"]["checklist"] if c["key"] == "number_of_pages")
    assert "eight pages" in (pg_chk["quote"] or "").lower()

    # Android and iOS -> iOS only
    plat_res = client.post(
        "/analyze/reply",
        json={
            "original_request": "Build a mobile app for Android and iOS.",
            "client_reply": "Correction: switch to iOS only instead of Android and iOS.",
            "provider": "demo",
        },
    ).json()
    active_req = [
        i["text"].lower()
        for i in plat_res["analysis"]["items"]
        if i["status"] == "confirmed" and i.get("polarity") != "excluded"
    ]
    excluded_req = [
        i["text"].lower()
        for i in plat_res["analysis"]["items"]
        if i["status"] == "confirmed" and i.get("polarity") == "excluded"
    ]
    assert any("ios" in t for t in active_req)
    assert not any("android and ios" in t for t in active_req)
    assert any("android" in t for t in excluded_req)
    assert not any("android" in d["label"].lower() and "ios" not in d["label"].lower() for d in plat_res["analysis"]["deliverables"])

    # Excluded login & payments must not leave irrelevant payment/login follow-up questions
    excl_res = client.post(
        "/analyze",
        json={
            "request_text": "Build an ordering app. We do not want online payments or user login.",
            "provider": "demo",
        },
    ).json()
    q_texts = " ".join(q["question"].lower() for q in excl_res["questions"])
    assert "login" not in q_texts
    assert "payment" not in q_texts
