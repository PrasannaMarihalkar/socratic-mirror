import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core import rate_limit as rl  # noqa: E402
from app.main import app  # noqa: E402
from app.services import db, depth_classifier, frustration_detector, socratic_engine  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_rate_buckets():
    rl._RATE_BUCKETS.clear()
    yield
    rl._RATE_BUCKETS.clear()


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_chat_response_preserves_session_complete_at_depth_8(monkeypatch):
    monkeypatch.setattr(db, "save_turn", lambda **kwargs: {"id": "turn-1"})
    monkeypatch.setattr(db, "update_session", lambda *args, **kwargs: None)

    resp = client.post(
        "/api/v1/chat/probe",
        json={
            "session_id": "sess-123",
            "student_message": "My assumption changed because energy is conserved.",
            "topic": "Conservation of Energy",
            "conversation_history": [
                {"role": "assistant", "content": "What assumption changed during this dialogue?"}
            ],
            "current_depth": 8,
            "language": "english",
            "turn_number": 3,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_complete"] is True
    assert data["depth_used"] == 8


def test_chat_probe_rejects_oversized_and_invalid_inputs():
    oversized = client.post(
        "/api/v1/chat/probe",
        json={
            "session_id": "sess-1",
            "student_message": "x" * 4001,
            "topic": "Recursion",
        },
    )
    assert oversized.status_code == 422

    bad_depth = client.post(
        "/api/v1/chat/probe",
        json={
            "session_id": "sess-1",
            "student_message": "Hello",
            "topic": "Recursion",
            "current_depth": 9,
        },
    )
    assert bad_depth.status_code == 422

    bad_lang = client.post(
        "/api/v1/chat/probe",
        json={
            "session_id": "sess-1",
            "student_message": "Hello",
            "topic": "Recursion",
            "language": "french",
        },
    )
    assert bad_lang.status_code == 422


def test_db_update_session_is_monotonic(monkeypatch):
    captured = {}

    class FakeQuery:
        def __init__(self, table_name):
            self.table_name = table_name
            self.mode = None

        def select(self, *args):
            self.mode = "select"
            return self

        def update(self, payload):
            self.mode = "update"
            captured["payload"] = payload
            return self

        def eq(self, *args):
            return self

        def execute(self):
            res = MagicMock()
            res.data = [{"max_depth_reached": 6}] if self.mode == "select" else [{}]
            return res

    fake_client = MagicMock()
    fake_client.table.side_effect = lambda name: FakeQuery(name)
    monkeypatch.setattr(db, "get_supabase", lambda: fake_client)

    db.update_session("sess-1", new_depth=3, turn_count=5)
    assert captured["payload"]["max_depth_reached"] == 6
    assert captured["payload"]["turn_count"] == 5


def test_rate_limiter_enforces_429(monkeypatch):
    monkeypatch.setattr(db, "create_session", lambda topic, language: {"id": "s1", "topic": topic, "language": language})
    for _ in range(20):
        r = client.post("/api/v1/session/start", json={"topic": "Pointers", "language": "english"})
        assert r.status_code == 200
    r_blocked = client.post("/api/v1/session/start", json={"topic": "Pointers", "language": "english"})
    assert r_blocked.status_code == 429


def test_depth_classifier_and_frustration_detector():
    score = frustration_detector.compute_frustration_score("idk just tell me", 3)
    assert 0.0 <= score <= 1.0
    next_d = depth_classifier.classify_next_depth(
        "Because force equals mass times acceleration, doubling mass halves acceleration.",
        current_depth=2,
        turn_number=2,
    )
    assert 1 <= next_d <= 8


def test_generate_probe_uses_lazy_groq_mock(monkeypatch):
    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock(message=MagicMock(content="What evidence supports that?"))]
    fake_groq = MagicMock()
    fake_groq.chat.completions.create.return_value = fake_resp

    monkeypatch.setattr(socratic_engine, "get_groq_client", lambda: fake_groq)
    monkeypatch.setattr(db, "save_turn", lambda **kwargs: {"id": "t1"})
    monkeypatch.setattr(db, "update_session", lambda *args, **kwargs: None)

    out = socratic_engine.generate_probe(
        session_id="sess-1",
        student_message="Gravity pulls objects downward.",
        topic="Gravity",
        conversation_history=[],
        current_depth=1,
        language="english",
        consecutive_short_responses=0,
        turn_number=1,
    )
    assert out["probe"] == "What evidence supports that?"
    assert out["session_complete"] is False
