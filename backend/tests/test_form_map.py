import json
import pytest
from fastapi.testclient import TestClient

from app.db.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    """Reset database tables before each test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


client = TestClient(app)


def _seed_profile(user_id: str = "siddharth_01") -> None:
    client.post(
        "/api/v1/onboard/text",
        json={
            "user_id": user_id,
            "language_hint": "hinglish",
            "transcript": (
                "Hi, mera naam Siddharth Kumar hai. Email iamsid0654@gmail.com hai. "
                "Main MANIT Bhopal se MCA kar raha hoon, 2027 mein graduate hounga aur mera CGPA 7.88 hai. "
                "Mujhe Python, FastAPI, Docker, GitHub Actions, PyTorch aur LLMs aate hain. "
                "Maine PipelineIQ banaya jo CI/CD failures triage karta hai aur MTTT 20 minutes se 30 seconds pe laya. "
                "Main AI/ML aur DevOps Engineer roles ke liye Bengaluru aur Pune relocate karne ke liye open hoon."
            ),
        },
    )


def test_map_form_fields_hybrid_ml_and_tailored():
    _seed_profile()
    payload = {
        "user_id": "siddharth_01",
        "job_title": "Backend & AI Engineer",
        "company_name": "Razorpay",
        "voice_intent": "Highlight my FastAPI and PipelineIQ metrics for this backend role",
        "fields": [
            {"field_id": "f1", "label": "Full Name", "input_type": "text"},
            {"field_id": "f2", "label": "Email Address", "input_type": "email"},
            {"field_id": "f3", "label": "College / University Name", "input_type": "text"},
            {"field_id": "f4", "label": "Current CGPA", "input_type": "text"},
            {"field_id": "f5", "label": "Technical Skills", "input_type": "text"},
            {
                "field_id": "f6",
                "label": "Describe your capstone or key engineering project",
                "input_type": "textarea",
                "max_length": 220,
            },
        ],
    }
    resp = client.post("/api/v1/form/map", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_fields"] == 6
    assert data["ml_mapped_count"] == 5
    assert data["llm_mapped_count"] == 1
    assert data["mapped_count"] == 6

    by_id = {item["field_id"]: item for item in data["results"]}
    assert by_id["f1"]["mapped_value"] == "Siddharth Kumar"
    assert by_id["f1"]["source"] == "profile_ml"
    assert by_id["f2"]["mapped_value"] == "iamsid0654@gmail.com"
    assert by_id["f4"]["mapped_value"] == "7.88"
    assert "Python" in by_id["f5"]["mapped_value"]
    assert by_id["f6"]["source"] == "llm_tailored"
    assert "PipelineIQ" in by_id["f6"]["mapped_value"]
    assert len(by_id["f6"]["mapped_value"]) <= 220


def test_map_form_with_voice_endpoint():
    _seed_profile("siddharth_voice_map")
    fields = [
        {"field_id": "q1", "label": "Applicant Name", "input_type": "text"},
        {"field_id": "q2", "label": "Why should we hire you?", "input_type": "textarea"},
    ]
    files = {"audio": ("intent.webm", b"mock-voice-command-bytes", "audio/webm")}
    data = {
        "user_id": "siddharth_voice_map",
        "job_title": "DevOps Engineer",
        "company_name": "Zerodha",
        "fields_json": json.dumps(fields),
    }
    resp = client.post("/api/v1/form/map-voice", data=data, files=files)
    assert resp.status_code == 200
    body = resp.json()
    assert body["ml_mapped_count"] == 1
    assert body["llm_mapped_count"] == 1


def test_map_form_missing_profile_returns_404():
    resp = client.post(
        "/api/v1/form/map",
        json={
            "user_id": "unknown_user",
            "fields": [{"field_id": "f1", "label": "Full Name", "input_type": "text"}],
        },
    )
    assert resp.status_code == 404


def test_learn_from_form_and_autofill_future_forms():
    _seed_profile("siddharth_learn")
    learn_resp = client.post(
        "/api/v1/form/learn",
        json={
            "user_id": "siddharth_learn",
            "learned_fields": [
                {"label": "Expected CTC (LPA)", "value": "10 LPA"},
                {"label": "T-Shirt Size", "value": "L"},
            ],
        },
    )
    assert learn_resp.status_code == 200
    assert learn_resp.json()["learned_count"] == 2

    map_resp = client.post(
        "/api/v1/form/map",
        json={
            "user_id": "siddharth_learn",
            "fields": [
                {"field_id": "c1", "label": "Expected CTC", "input_type": "text"},
                {"field_id": "c2", "label": "T-Shirt Size", "input_type": "text"},
            ],
        },
    )
    assert map_resp.status_code == 200
    by_id = {item["field_id"]: item for item in map_resp.json()["results"]}
    assert by_id["c1"]["source"] == "profile_ml"
    assert by_id["c1"]["mapped_value"] == "10 LPA"
    assert by_id["c2"]["source"] == "profile_ml"
    assert by_id["c2"]["mapped_value"] == "L"


def test_onboard_extracts_custom_facts():
    resp = client.post(
        "/api/v1/onboard/text",
        json={
            "user_id": "siddharth_extra",
            "transcript": (
                "My name is Siddharth Kumar. I know Python and Docker. "
                "My 12th percentage is 89%, expected CTC is 12 LPA, and I solved 800+ LeetCode problems."
            ),
        },
    )
    assert resp.status_code == 200
    facts = resp.json()["profile"]["custom_facts"]
    assert facts["12th_percentage"] == "89%"
    assert facts["expected_ctc"] == "12 LPA"
    assert "800+" in facts["coding_achievements"]
