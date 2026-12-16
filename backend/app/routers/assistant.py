import json
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import AssistantConversation, AssistantMessage, User
from app.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantConversationDetailResponse,
    AssistantConversationSummary,
    AssistantMessageResponse,
)
from app.services.assistant_service import generate_assistant_reply

router = APIRouter(prefix="/api/assistant", tags=["Nexora AI Assistant"])


def _serialize_message(m: AssistantMessage) -> AssistantMessageResponse:
    meta = {}
    if m.metadata_json:
        try:
            meta = json.loads(m.metadata_json)
        except Exception:
            meta = {}
    return AssistantMessageResponse(
        id=m.id,
        role=m.role,
        content=m.content,
        metadata=meta,
        created_at=m.created_at,
    )


@router.get("/conversations", response_model=List[AssistantConversationSummary])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(AssistantConversation)
        .filter(AssistantConversation.user_id == current_user.id)
        .order_by(AssistantConversation.updated_at.desc(), AssistantConversation.id.desc())
        .limit(40)
        .all()
    )
    results = []
    for c in convs:
        count = (
            db.query(AssistantMessage)
            .filter(AssistantMessage.conversation_id == c.id, AssistantMessage.user_id == current_user.id)
            .count()
        )
        results.append(
            AssistantConversationSummary(
                id=c.id,
                title=c.title,
                updated_at=c.updated_at,
                message_count=count,
            )
        )
    return results


@router.post("/conversations", response_model=AssistantConversationSummary, status_code=201)
def create_conversation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = AssistantConversation(user_id=current_user.id, title="New Conversation")
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return AssistantConversationSummary(
        id=conv.id,
        title=conv.title,
        updated_at=conv.updated_at,
        message_count=0,
    )


@router.get("/conversations/{conversation_id}", response_model=AssistantConversationDetailResponse)
def get_conversation_detail(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AssistantConversation)
        .filter(
            AssistantConversation.id == conversation_id,
            AssistantConversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = (
        db.query(AssistantMessage)
        .filter(
            AssistantMessage.conversation_id == conv.id,
            AssistantMessage.user_id == current_user.id,
        )
        .order_by(AssistantMessage.id.asc())
        .all()
    )
    return AssistantConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        updated_at=conv.updated_at,
        messages=[_serialize_message(m) for m in msgs],
    )


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AssistantConversation)
        .filter(
            AssistantConversation.id == conversation_id,
            AssistantConversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"deleted": True}


@router.delete("/conversations")
def clear_all_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(AssistantConversation)
        .filter(AssistantConversation.user_id == current_user.id)
        .all()
    )
    for c in convs:
        db.delete(c)
    db.commit()
    return {"cleared": True}


@router.post("/chat", response_model=AssistantChatResponse)
def chat_with_assistant(
    payload: AssistantChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_text = payload.message.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    conv = None
    if payload.conversation_id is not None:
        conv = (
            db.query(AssistantConversation)
            .filter(
                AssistantConversation.id == payload.conversation_id,
                AssistantConversation.user_id == current_user.id,
            )
            .first()
        )
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        title = user_text[:60] + ("..." if len(user_text) > 60 else "")
        conv = AssistantConversation(user_id=current_user.id, title=title)
        db.add(conv)
        db.flush()

    history = (
        db.query(AssistantMessage)
        .filter(
            AssistantMessage.conversation_id == conv.id,
            AssistantMessage.user_id == current_user.id,
        )
        .order_by(AssistantMessage.id.asc())
        .all()
    )

    if conv.title == "New Conversation" and not history:
        conv.title = user_text[:60] + ("..." if len(user_text) > 60 else "")

    reply_text, assistant_mode, llm_configured, reply_style = generate_assistant_reply(
        db=db,
        user=current_user,
        message=user_text,
        history=history,
        language=payload.language,
    )

    tts_lang = "te" if reply_style == "telugu_script" else "en"

    user_msg = AssistantMessage(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=user_text,
        metadata_json=json.dumps({"language": payload.language}),
    )
    assistant_msg = AssistantMessage(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=reply_text,
        metadata_json=json.dumps(
            {
                "language": payload.language,
                "reply_style": reply_style,
                "tts_lang": tts_lang,
                "assistant_mode": assistant_mode,
                "llm_configured": llm_configured,
            }
        ),
    )
    conv.updated_at = datetime.now(timezone.utc)
    db.add(user_msg)
    db.add(assistant_msg)
    db.commit()
    db.refresh(conv)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AssistantChatResponse(
        conversation_id=conv.id,
        title=conv.title,
        llm_configured=llm_configured,
        assistant_mode=assistant_mode,
        user_message=_serialize_message(user_msg),
        assistant_message=_serialize_message(assistant_msg),
    )
