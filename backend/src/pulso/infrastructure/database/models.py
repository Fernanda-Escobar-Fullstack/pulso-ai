"""Import all mapped tables so migrations can inspect the full schema."""

from pulso.infrastructure.database.models_accounts import Business, Membership, User
from pulso.infrastructure.database.models_auth import AuthSession
from pulso.infrastructure.database.models_catalog import (
    Ingredient,
    Product,
    RecipeItem,
    RecipeVersion,
)
from pulso.infrastructure.database.models_commerce import (
    Expense,
    Purchase,
    PurchaseLine,
    Sale,
    SaleLine,
)
from pulso.infrastructure.database.models_conversation import (
    AiUsage,
    ChatMessage,
    ChatThread,
    MediaAsset,
)
from pulso.infrastructure.database.models_governance import (
    AssistantSetting,
    AuditEvent,
    PendingAction,
)

__all__ = [
    "AiUsage",
    "AssistantSetting",
    "AuditEvent",
    "AuthSession",
    "Business",
    "ChatMessage",
    "ChatThread",
    "Expense",
    "Ingredient",
    "MediaAsset",
    "Membership",
    "PendingAction",
    "Product",
    "Purchase",
    "PurchaseLine",
    "RecipeItem",
    "RecipeVersion",
    "Sale",
    "SaleLine",
    "User",
]
