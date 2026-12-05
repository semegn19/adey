"""Private messaging service with FR-062 anti-solicitation guard and E2E field encryption."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.dependencies import ActorContext
from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.core.security import FieldEncryptor
from app.modules.auth.models import PublicProfile, UserAccount
from app.modules.community.schemas import AuthorPublicBadge
from app.modules.directory.models import AssistanceRequest
from app.modules.messaging.models import Conversation, Message, UserBlock
from app.modules.messaging.schemas import ConversationResponse, MessageResponse
from app.modules.messaging.ws_manager import ws_manager
from app.modules.verification.models import (
    Organization,
    OrganizationMember,
    ProfessionalProfile,
    VerificationApplication,
)
from app.modules.walking_buddy.models import WalkingBuddyMatch


async def _is_verified_professional(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> ProfessionalProfile | None:
    return (
        await db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == user_id,
                ProfessionalProfile.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()


async def _is_blocked(db: AsyncSession, user_a: uuid.UUID, user_b: uuid.UUID) -> bool:
    row = (
        await db.execute(
            select(UserBlock.id).where(
                or_(
                    and_(UserBlock.blocker_user_id == user_a, UserBlock.blocked_user_id == user_b),
                    and_(UserBlock.blocker_user_id == user_b, UserBlock.blocked_user_id == user_a),
                )
            )
        )
    ).scalar_one_or_none()
    return row is not None


async def _build_peer_badge(
    db: AsyncSession,
    peer_user_id: uuid.UUID,
    org: Organization | None = None,
) -> AuthorPublicBadge:
    pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == peer_user_id))
    ).scalar_one()
    prof = await _is_verified_professional(db, peer_user_id)
    if org is not None:
        return AuthorPublicBadge(
            profile_id=pub.id,
            pseudonym_handle=pub.pseudonym_handle,
            avatar_seed=pub.avatar_seed,
            verified_professional_specialty=None,
            display_name=org.name,
            photo_url=None,
            public_contact=None,
            location_text=None,
        )
    return AuthorPublicBadge(
        profile_id=pub.id,
        pseudonym_handle=pub.pseudonym_handle,
        avatar_seed=pub.avatar_seed,
        verified_professional_specialty=prof.specialty if prof else None,
        display_name=prof.display_name if prof else None,
        photo_url=prof.photo_url if prof else None,
        public_contact=prof.public_contact if prof else None,
        location_text=prof.location_text if prof else None,
    )


async def _resolve_org_intake_user(db: AsyncSession, org_id: uuid.UUID) -> uuid.UUID:
    member_uid = (
        await db.execute(
            select(OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org_id)
            .order_by(OrganizationMember.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if member_uid is not None:
        return member_uid

    prof_uid = (
        await db.execute(
            select(ProfessionalProfile.user_id)
            .where(
                ProfessionalProfile.organization_id == org_id,
                ProfessionalProfile.verification_status == "approved",
            )
            .order_by(ProfessionalProfile.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if prof_uid is not None:
        return prof_uid

    app_uid = (
        await db.execute(
            select(VerificationApplication.applicant_user_id)
            .where(
                VerificationApplication.target_type == "organization",
                VerificationApplication.target_id == org_id,
            )
            .order_by(VerificationApplication.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if app_uid is not None:
        return app_uid

    raise AppError(
        "No verified intake coordinator is assigned to this organization yet.",
        code="organization_chat_unavailable",
        status_code=400,
    )


async def _ensure_support_request_for_message(
    db: AsyncSession,
    *,
    conv: Conversation,
    sender_user_id: uuid.UUID,
    encrypted_note: str,
) -> None:
    if conv.organization_id is None or sender_user_id != conv.initiator_user_id:
        return
    existing_open = (
        await db.execute(
            select(AssistanceRequest.id)
            .where(
                AssistanceRequest.organization_id == conv.organization_id,
                AssistanceRequest.requester_type == "user",
                AssistanceRequest.requester_id == sender_user_id,
                AssistanceRequest.status != "closed",
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing_open is None:
        db.add(
            AssistanceRequest(
                organization_id=conv.organization_id,
                requester_type="user",
                requester_id=sender_user_id,
                note_encrypted=encrypted_note,
                status="submitted",
            )
        )


async def start_conversation(
    db: AsyncSession,
    *,
    initiator: ActorContext,
    target_profile_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    initial_message: str | None = None,
) -> ConversationResponse:
    """Create or reuse a conversation while enforcing FR-062 and block checks."""
    org: Organization | None = None
    if organization_id is not None:
        org = (
            await db.execute(
                select(Organization).where(
                    Organization.id == organization_id,
                    Organization.verification_status == "approved",
                )
            )
        ).scalar_one_or_none()
        if org is None:
            raise NotFoundError("Verified organization profile not found.")
        if not org.allows_assistance_requests:
            raise ForbiddenError("This organization does not accept online support requests.")
        intake_uid = await _resolve_org_intake_user(db, org.id)
        target_pub = (
            await db.execute(select(PublicProfile).where(PublicProfile.user_id == intake_uid))
        ).scalar_one_or_none()
        if target_pub is None:
            raise NotFoundError("Organization intake profile not found.")
    else:
        if target_profile_id is None:
            raise AppError("Target profile or organization is required.", code="invalid_request")
        target_pub = (
            await db.execute(select(PublicProfile).where(PublicProfile.id == target_profile_id))
        ).scalar_one_or_none()
        if target_pub is None:
            raise NotFoundError("Target user profile not found.")

    if target_pub.user_id == initiator.subject_id:
        raise AppError("Cannot start a conversation with yourself.", code="self_conversation")

    target_acc = (
        await db.execute(select(UserAccount).where(UserAccount.id == target_pub.user_id))
    ).scalar_one()
    if not target_acc.is_active:
        raise NotFoundError("Target user is unavailable.")

    if await _is_blocked(db, initiator.subject_id, target_pub.user_id):
        raise ForbiddenError("Messaging is blocked between these accounts.")

    if org is not None:
        conv_type = "user_to_organization"
        buddy_confirmed = False
    else:
        initiator_prof = await _is_verified_professional(db, initiator.subject_id)
        target_prof = await _is_verified_professional(db, target_pub.user_id)

        # Hard FR-062 rule: professionals cannot initiate unsolicited DMs with non-professionals
        if (
            initiator_prof is not None or "verified_professional" in initiator.roles
        ) and target_prof is None:
            raise ForbiddenError(
                (
                    "Verified professionals cannot initiate unsolicited private "
                    "conversations with users."
                ),
                code="professional_unsolicited_dm_forbidden",
            )

        conv_type = "user_to_professional" if target_prof is not None else "peer"
        buddy_confirmed = False
        if conv_type == "peer":
            active_buddy = (
                await db.execute(
                    select(WalkingBuddyMatch.id).where(
                        or_(
                            and_(
                                WalkingBuddyMatch.user_a_id == initiator.subject_id,
                                WalkingBuddyMatch.user_b_id == target_pub.user_id,
                            ),
                            and_(
                                WalkingBuddyMatch.user_a_id == target_pub.user_id,
                                WalkingBuddyMatch.user_b_id == initiator.subject_id,
                            ),
                        ),
                        WalkingBuddyMatch.status == "active",
                    )
                )
            ).scalar_one_or_none()
            buddy_confirmed = active_buddy is not None

    if org is not None:
        existing = (
            await db.execute(
                select(Conversation).where(
                    Conversation.initiator_user_id == initiator.subject_id,
                    Conversation.organization_id == org.id,
                    Conversation.conversation_type == "user_to_organization",
                    Conversation.status.in_(["pending_request", "active"]),
                )
            )
        ).scalar_one_or_none()
    else:
        existing = (
            await db.execute(
                select(Conversation).where(
                    or_(
                        and_(
                            Conversation.initiator_user_id == initiator.subject_id,
                            Conversation.recipient_user_id == target_pub.user_id,
                        ),
                        and_(
                            Conversation.initiator_user_id == target_pub.user_id,
                            Conversation.recipient_user_id == initiator.subject_id,
                        ),
                    ),
                    Conversation.organization_id.is_(None),
                    Conversation.status.in_(["pending_request", "active"]),
                )
            )
        ).scalar_one_or_none()

    if existing is None:
        initial_status = (
            "active"
            if (
                conv_type in ("user_to_professional", "user_to_organization")
                or buddy_confirmed
            )
            else "pending_request"
        )
        existing = Conversation(
            initiator_user_id=initiator.subject_id,
            recipient_user_id=target_pub.user_id,
            organization_id=org.id if org is not None else None,
            conversation_type=conv_type,
            status=initial_status,
        )
        db.add(existing)
        await db.flush()
    elif buddy_confirmed and existing.status == "pending_request":
        existing.status = "active"
        await db.flush()
    if existing.initiator_user_id == initiator.subject_id:
        existing.hidden_for_initiator_at = None
    elif existing.recipient_user_id == initiator.subject_id:
        existing.hidden_for_recipient_at = None

    delivered_msg: MessageResponse | None = None
    if initial_message:
        encryptor = FieldEncryptor()
        encrypted_text = encryptor.encrypt_text(initial_message.strip())
        msg = Message(
            conversation_id=existing.id,
            sender_user_id=initiator.subject_id,
            body_encrypted=encrypted_text,
        )
        db.add(msg)
        await _ensure_support_request_for_message(
            db,
            conv=existing,
            sender_user_id=initiator.subject_id,
            encrypted_note=encrypted_text,
        )
        await db.flush()

        init_pub = (
            await db.execute(
                select(PublicProfile).where(PublicProfile.user_id == initiator.subject_id)
            )
        ).scalar_one()
        delivered_msg = MessageResponse(
            id=msg.id,
            conversation_id=existing.id,
            sender_profile_id=init_pub.id,
            body=initial_message.strip(),
            created_at=msg.created_at,
        )

    await db.commit()
    await db.refresh(existing)

    if delivered_msg and existing.status == "active":
        await ws_manager.send_to_user(
            target_pub.user_id,
            {
                "event": "message.created",
                "conversation_id": str(existing.id),
                "message": delivered_msg.model_dump(mode="json"),
            },
        )

    peer_badge = await _build_peer_badge(db, target_pub.user_id, org=org)
    return ConversationResponse(
        id=existing.id,
        conversation_type=existing.conversation_type,
        status=existing.status,
        is_initiator=existing.initiator_user_id == initiator.subject_id,
        peer=peer_badge,
        organization_id=org.id if org else None,
        organization_name=org.name if org else None,
        organization_type=org.org_type if org else None,
        created_at=existing.created_at,
        updated_at=existing.updated_at,
        initial_delivered_message=delivered_msg,
    )


async def list_conversations(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[ConversationResponse]:
    rows = (
        await db.execute(
            select(Conversation)
            .where(
                or_(
                    and_(
                        Conversation.initiator_user_id == user_id,
                        Conversation.hidden_for_initiator_at.is_(None),
                    ),
                    and_(
                        Conversation.recipient_user_id == user_id,
                        Conversation.hidden_for_recipient_at.is_(None),
                    ),
                )
            )
            .order_by(desc(Conversation.updated_at))
        )
    ).scalars().all()
    org_ids = [c.organization_id for c in rows if c.organization_id is not None]
    org_map: dict[uuid.UUID, Organization] = {}
    if org_ids:
        orgs = (
            await db.execute(select(Organization).where(Organization.id.in_(org_ids)))
        ).scalars().all()
        org_map = {o.id: o for o in orgs}

    results: list[ConversationResponse] = []
    for c in rows:
        is_init = c.initiator_user_id == user_id
        peer_uid = c.recipient_user_id if is_init else c.initiator_user_id
        org = org_map.get(c.organization_id) if c.organization_id else None
        # For the org's own intake staff, show the user's pseudonym; for initiator, show org name
        badge = await _build_peer_badge(db, peer_uid, org=org if is_init else None)
        results.append(
            ConversationResponse(
                id=c.id,
                conversation_type=c.conversation_type,
                status=c.status,
                is_initiator=is_init,
                peer=badge,
                organization_id=org.id if org else None,
                organization_name=org.name if org else None,
                organization_type=org.org_type if org else None,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
        )
    return results


async def _get_participant_conversation(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Conversation:
    conv = (
        await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    ).scalar_one_or_none()
    if conv is None:
        raise NotFoundError("Conversation not found.")
    if user_id not in (conv.initiator_user_id, conv.recipient_user_id):
        raise ForbiddenError("You are not a participant in this conversation.")
    return conv


async def respond_to_request(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    recipient_user_id: uuid.UUID,
    accept: bool,
) -> ConversationResponse:
    conv = await _get_participant_conversation(
        db,
        conversation_id=conversation_id,
        user_id=recipient_user_id,
    )
    if conv.recipient_user_id != recipient_user_id:
        raise ForbiddenError("Only the conversation recipient may accept or decline a request.")
    if conv.status != "pending_request":
        raise AppError("Conversation is not awaiting request acceptance.", code="invalid_state")

    conv.status = "active" if accept else "declined"
    await db.commit()
    await db.refresh(conv)
    badge = await _build_peer_badge(db, conv.initiator_user_id)
    return ConversationResponse(
        id=conv.id,
        conversation_type=conv.conversation_type,
        status=conv.status,
        is_initiator=False,
        peer=badge,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


async def list_messages(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[MessageResponse]:
    conv = await _get_participant_conversation(
        db,
        conversation_id=conversation_id,
        user_id=user_id,
    )
    rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at)
        )
    ).scalars().all()

    profile_map = {
        p.user_id: p.id
        for p in (
            await db.execute(
                select(PublicProfile).where(
                    PublicProfile.user_id.in_([conv.initiator_user_id, conv.recipient_user_id])
                )
            )
        )
        .scalars()
        .all()
    }
    encryptor = FieldEncryptor()
    results: list[MessageResponse] = []
    for m in rows:
        deleted = m.deleted_by_sender_at is not None
        body = "[deleted]" if deleted else encryptor.decrypt_text(m.body_encrypted)
        results.append(
            MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                sender_profile_id=profile_map[m.sender_user_id],
                body=body,
                created_at=m.created_at,
                is_deleted=deleted,
            )
        )
    return results


async def leave_conversation(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Soft-hide/archive a conversation for one participant without forcing a block (E2)."""
    conv = await _get_participant_conversation(
        db,
        conversation_id=conversation_id,
        user_id=user_id,
    )
    now = datetime.now(UTC)
    if conv.initiator_user_id == user_id:
        conv.hidden_for_initiator_at = now
    else:
        conv.hidden_for_recipient_at = now
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="user",
        action="messaging.conversation_left",
        resource_type="conversation",
        resource_id=conv.id,
        metadata_safe={},
    )
    await db.commit()


async def send_message(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    sender_user_id: uuid.UUID,
    body: str,
) -> MessageResponse:
    conv = await _get_participant_conversation(
        db,
        conversation_id=conversation_id,
        user_id=sender_user_id,
    )
    if conv.status != "active":
        raise ForbiddenError("Messages can only be sent in active conversations.")

    peer_id = (
        conv.recipient_user_id
        if conv.initiator_user_id == sender_user_id
        else conv.initiator_user_id
    )
    if await _is_blocked(db, sender_user_id, peer_id):
        raise ForbiddenError("Messaging is blocked between these accounts.")

    encryptor = FieldEncryptor()
    clean_body = body.strip()
    encrypted_body = encryptor.encrypt_text(clean_body)
    msg = Message(
        conversation_id=conv.id,
        sender_user_id=sender_user_id,
        body_encrypted=encrypted_body,
    )
    conv.updated_at = datetime.now(UTC)
    db.add(msg)
    await _ensure_support_request_for_message(
        db,
        conv=conv,
        sender_user_id=sender_user_id,
        encrypted_note=encrypted_body,
    )
    await db.commit()
    await db.refresh(msg)

    sender_pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == sender_user_id))
    ).scalar_one()
    res = MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        sender_profile_id=sender_pub.id,
        body=clean_body,
        created_at=msg.created_at,
    )
    await ws_manager.send_to_user(
        peer_id,
        {
            "event": "message.created",
            "conversation_id": str(conv.id),
            "message": res.model_dump(mode="json"),
        },
    )
    return res


async def delete_own_message(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    await _get_participant_conversation(db, conversation_id=conversation_id, user_id=user_id)
    msg = (
        await db.execute(
            select(Message).where(
                Message.id == message_id,
                Message.conversation_id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if msg is None:
        raise NotFoundError("Message not found.")
    if msg.sender_user_id != user_id:
        raise ForbiddenError("You can only delete your own messages.")
    msg.deleted_by_sender_at = datetime.now(UTC)
    await db.commit()


async def block_profile(
    db: AsyncSession,
    *,
    blocker_user_id: uuid.UUID,
    target_profile_id: uuid.UUID,
) -> None:
    target_pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.id == target_profile_id))
    ).scalar_one_or_none()
    if target_pub is None:
        raise NotFoundError("Target profile not found.")
    if target_pub.user_id == blocker_user_id:
        raise AppError("You cannot block yourself.", code="invalid_block")

    existing = (
        await db.execute(
            select(UserBlock).where(
                UserBlock.blocker_user_id == blocker_user_id,
                UserBlock.blocked_user_id == target_pub.user_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(UserBlock(blocker_user_id=blocker_user_id, blocked_user_id=target_pub.user_id))

    convs = (
        await db.execute(
            select(Conversation).where(
                or_(
                    and_(
                        Conversation.initiator_user_id == blocker_user_id,
                        Conversation.recipient_user_id == target_pub.user_id,
                    ),
                    and_(
                        Conversation.initiator_user_id == target_pub.user_id,
                        Conversation.recipient_user_id == blocker_user_id,
                    ),
                )
            )
        )
    ).scalars().all()
    for conv in convs:
        conv.status = "blocked"

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=blocker_user_id,
        actor_role="user",
        action="messaging.user_blocked",
        resource_type="public_profile",
        resource_id=target_profile_id,
    )
    await db.commit()


async def unblock_profile(
    db: AsyncSession,
    *,
    blocker_user_id: uuid.UUID,
    target_profile_id: uuid.UUID,
) -> None:
    target_pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.id == target_profile_id))
    ).scalar_one_or_none()
    if target_pub is None:
        raise NotFoundError("Target profile not found.")
    block = (
        await db.execute(
            select(UserBlock).where(
                UserBlock.blocker_user_id == blocker_user_id,
                UserBlock.blocked_user_id == target_pub.user_id,
            )
        )
    ).scalar_one_or_none()
    if block is not None:
        await db.delete(block)
        await db.commit()
