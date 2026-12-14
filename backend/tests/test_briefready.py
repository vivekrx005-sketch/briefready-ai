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
    assert len(samples_resp.json()) == 20

    bench_resp = client.post("/trust-report/benchmark")
    assert bench_resp.status_code == 200
    b = bench_resp.json()

    assert b["total_tests"] == 20
    assert b["passed_tests"] == 20
    assert b["failed_tests"] == 0
    assert b["total_claims_checked"] > 0
    assert b["total_verified_claims"] > 0
    assert b["total_rejected_claims"] > 0
    assert 0.0 < b["overall_verification_rate"] < 100.0
    assert len(b["results"]) == 20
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
