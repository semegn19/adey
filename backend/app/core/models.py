"""Central SQLAlchemy model registry so Alembic discovers all tables."""

from app.core.audit import AuditEvent
from app.modules.auth.models import (
    PasswordResetToken,
    PublicProfile,
    RefreshToken,
    UserAccount,
)
from app.modules.community.models import (
    Circle,
    CircleMembership,
    ContentReport,
    ForumComment,
    ForumPost,
    ForumPostLike,
    ForumPostSave,
    ModerationCase,
    ModerationFlag,
)
from app.modules.consent.models import ConsentRecord
from app.modules.diary.models import IncidentDiaryEntry
from app.modules.directory.models import AssistanceRequest, ServiceListing
from app.modules.educational.models import EducationalContent
from app.modules.institutions.models import InstitutionalReview
from app.modules.location.models import LocationShareSession
from app.modules.messaging.models import Conversation, Message, UserBlock
from app.modules.rag.models import RagChunk, RagConversation, RagMessage
from app.modules.resources.models import Resource, ResourceBookmark, ResourceReview
from app.modules.safety.models import AlertDelivery, SafetyEvent
from app.modules.self_care.models import (
    MoodCheckIn,
    SelfAssessmentRecord,
    SelfAssessmentTemplate,
    SelfCareItem,
)
from app.modules.sessions.models import GroupSession, GroupSessionParticipant
from app.modules.trusted_contacts.models import TrustedContact
from app.modules.verification.models import (
    Organization,
    OrganizationMember,
    ProfessionalProfile,
    VerificationApplication,
    VerificationEvidenceRef,
)
from app.modules.walking_buddy.models import WalkingBuddyMatch, WalkingBuddyRequest

__all__ = [
    "AlertDelivery",
    "AssistanceRequest",
    "AuditEvent",
    "Circle",
    "CircleMembership",
    "ConsentRecord",
    "ContentReport",
    "Conversation",
    "EducationalContent",
    "ForumComment",
    "ForumPost",
    "ForumPostLike",
    "ForumPostSave",
    "GroupSession",
    "GroupSessionParticipant",
    "IncidentDiaryEntry",
    "InstitutionalReview",
    "LocationShareSession",
    "Message",
    "ModerationCase",
    "ModerationFlag",
    "MoodCheckIn",
    "Organization",
    "OrganizationMember",
    "PasswordResetToken",
    "ProfessionalProfile",
    "PublicProfile",
    "RagChunk",
    "RagConversation",
    "RagMessage",
    "RefreshToken",
    "Resource",
    "ResourceBookmark",
    "ResourceReview",
    "SafetyEvent",
    "SelfAssessmentRecord",
    "SelfAssessmentTemplate",
    "SelfCareItem",
    "ServiceListing",
    "TrustedContact",
    "UserAccount",
    "UserBlock",
    "VerificationApplication",
    "VerificationEvidenceRef",
    "WalkingBuddyMatch",
    "WalkingBuddyRequest",
]
