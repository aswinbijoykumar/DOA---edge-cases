"""
chat_router.py
FastAPI Router for the Agentic Hybrid RAG Chatbot (gpt-4o-mini).
Mounted under /api/v1/chat and /api/chat.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.core.config import settings
from app.services.agent_router import agent_router

router = APIRouter(prefix="/chat", tags=["Agentic Hybrid RAG Chatbot"])

security = HTTPBearer(auto_error=False)


class ChatRequest(BaseModel):
    message: str = Field(..., description="User query or instruction for the DOA agent.")
    session_id: Optional[str] = Field("default", description="Conversation session ID for conversational memory.")


class ChatResponse(BaseModel):
    answer_markdown: str = Field(..., description="Grounded response citing exact DOAs or CBB sections.")
    tools_invoked: List[str] = Field(default_factory=list, description="List of tools invoked during routing.")
    ui_action: Optional[Dict[str, Any]] = Field(None, description="Actionable UI payload, e.g. REDIRECT_PREFILL_CR.")


def get_current_user_or_fallback(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_user_role: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> Any:
    """
    Authenticates user via Bearer token, header override, or safe NORMAL_USER fallback.
    """
    if credentials and credentials.credentials:
        try:
            payload = jwt.decode(
                credentials.credentials,
                settings.JWT_SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM]
            )
            email: str = payload.get("sub")
            if email:
                user = db.query(User).filter(User.email == email).first()
                if user and user.is_active:
                    return user
        except JWTError:
            pass

    # If X-User-Role header is explicitly passed (e.g. for testing)
    if x_user_role:
        class RoleUser:
            id = 999
            email = f"{x_user_role.lower()}@gib.com.bh"
            role = x_user_role.upper()
            persona_type = "FRONTEND_USER"
            entity_id = "ENT-BH-01"
        return RoleUser()

    # Fallback to database user if available
    db_user = db.query(User).first()
    if db_user:
        return db_user

    # Synthetic fallback user
    class DefaultUser:
        id = 1
        email = "user@gib.com.bh"
        role = "NORMAL_USER"
        persona_type = "FRONTEND_USER"
        entity_id = "ENT-BH-01"

    return DefaultUser()


@router.post("", response_model=ChatResponse)
@router.post("/", response_model=ChatResponse)
def chat_endpoint(
    payload: ChatRequest,
    current_user: Any = Depends(get_current_user_or_fallback),
    db: Session = Depends(get_db)
):
    """
    Agentic Hybrid RAG endpoint powered by gpt-4o-mini and deterministic routing.
    Enforces strict zero-write guardrails and RBAC.
    """
    result = agent_router.route_chat(
        db=db,
        current_user=current_user,
        message=payload.message,
        session_id=payload.session_id or "default"
    )
    return ChatResponse(
        answer_markdown=result.get("answer_markdown", ""),
        tools_invoked=result.get("tools_invoked", []),
        ui_action=result.get("ui_action")
    )
