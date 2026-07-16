"""AI Assistant routes — Gemini function-calling."""
from fastapi import APIRouter

from app.core.dependencies import DbSession, OptionalUser
from app.schemas.ai import AIChatRequest, AIChatResponse, AIFunctionCall, AIHistoryResponse, AIHistoryMessage
from app.schemas.user import MessageResponse
from app.services.ai_service import AIService

router = APIRouter(prefix="/ai", tags=["AI Assistant"])


@router.post("/chat", response_model=AIChatResponse)
async def chat(data: AIChatRequest, db: DbSession, user: OptionalUser):
    service = AIService(db)
    result = await service.chat(
        message=data.message,
        session_id=data.session_id,
        user=user,
    )
    return AIChatResponse(
        session_id=result["session_id"],
        reply=result["reply"],
        function_calls=[
            AIFunctionCall(
                name=fc["name"],
                arguments=fc.get("arguments") or {},
                result=fc.get("result"),
            )
            for fc in result.get("function_calls") or []
        ],
        timestamp=result["timestamp"],
    )


@router.get("/history/{session_id}", response_model=AIHistoryResponse)
async def history(session_id: str, db: DbSession, user: OptionalUser):
    service = AIService(db)
    conv = await service.get_history(session_id, user)
    messages = []
    for m in conv.messages or []:
        messages.append(
            AIHistoryMessage(
                role=m.get("role", "user"),
                content=m.get("content", ""),
                timestamp=m.get("timestamp"),
                function_calls=m.get("function_calls"),
            )
        )
    return AIHistoryResponse(
        session_id=conv.session_id,
        messages=messages,
        created_at=conv.created_at,
    )


@router.delete("/history/{session_id}", response_model=MessageResponse)
async def clear_history(session_id: str, db: DbSession, user: OptionalUser):
    service = AIService(db)
    await service.clear_history(session_id, user)
    return MessageResponse(message="Conversation cleared")
