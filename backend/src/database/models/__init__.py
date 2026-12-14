"""All models are imported here so Alembic autogenerate sees the full metadata."""

from src.database.models.account import AuthCode, UserProfile
from src.database.models.admin import AdminAudit, AdminRolePerm, FeatureOverride, PlanFeature
from src.database.models.asset import Asset, ChunkAsset
from src.database.models.billing import Subscription
from src.database.models.booking import Availability, Booking, Gym, Review, TrainerGym
from src.database.models.chunk import Chunk
from src.database.models.document import Document
from src.database.models.earning import Earning, PayoutAccount
from src.database.models.embedding import ChunkEmbedding
from src.database.models.enums import (
    AssetKind,
    ChunkAssetRole,
    Collection,
    DocStatus,
    Expertise,
    PostureGroup,
    ReviewDecisionKind,
    ReviewStatus,
    UserRole,
)
from src.database.models.glossary import GlossaryAlias, GlossaryTerm
from src.database.models.group_class import Enrollment, GroupClass
from src.database.models.lesson_plan import LessonPlan, SavedAnimation
from src.database.models.messaging import Conversation, Message
from src.database.models.monitoring import Feedback, TurnEvent
from src.database.models.notification import DeviceToken, Notification
from src.database.models.payment import PaymentOrder, PaymentRefund
from src.database.models.privacy import ChatThread, Condition, Consent
from src.database.models.progress import BodyMetric, ProgressPhoto
from src.database.models.rate_limit import RateLimitHit
from src.database.models.review import ReviewDecision
from src.database.models.safety import ApprovedWarning, ContraindicationRule, RuleAction
from src.database.models.shorts import ShortsClip, ShortsConsent, ShortsSource
from src.database.models.source import Source
from src.database.models.trainer import TrainerApplication, TrainerDocument, TrainerProfile
from src.database.models.training import Program, ProgramSession, WorkoutLog
from src.database.models.user import LLMRequestLog, RefreshToken, User

__all__ = [
    "AdminAudit",
    "AdminRolePerm",
    "ApprovedWarning",
    "Asset",
    "AssetKind",
    "AuthCode",
    "Availability",
    "BodyMetric",
    "Booking",
    "ChatThread",
    "Chunk",
    "ChunkAsset",
    "ChunkAssetRole",
    "ChunkEmbedding",
    "Collection",
    "Condition",
    "Consent",
    "ContraindicationRule",
    "Conversation",
    "DeviceToken",
    "DocStatus",
    "Document",
    "Earning",
    "Enrollment",
    "Expertise",
    "FeatureOverride",
    "Feedback",
    "GlossaryAlias",
    "GlossaryTerm",
    "GroupClass",
    "Gym",
    "LLMRequestLog",
    "LessonPlan",
    "Message",
    "Notification",
    "PaymentOrder",
    "PaymentRefund",
    "PayoutAccount",
    "PlanFeature",
    "PostureGroup",
    "Program",
    "ProgramSession",
    "ProgressPhoto",
    "RateLimitHit",
    "RefreshToken",
    "Review",
    "ReviewDecision",
    "ReviewDecisionKind",
    "ReviewStatus",
    "RuleAction",
    "SavedAnimation",
    "ShortsClip",
    "ShortsConsent",
    "ShortsSource",
    "Source",
    "Subscription",
    "TrainerApplication",
    "TrainerDocument",
    "TrainerGym",
    "TrainerProfile",
    "TurnEvent",
    "User",
    "UserProfile",
    "UserRole",
    "WorkoutLog",
]
