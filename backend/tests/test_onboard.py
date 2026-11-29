import pytest
from fastapi.testclient import TestClient

from app.db.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    """Reset database tables before each test for clean isolation."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


client = TestClient(app)


def test_root_serves_web_app():
    response = client.get("/")
    assert response.status_code == 200
    assert "ApplyBol" in response.text


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "ApplyBol API"


def test_onboard_with_text_hinglish():
    payload = {
        "user_id": "siddharth_01",
        "language_hint": "hinglish",
        "transcript": (
            "Hi, mera naam Siddharth Kumar hai. Main MANIT Bhopal se MCA kar raha hoon, "
            "2027 mein graduate hounga aur mera CGPA 7.88 hai. Mujhe Python, FastAPI, Docker, "
            "GitHub Actions, PyTorch aur LLMs aate hain. Maine PipelineIQ banaya jo CI/CD failures "
            "triage karta hai aur MTTT 20 minutes se 30 seconds pe laya. Main AI/ML aur DevOps "
            "Engineer roles ke liye Bengaluru aur Pune relocate karne ke liye open hoon."
        ),
    }
    response = client.post("/api/v1/onboard/text", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == "siddharth_01"
    assert data["profile"]["full_name"] == "Siddharth Kumar"
    assert "Python" in data["profile"]["skills"]
    assert "FastAPI" in data["profile"]["skills"]
    assert "Docker" in data["profile"]["skills"]
    assert data["profile"]["education"][0]["degree"] == "MCA"
    assert data["profile"]["education"][0]["cgpa_or_percentage"] == "7.88"
    assert data["profile"]["projects"][0]["title"] == "PipelineIQ"
    assert "Bengaluru" in data["profile"]["preferences"]["preferred_locations"]


def test_onboard_with_voice_mock_audio():
    files = {"audio": ("sample.webm", b"fake-audio-bytes-for-mock-asr", "audio/webm")}
    data = {"user_id": "siddharth_voice", "language_hint": "hinglish"}
    response = client.post("/api/v1/onboard/voice", data=data, files=files)
    assert response.status_code == 200
    body = response.json()
    assert body["asr_provider"] == "mock"
    assert body["profile"]["full_name"] == "Siddharth Kumar"

    get_resp = client.get("/api/v1/profile/siddharth_voice")
    assert get_resp.status_code == 200
    assert get_resp.json()["profile"]["full_name"] == "Siddharth Kumar"


def test_onboard_with_empty_audio_returns_400():
    files = {"audio": ("empty.webm", b"", "audio/webm")}
    data = {"user_id": "siddharth_empty"}
    response = client.post("/api/v1/onboard/voice", data=data, files=files)
    assert response.status_code == 400


def test_update_profile():
    client.post(
        "/api/v1/onboard/text",
        json={
            "user_id": "siddharth_edit",
            "transcript": "My name is Siddharth Kumar. I know Python and Docker.",
        },
    )
    updated_profile = {
        "full_name": "Siddharth Kumar",
        "email": "iamsid0654@gmail.com",
        "preferred_language": "hinglish",
        "skills": ["Python", "Docker", "FastAPI", "Kubernetes"],
        "education": [],
        "projects": [],
        "preferences": {
            "target_roles": ["DevOps Engineer"],
            "preferred_locations": ["Remote"],
            "open_to_relocate": True,
            "notice_period_days": 0,
        },
    }
    put_resp = client.put("/api/v1/profile/siddharth_edit", json=updated_profile)
    assert put_resp.status_code == 200
    assert put_resp.json()["profile"]["email"] == "iamsid0654@gmail.com"
    assert "Kubernetes" in put_resp.json()["profile"]["skills"]
