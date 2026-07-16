"""AI Assistant schemas."""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = Field(
        None, description="Continue an existing session; auto-created if omitted"
    )


class AIFunctionCall(BaseModel):
    name: str
    arguments: Dict[str, Any] = {}
    result: Optional[Any] = None


class AIChatResponse(BaseModel):
    session_id: str
    reply: str
    function_calls: List[AIFunctionCall] = []
    timestamp: datetime


class AIHistoryMessage(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None
    function_calls: Optional[List[Dict[str, Any]]] = None


class AIHistoryResponse(BaseModel):
    session_id: str
    messages: List[AIHistoryMessage]
    created_at: Optional[datetime] = None
