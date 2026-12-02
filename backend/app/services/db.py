from datetime import datetime, timezone
from typing import Optional
from supabase import Client, create_client
from app.core.config import get_settings

_supabase_client: Optional[Client] = None


def get_supabase() -> Client:
    global _supabase_client
    if _supabase_client is None:
        cfg = get_settings()
        if not cfg.supabase_url or not cfg.supabase_key:
            raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be configured")
        _supabase_client = create_client(cfg.supabase_url, cfg.supabase_key)
    return _supabase_client


def create_session(topic: str, language: str) -> dict:
    result = (
        get_supabase()
        .table("sessions")
        .insert({"topic": topic, "language": language})
        .execute()
    )
    if not result.data:
        raise RuntimeError("Failed to create session in database")
    return result.data[0]


def save_turn(
    session_id: str,
    turn_number: int,
    student_message: str,
    probe_question: str,
    depth_level: int,
    depth_label: str,
    frustration_score: float,
) -> dict:
    result = (
        get_supabase()
        .table("turns")
        .insert({
            "session_id": session_id,
            "turn_number": turn_number,
            "student_message": student_message,
            "probe_question": probe_question,
            "depth_level": depth_level,
            "depth_label": depth_label,
            "frustration_score": frustration_score,
        })
        .execute()
    )
    if not result.data:
        raise RuntimeError("Failed to persist conversation turn")
    return result.data[0]


def update_session(session_id: str, new_depth: int, turn_count: int) -> None:
    client = get_supabase()
    existing = (
        client.table("sessions")
        .select("max_depth_reached")
        .eq("id", session_id)
        .execute()
    )
    prev_max = 1
    if existing.data:
        prev_max = existing.data[0].get("max_depth_reached") or 1
    client.table("sessions").update({
        "max_depth_reached": max(prev_max, new_depth),
        "turn_count": turn_count,
    }).eq("id", session_id).execute()


def end_session(session_id: str) -> None:
    get_supabase().table("sessions").update({
        "ended_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", session_id).execute()


def get_session_turns(session_id: str) -> list:
    result = (
        get_supabase()
        .table("turns")
        .select("*")
        .eq("session_id", session_id)
        .order("turn_number")
        .execute()
    )
    return result.data or []
