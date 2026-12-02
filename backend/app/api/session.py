from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from app.core.rate_limit import rate_limit
from app.services import db

router = APIRouter(prefix="/session", tags=["Session"])


class CreateSessionRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=200)
    language: Literal["english", "kannada"] = "english"


@router.post("/start", dependencies=[Depends(rate_limit(20, 60))])
def start_session(req: CreateSessionRequest):
    session = db.create_session(req.topic, req.language)
    return {
        "session_id": session["id"],
        "topic": session["topic"],
        "language": session["language"],
        "status": "started",
    }


@router.post("/{session_id}/end", dependencies=[Depends(rate_limit(20, 60))])
def finish_session(session_id: str):
    db.end_session(session_id)
    return {"session_id": session_id, "status": "ended"}


@router.get("/{session_id}/turns", dependencies=[Depends(rate_limit(60, 60))])
def get_turns(session_id: str):
    turns = db.get_session_turns(session_id)
    return {"session_id": session_id, "turns": turns}
