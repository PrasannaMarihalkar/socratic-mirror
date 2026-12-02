from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from app.core.rate_limit import rate_limit
from app.services.socratic_engine import generate_probe

router = APIRouter(prefix="/chat", tags=["Chat"])


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=128)
    student_message: str = Field(..., min_length=1, max_length=4000)
    topic: str = Field(..., min_length=1, max_length=200)
    conversation_history: list[HistoryMessage] = Field(default_factory=list, max_length=40)
    current_depth: int = Field(default=1, ge=1, le=8)
    language: Literal["english", "kannada"] = "english"
    consecutive_short_responses: int = Field(default=0, ge=0, le=50)
    turn_number: int = Field(default=1, ge=1, le=200)


class ChatResponse(BaseModel):
    probe: str
    depth_used: int
    depth_label: str
    next_depth: int
    frustration_score: float
    turn_number: int
    session_complete: bool = False


@router.post("/probe", response_model=ChatResponse, dependencies=[Depends(rate_limit(30, 60))])
def get_probe(req: ChatRequest):
    result = generate_probe(
        session_id=req.session_id,
        student_message=req.student_message,
        topic=req.topic,
        conversation_history=[m.model_dump() for m in req.conversation_history],
        current_depth=req.current_depth,
        language=req.language,
        consecutive_short_responses=req.consecutive_short_responses,
        turn_number=req.turn_number,
    )
    return ChatResponse(**result)
