"""Comprehensive tests for BriefReady backend (rules, validator, risk radar, scoring, API)."""

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Ensure backend/ is importable when running pytest from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.evidence_validator import verify_contradictions_evidence, verify_requirements_evidence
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


def _assert_all_quotes_verified(request_text: str, data: dict) -> None:
    """Core invariant: no Confirmed item may exist without an exact verbatim quote & valid offsets."""
    for item in data["items"]:
        if item["status"] == "confirmed":
            assert item["quote"], f"Confirmed item missing quote: {item}"
            assert item["start"] is not None and item["end"] is not None
            sliced = request_text[item["start"] : item["end"]]
            assert sliced == item["quote"], (
                f"Offset slice {sliced!r} != quote {item['quote']!r}"
            )
        if item["status"] == "missing":
            assert item["quote"] is None

    for c in data["contradictions"]:
        assert c["quote_a"] in request_text
        assert c["quote_b"] in request_text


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

    # Confirm unfinalized items are NEVER classified as confirmed
    for item in data["items"]:
        if "sensor specifications" in item["text"].lower():
            assert item["status"] != "confirmed"

    # Budget and timeline should be confirmed with verbatim quotes
    confirmed_texts = " ".join(i["text"] for i in data["items"] if i["status"] == "confirmed")
    assert "40,000" in confirmed_texts
    assert "15 days" in confirmed_texts

    # Vague phrases, contradictions, risks, and blocking questions present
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

    # Higher readiness than the bare one-liner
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

    # Deliverable supported in AquaShare -> confirmed with verbatim quote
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

    # Unrequested deliverable -> assumed (never confirmed!), creates question & risk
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
