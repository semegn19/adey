"""Private Messaging REST & WebSocket API endpoints (F-10)."""

import asyncio
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import ActorContext, require_not_suspended, require_registered_user
from app.core.exceptions import UnauthorizedError
from app.core.security import create_jwt_token, decode_jwt_token
from app.modules.auth.models import UserAccount
from app.modules.messaging.schemas import (
    ConversationResponse,
    MessageResponse,
    SendMessageRequest,
    StartConversationRequest,
)
from app.modules.messaging.service import (
    block_profile,
    delete_own_message,
    leave_conversation,
    list_conversations,
    list_messages,
    respond_to_request,
    send_message,
    start_conversation,
    unblock_profile,
)
from app.modules.messaging.ws_manager import ws_manager

messaging_router = APIRouter(tags=["messaging"])


@messaging_router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: StartConversationRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationResponse:
    """Start peer, professional, or organization support chat (FR-062 enforced)."""
    return await start_conversation(
        db,
        initiator=actor,
        target_profile_id=payload.target_profile_id,
        organization_id=payload.organization_id,
        initial_message=payload.initial_message,
    )


@messaging_router.get("/conversations", response_model=list[ConversationResponse])
async def get_my_conversations(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ConversationResponse]:
    """List caller's conversations with pseudonymous peer info."""
    return await list_conversations(db, user_id=actor.subject_id)


@messaging_router.post(
    "/conversations/{conversation_id}/accept",
    response_model=ConversationResponse,
)
async def accept_conversation(
    conversation_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationResponse:
    """Accept a pending peer message request."""
    return await respond_to_request(
        db,
        conversation_id=conversation_id,
        recipient_user_id=actor.subject_id,
        accept=True,
    )


@messaging_router.post(
    "/conversations/{conversation_id}/decline",
    response_model=ConversationResponse,
)
async def decline_conversation(
    conversation_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationResponse:
    """Decline a pending peer message request."""
    return await respond_to_request(
        db,
        conversation_id=conversation_id,
        recipient_user_id=actor.subject_id,
        accept=False,
    )


@messaging_router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[MessageResponse]:
    """Retrieve decrypted messages for an active/participating conversation."""
    return await list_messages(db, conversation_id=conversation_id, user_id=actor.subject_id)


@messaging_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_conversation_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Send an encrypted private message and push via WebSocket if peer is online."""
    return await send_message(
        db,
        conversation_id=conversation_id,
        sender_user_id=actor.subject_id,
        body=payload.body,
    )


@messaging_router.delete(
    "/conversations/{conversation_id}/messages/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_message(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Soft-delete one of the sender's own messages."""
    await delete_own_message(
        db,
        conversation_id=conversation_id,
        message_id=message_id,
        user_id=actor.subject_id,
    )


@messaging_router.post(
    "/conversations/{conversation_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def leave_conversation_endpoint(
    conversation_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Leave and archive a conversation from the caller's inbox without blocking."""
    await leave_conversation(db, conversation_id=conversation_id, user_id=actor.subject_id)


@messaging_router.post("/users/{profile_id}/block", status_code=status.HTTP_204_NO_CONTENT)
async def block_user_by_profile(
    profile_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Block another user by their public profile ID."""
    await block_profile(db, blocker_user_id=actor.subject_id, target_profile_id=profile_id)


@messaging_router.delete("/users/{profile_id}/block", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_user_by_profile(
    profile_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Remove a user block."""
    await unblock_profile(db, blocker_user_id=actor.subject_id, target_profile_id=profile_id)


@messaging_router.post("/ws/ticket")
async def issue_websocket_ticket(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
) -> dict[str, str | int]:
    """Mint a 60-second, single-use ticket for WebSocket auth (never place access JWTs in URLs)."""
    assert actor.account is not None
    ttl_seconds = 60
    ticket = create_jwt_token(
        subject=str(actor.subject_id),
        token_type="ws_ticket",
        claims={"tv": actor.account.token_version},
        expires_delta=timedelta(seconds=ttl_seconds),
    )
    return {"ws_ticket": ticket, "expires_in": ttl_seconds}


def _extract_subprotocol_ticket(websocket: WebSocket) -> tuple[str | None, str | None]:
    raw = websocket.headers.get("sec-websocket-protocol", "")
    for item in raw.split(","):
        candidate = item.strip()
        if candidate.startswith("adey-ticket."):
            return candidate.removeprefix("adey-ticket."), candidate
    return None, None


@messaging_router.websocket("/ws/chat")
async def chat_websocket(
    websocket: WebSocket,
    db: Annotated[AsyncSession, Depends(get_db)],
    ticket: Annotated[str | None, Query()] = None,
    token: Annotated[str | None, Query()] = None,
) -> None:
    """Authenticated WebSocket channel using short-lived, single-use tickets or auth frame."""
    if token is not None:
        # Reject long-lived access JWTs passed directly in query parameters.
        await websocket.close(code=1008)
        return

    accepted = False
    chosen_subprotocol: str | None = None
    raw_ticket = ticket
    if not raw_ticket:
        raw_ticket, chosen_subprotocol = _extract_subprotocol_ticket(websocket)

    if not raw_ticket:
        await websocket.accept()
        accepted = True
        try:
            auth_frame = await asyncio.wait_for(websocket.receive_json(), timeout=5.0)
        except Exception:
            await websocket.close(code=1008)
            return
        if not isinstance(auth_frame, dict) or auth_frame.get("action") != "auth":
            await websocket.close(code=1008)
            return
        raw_ticket = str(auth_frame.get("ticket") or auth_frame.get("ws_ticket") or "")

    try:
        payload = decode_jwt_token(raw_ticket, expected_type="ws_ticket")
        user_id = uuid.UUID(str(payload["sub"]))
        jti = str(payload.get("jti", ""))
        exp = int(payload.get("exp", 0))
    except (UnauthorizedError, ValueError, KeyError, TypeError):
        await websocket.close(code=1008)
        return

    account = (
        await db.execute(select(UserAccount).where(UserAccount.id == user_id))
    ).scalar_one_or_none()
    if (
        account is None
        or not account.is_active
        or payload.get("tv") != account.token_version
        or not ws_manager.consume_ticket(jti, exp)
    ):
        await websocket.close(code=1008)
        return

    await ws_manager.connect(
        user_id,
        websocket,
        already_accepted=accepted,
        subprotocol=chosen_subprotocol,
    )
    if accepted:
        await websocket.send_json({"event": "authenticated"})
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("action") == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
