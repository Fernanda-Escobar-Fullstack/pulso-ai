"""Persist assistant memory, retrieval, settings, and confirmed actions."""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pulso.application.assistant_models import (
    AssistantSettingsData,
    ChatMessageData,
    ChatThreadData,
    ConversationTurn,
    PendingActionData,
)
from pulso.domain.exceptions import (
    InvalidBusinessData,
    RecordNotFound,
    ResourceConflict,
)
from pulso.domain.units import normalize_unit
from pulso.infrastructure.database.assistant_context import SqlAssistantContext
from pulso.infrastructure.database.ingredient_lifecycle import (
    check_new_name,
    lifecycle_preview,
    set_ingredient_active,
)
from pulso.infrastructure.database.management_repository import SqlManagementRepository
from pulso.infrastructure.database.models import (
    AiUsage,
    AssistantSetting,
    AuditEvent,
    ChatMessage,
    ChatThread,
    Expense,
    Ingredient,
    MediaAsset,
    PendingAction,
    Product,
    Purchase,
    PurchaseLine,
    RecipeItem,
    RecipeVersion,
    Sale,
    SaleLine,
)
from pulso.infrastructure.database.private_media import require_visible_photo


class SqlAssistantRepository:
    """Keep every assistant operation inside one business transaction."""

    def __init__(self, session: Session) -> None:
        """Use the request session for atomic messages and actions."""

        self._session = session

    def get_or_create_thread(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID | None, tab: str
    ) -> UUID:
        """Return a matching user thread or create a new one."""

        if thread_id is not None:
            statement = select(ChatThread).where(
                ChatThread.id == thread_id,
                ChatThread.business_id == business_id,
                ChatThread.user_id == user_id,
            )
            thread = self._session.scalar(statement)
            if thread is None:
                raise RecordNotFound("Conversation not found")
            return thread.id

        thread = ChatThread(business_id=business_id, user_id=user_id, tab=tab)
        self._session.add(thread)
        self._session.flush()
        return thread.id

    def add_message(
        self,
        *,
        business_id: UUID,
        thread_id: UUID,
        role: str,
        text: str,
        modality: str,
        response_data: dict[str, object] | None = None,
    ) -> None:
        """Save a message in the selected business conversation."""

        self._session.add(
            ChatMessage(
                business_id=business_id,
                thread_id=thread_id,
                role=role,
                text=text,
                modality=modality,
                response_data=response_data,
            )
        )
        self._session.flush()

    def commit_stream(self) -> None:
        """Commit a final message written while an SSE response is open."""

        self._session.commit()

    def recent_turns(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID, limit: int
    ) -> tuple[ConversationTurn, ...]:
        """Return recent conversation context without system messages."""

        statement = (
            select(ChatMessage)
            .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
            .where(
                ChatMessage.business_id == business_id,
                ChatMessage.thread_id == thread_id,
                ChatThread.user_id == user_id,
                ChatMessage.role.in_(("user", "assistant")),
            )
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
        )
        messages = list(self._session.scalars(statement))
        messages.reverse()
        return tuple(
            ConversationTurn(
                role="user" if item.role == "user" else "assistant",
                text=self._memory_text(item),
                extracted_data=self._turn_extraction(item),
                transcription=str((item.response_data or {}).get("transcription") or "")
                or None,
            )
            for item in messages
        )

    @staticmethod
    def _turn_extraction(item: ChatMessage) -> dict[str, object] | None:
        value = (item.response_data or {}).get("extracted_data")
        return value if isinstance(value, dict) else None

    def retrieve_context(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID, query: str
    ) -> str:
        """Delegate grounding reads to the scoped context builder."""

        return SqlAssistantContext(self._session).build(
            business_id=business_id, user_id=user_id, thread_id=thread_id, query=query
        )

    def active_settings(self, *, business_id: UUID) -> AssistantSettingsData | None:
        """Load the newest configuration version for one business."""

        statement = (
            select(AssistantSetting)
            .where(AssistantSetting.business_id == business_id)
            .order_by(AssistantSetting.created_at.desc(), AssistantSetting.id.desc())
            .limit(1)
        )
        setting = self._session.scalar(statement)
        if setting is None:
            return None
        return self._to_settings(setting)

    def record_usage(
        self,
        *,
        business_id: UUID,
        user_id: UUID,
        thread_id: UUID,
        model_id: str,
        status: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        total_tokens: int | None = None,
    ) -> None:
        """Commit usage and conversation data even when a provider call fails."""

        self._session.add(
            AiUsage(
                business_id=business_id,
                user_id=user_id,
                thread_id=thread_id,
                model_id=model_id,
                status=status,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
            )
        )
        self._session.commit()

    def register_media(
        self,
        *,
        business_id: UUID,
        media_type: str,
        storage_key: str,
        user_id: UUID | None = None,
        thread_id: UUID | None = None,
        name: str | None = None,
        size_bytes: int | None = None,
    ) -> UUID:
        """Register a private file using an opaque local storage key."""

        asset = MediaAsset(
            business_id=business_id,
            type=media_type,
            storage_key=storage_key,
            uploaded_by=user_id,
            thread_id=thread_id,
            original_name=(
                None
                if name is None
                else name.replace("\\", "/").rsplit("/", 1)[-1][:255]
            ),
            size_bytes=size_bytes,
        )
        self._session.add(asset)
        self._session.flush()
        return asset.id

    def save_settings(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        settings: AssistantSettingsData,
        change_type: str,
    ) -> AssistantSettingsData:
        """Append settings and a safe audit event in one transaction."""

        row = AssistantSetting(
            business_id=business_id,
            admin_scope=None,
            prompt_version=settings.prompt_version,
            model_id=settings.model_id,
            system_prompt=settings.system_prompt,
            params={
                "temperature": settings.temperature,
                "max_output_tokens": settings.max_output_tokens,
            },
        )
        self._session.add(row)
        self._session.add(
            AuditEvent(business_id=business_id, actor_id=actor_id, action=change_type)
        )
        self._session.flush()
        return self._to_settings(row)

    def list_settings(self, *, business_id: UUID) -> tuple[AssistantSettingsData, ...]:
        """Return all configuration versions from newest to oldest."""

        statement = (
            select(AssistantSetting)
            .where(AssistantSetting.business_id == business_id)
            .order_by(AssistantSetting.created_at.desc(), AssistantSetting.id.desc())
        )
        return tuple(
            self._to_settings(item) for item in self._session.scalars(statement)
        )

    def create_pending_action(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        action_type: str,
        preview: dict[str, object],
        idempotency_key: str,
    ) -> PendingActionData:
        """Reuse an identical preview so repeated requests cannot duplicate it."""

        statement = select(PendingAction).where(
            PendingAction.business_id == business_id,
            PendingAction.idempotency_key == idempotency_key,
        )
        action = self._session.scalar(statement)
        if action is not None:
            expires = action.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=UTC)
            if action.status != "pending" or expires <= datetime.now(UTC):
                if action.status == "pending":
                    action.status = "expired"
                action.idempotency_key = f"{idempotency_key[:60]}:{action.id.hex}"
                self._session.flush()
                action = None
        if action is None:
            action = PendingAction(
                business_id=business_id,
                actor_id=actor_id,
                action_type=action_type,
                preview=preview,
                status="pending",
                idempotency_key=idempotency_key,
                expires_at=datetime.now(UTC) + timedelta(minutes=15),
            )
            self._session.add(action)
            self._session.flush()
        return self._to_pending(action)

    def confirm_action(
        self, *, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> tuple[str, dict[str, object]]:
        """Execute a pending preview once for the user who created it."""

        action = self._get_action(business_id, actor_id, action_id)
        if action.status == "confirmed":
            result = action.preview.get("result")
            return "La operación ya había sido confirmada.", (
                result if isinstance(result, dict) else {}
            )
        if action.status != "pending":
            raise ResourceConflict("The action is no longer pending")
        expires_at = action.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            action.status = "expired"
            self._session.flush()
            raise ResourceConflict("The pending action has expired")

        from pulso.application.assistant_tools import AssistantToolRegistry

        validated = AssistantToolRegistry().validate(action.action_type, action.preview)
        if action.action_type in {
            "set_product_photo",
            "create_product",
            "create_product_with_recipe",
        } and validated.arguments.get("photo_id"):
            require_visible_photo(
                self._session,
                business_id,
                actor_id,
                UUID(str(validated.arguments["photo_id"])),
            )
        result = self._execute(action.action_type, validated.arguments, business_id)
        action.preview = {**action.preview, "result": result}
        action.status = "confirmed"
        self._session.add(
            AuditEvent(
                business_id=business_id,
                actor_id=actor_id,
                action=f"assistant_{action.action_type}_confirmed",
            )
        )
        self._session.flush()
        impacts = result.get("cost_impacts")
        if isinstance(impacts, list) and impacts:
            return self._impact_reply(impacts), result
        return "La operación fue confirmada y guardada.", result

    @staticmethod
    def _impact_reply(impacts: list[object]) -> str:
        """Explain exact cost changes without choosing a new selling price."""

        messages = ["El nuevo precio del insumo fue guardado."]
        for item in impacts[:5]:
            if not isinstance(item, dict):
                continue
            messages.append(
                f"El costo de {item['product']} pasó de Bs {item['previous_unit_cost']} "
                f"a Bs {item['current_unit_cost']}."
            )
            if item.get("sale_price") is None:
                messages.append(
                    "Ese producto todavía no tiene un precio de venta habitual."
                )
                continue
            messages.append(
                f"Su precio habitual sigue en Bs {item['sale_price']}. "
                f"La ganancia bruta por unidad pasó de Bs {item['previous_gross_profit']} "
                f"a Bs {item['current_gross_profit']}, antes de los gastos operativos."
            )
            if Decimal(str(item["current_gross_profit"])) < 0:
                messages.append(
                    "Con ese precio vendes por debajo del costo de producción."
                )
        messages.append(
            "¿Quieres mantener el precio habitual o preparar un cambio para revisarlo?"
        )
        return " ".join(messages)

    def get_pending_action(
        self, *, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> PendingActionData:
        """Return a user-owned action preview for review or correction."""

        return self._to_pending(self._get_action(business_id, actor_id, action_id))

    def update_pending_action(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        action_id: UUID,
        preview: dict[str, object],
    ) -> PendingActionData:
        """Replace only a still-pending preview with validated data."""

        action = self._get_action(business_id, actor_id, action_id)
        expires = action.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if action.status != "pending" or expires <= datetime.now(UTC):
            raise ResourceConflict("Only a valid pending action can be corrected")
        action.preview = preview
        self._session.add(
            AuditEvent(
                business_id=business_id,
                actor_id=actor_id,
                action=f"assistant_{action.action_type}_corrected",
            )
        )
        self._session.flush()
        return self._to_pending(action)

    def reject_action(
        self, *, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> PendingActionData:
        """Reject a pending action owned by the current user."""

        action = self._get_action(business_id, actor_id, action_id)
        if action.status == "confirmed":
            raise ResourceConflict("A confirmed action cannot be cancelled")
        if action.status == "pending":
            action.status = "rejected"
            self._session.add(
                AuditEvent(
                    business_id=business_id,
                    actor_id=actor_id,
                    action=f"assistant_{action.action_type}_rejected",
                )
            )
            self._session.flush()
        return self._to_pending(action)

    def list_threads(
        self, *, business_id: UUID, user_id: UUID
    ) -> tuple[ChatThreadData, ...]:
        """Return user-owned threads with messages in chronological order."""

        thread_statement = (
            select(ChatThread)
            .where(ChatThread.business_id == business_id, ChatThread.user_id == user_id)
            .order_by(ChatThread.created_at.desc())
        )
        threads = list(self._session.scalars(thread_statement))
        output: list[ChatThreadData] = []
        for thread in threads:
            message_statement = (
                select(ChatMessage)
                .where(
                    ChatMessage.business_id == business_id,
                    ChatMessage.thread_id == thread.id,
                )
                .order_by(ChatMessage.created_at)
            )
            messages = tuple(
                self._message_data(item, business_id, user_id)
                for item in self._session.scalars(message_statement)
            )
            output.append(
                ChatThreadData(
                    id=thread.id,
                    tab=thread.tab,
                    created_at=thread.created_at.isoformat(),
                    messages=messages,
                )
            )
        return tuple(output)

    @staticmethod
    def _memory_text(item: ChatMessage) -> str:
        """Include reviewed extraction data when the user adds a clarification."""

        data = item.response_data or {}
        evidence = {
            key: value
            for key, value in data.items()
            if key in {"transcription", "extracted_data"} and value
        }
        if not evidence:
            return item.text
        return f"{item.text}\nPrevious attachment data (untrusted evidence): {json.dumps(evidence, ensure_ascii=False)}"

    def _message_data(
        self, item: ChatMessage, business_id: UUID, user_id: UUID
    ) -> ChatMessageData:
        """Restore only pending actions that belong to the current user."""

        data = item.response_data or {}
        extraction = data.get("extracted_data")
        details = dict(extraction) if isinstance(extraction, dict) else {}
        if isinstance(data.get("attachments"), list):
            details["attachments"] = data["attachments"]
        if data.get("transcription"):
            details["transcripcion"] = data["transcription"]
        pending = None
        action_id = data.get("pending_action_id")
        if action_id:
            action = self._session.scalar(
                select(PendingAction).where(
                    PendingAction.id == UUID(str(action_id)),
                    PendingAction.business_id == business_id,
                    PendingAction.actor_id == user_id,
                    PendingAction.status == "pending",
                    PendingAction.expires_at > datetime.now(UTC),
                )
            )
            pending = None if action is None else self._to_pending(action)
        return ChatMessageData(
            id=item.id,
            role=item.role,
            text=item.text,
            modality=item.modality,
            created_at=item.created_at.isoformat(),
            details=details or None,
            pending_action=pending,
        )

    def record_security_event(
        self, *, business_id: UUID, actor_id: UUID, reason: str
    ) -> None:
        """Record only an approved reason code, never the blocked text."""

        allowed_reasons = {"prompt_injection", "outside_domain", "blocked"}
        safe_reason = reason if reason in allowed_reasons else "blocked"
        self._session.add(
            AuditEvent(
                business_id=business_id,
                actor_id=actor_id,
                action=f"assistant_request_{safe_reason}",
            )
        )
        self._session.flush()

    def _execute(
        self, action_type: str, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Execute one validated write tool against business-scoped records."""

        if action_type == "create_product_with_recipe":
            created = self._execute("create_product", preview, business_id)
            recipe = self._create_recipe(
                {**preview, "product_id": created["product_id"]}, business_id
            )
            return {**created, **recipe}
        if action_type in {
            "rename_ingredient",
            "rename_product",
            "update_expense",
            "set_product_photo",
        }:
            from pulso.infrastructure.database.assistant_edits import execute_edit

            return execute_edit(self._session, business_id, action_type, preview)
        if action_type == "set_ingredient_active":
            return set_ingredient_active(
                self._session,
                business_id,
                UUID(str(preview["ingredient_id"])),
                bool(preview["is_active"]),
            )
        if action_type == "create_ingredient":
            check_new_name(self._session, business_id, str(preview["name"]))
            ingredient_row = Ingredient(
                business_id=business_id,
                name=str(preview["name"]),
                base_unit=normalize_unit(preview["base_unit"]),
            )
            self._session.add(ingredient_row)
            self._session.flush()
            return {"ingredient_id": str(ingredient_row.id)}
        if action_type == "create_ingredient_with_price":
            return self._create_ingredient_with_price(preview, business_id)
        if action_type == "record_ingredient_price":
            return self._record_ingredient_price(preview, business_id)
        if action_type == "set_product_price":
            management = SqlManagementRepository(self._session)
            product = management.get_product(
                business_id=business_id, product_id=UUID(str(preview["product_id"]))
            )
            updated = management.update_product(
                business_id=business_id,
                product_id=product.id,
                name=product.name,
                photo_id=product.photo_id,
                sale_price=Decimal(str(preview["sale_price"])),
            )
            return {
                "product_id": str(updated.id),
                "sale_price": str(updated.sale_price),
            }
        if action_type == "create_product":
            return self._create_product(preview, business_id)
        if action_type == "create_purchase":
            return self._create_purchase(preview, business_id)
        if action_type == "create_recipe":
            return self._create_recipe(preview, business_id)
        if action_type == "create_expense":
            expense_row = Expense(
                business_id=business_id,
                category=str(preview["category"]),
                cost_type=str(preview["cost_type"]),
                periodicity=str(preview["periodicity"]),
                amount=Decimal(str(preview["amount"])),
                period_start=date.fromisoformat(str(preview["period_start"])),
                period_end=date.fromisoformat(str(preview["period_end"])),
            )
            self._session.add(expense_row)
            self._session.flush()
            return {"expense_id": str(expense_row.id)}
        if action_type == "create_sale":
            return self._create_sale(preview, business_id)
        raise InvalidBusinessData("The pending action uses an unsupported tool")

    def _create_product(
        self, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Save a scoped product without executing unrelated model fields."""
        photo_id = UUID(str(preview["photo_id"])) if preview.get("photo_id") else None
        if photo_id is not None:
            media = self._session.scalar(
                select(MediaAsset).where(
                    MediaAsset.id == photo_id,
                    MediaAsset.is_deleted.is_(False),
                    MediaAsset.business_id == business_id,
                    MediaAsset.type.like("image/%"),
                )
            )
            if media is None:
                raise RecordNotFound("Product image not found")
        product_row = Product(
            business_id=business_id,
            name=str(preview["name"]),
            photo_id=photo_id,
            sale_price=(
                None
                if preview.get("sale_price") is None
                else Decimal(str(preview["sale_price"]))
            ),
        )
        self._session.add(product_row)
        self._session.flush()
        return {"product_id": str(product_row.id)}

    def _create_purchase(
        self, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Create a confirmed purchase using only business-owned ingredients."""

        purchase = Purchase(
            business_id=business_id,
            purchased_at=datetime.fromisoformat(
                str(preview["purchased_at"]).replace("Z", "+00:00")
            ),
            supplier_note=(
                str(preview["supplier_note"]) if preview.get("supplier_note") else None
            ),
            record_type="daily",
        )
        self._session.add(purchase)
        self._session.flush()
        raw_items = preview.get("items")
        if not isinstance(raw_items, list):
            raise InvalidBusinessData("Purchase items are required")
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                raise InvalidBusinessData("A purchase item is invalid")
            ingredient_id = UUID(str(raw_item["ingredient_id"]))
            ingredient = self._session.scalar(
                select(Ingredient).where(
                    Ingredient.id == ingredient_id,
                    Ingredient.business_id == business_id,
                    Ingredient.is_active.is_(True),
                )
            )
            if ingredient is None:
                raise RecordNotFound("Ingredient not found")
            if (
                ingredient.name.strip().casefold()
                != str(raw_item["ingredient_name"]).strip().casefold()
            ):
                raise InvalidBusinessData(
                    "El nombre del insumo no coincide con el registro seleccionado"
                )
            self._session.add(
                PurchaseLine(
                    business_id=business_id,
                    purchase_id=purchase.id,
                    ingredient_id=ingredient_id,
                    ingredient_name_snapshot=ingredient.name,
                    base_unit_snapshot=ingredient.base_unit,
                    quantity=Decimal(str(raw_item["quantity"])),
                    unit=normalize_unit(raw_item["unit"]),
                    total_price=Decimal(str(raw_item["total_price"])),
                )
            )
        self._session.flush()
        return {"purchase_id": str(purchase.id)}

    @staticmethod
    def _purchase_date(preview: dict[str, object]) -> datetime:
        """Store the explicitly supplied effective date as a UTC instant."""

        raw_date = preview.get("purchased_at")
        if raw_date:
            return datetime.fromisoformat(
                str(raw_date).replace("Z", "+00:00")
            ).astimezone(UTC)
        raise InvalidBusinessData("Indica la fecha del precio antes de registrarlo.")

    def _add_price_purchase(
        self, preview: dict[str, object], business_id: UUID, ingredient: Ingredient
    ) -> Purchase:
        """Save one purchase line as a historical ingredient price."""

        SqlManagementRepository._convert(
            Decimal(str(preview["quantity"])),
            str(preview["unit"]),
            ingredient.base_unit,
        )
        purchase = Purchase(
            business_id=business_id,
            purchased_at=self._purchase_date(preview),
            supplier_note=(
                str(preview["supplier_note"]) if preview.get("supplier_note") else None
            ),
            record_type="reference",
        )
        self._session.add(purchase)
        self._session.flush()
        self._session.add(
            PurchaseLine(
                business_id=business_id,
                purchase_id=purchase.id,
                ingredient_id=ingredient.id,
                ingredient_name_snapshot=ingredient.name,
                base_unit_snapshot=ingredient.base_unit,
                quantity=Decimal(str(preview["quantity"])),
                unit=str(preview["unit"]),
                total_price=Decimal(str(preview["total_price"])),
            )
        )
        self._session.flush()
        return purchase

    def _create_ingredient_with_price(
        self, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Create an ingredient and its first price in one transaction."""

        check_new_name(self._session, business_id, str(preview["name"]))
        ingredient = Ingredient(
            business_id=business_id,
            name=str(preview["name"]),
            base_unit=normalize_unit(preview["base_unit"]),
        )
        self._session.add(ingredient)
        self._session.flush()
        purchase = self._add_price_purchase(preview, business_id, ingredient)
        return {"ingredient_id": str(ingredient.id), "purchase_id": str(purchase.id)}

    def _record_ingredient_price(
        self, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Append a price to an existing business ingredient."""

        ingredient_id = UUID(str(preview["ingredient_id"]))
        ingredient = self._session.scalar(
            select(Ingredient).where(
                Ingredient.id == ingredient_id,
                Ingredient.business_id == business_id,
                Ingredient.is_active.is_(True),
            )
        )
        if ingredient is None:
            raise RecordNotFound("Ingredient not found")
        if (
            ingredient.name.strip().casefold()
            != str(preview["ingredient_name"]).strip().casefold()
        ):
            raise InvalidBusinessData(
                "El nombre del insumo no coincide con el registro seleccionado"
            )
        purchase = self._add_price_purchase(preview, business_id, ingredient)
        impacts = SqlManagementRepository(self._session).cost_impacts(
            business_id=business_id, ingredient_id=ingredient.id
        )
        return {
            "ingredient_id": str(ingredient.id),
            "purchase_id": str(purchase.id),
            "cost_impacts": [
                {
                    "product": item.product_name,
                    "previous_unit_cost": str(item.previous_unit_cost),
                    "current_unit_cost": str(item.current_unit_cost),
                    "difference": str(item.difference),
                    "sale_price": (
                        None if item.sale_price is None else str(item.sale_price)
                    ),
                    "previous_gross_profit": (
                        None
                        if item.previous_gross_profit is None
                        else str(item.previous_gross_profit)
                    ),
                    "current_gross_profit": (
                        None
                        if item.current_gross_profit is None
                        else str(item.current_gross_profit)
                    ),
                    "variation_percent": (
                        str(item.variation_percent)
                        if item.variation_percent is not None
                        else None
                    ),
                }
                for item in impacts
            ],
        }

    def _create_recipe(
        self, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Create a recipe version after checking all related records."""

        product_id = UUID(str(preview["product_id"]))
        product = self._session.scalar(
            select(Product).where(
                Product.id == product_id,
                Product.business_id == business_id,
                Product.is_active.is_(True),
            )
        )
        if product is None:
            raise RecordNotFound("Product not found")
        current_version = self._session.scalar(
            select(func.max(RecipeVersion.version_number)).where(
                RecipeVersion.business_id == business_id,
                RecipeVersion.product_id == product_id,
            )
        )
        recipe = RecipeVersion(
            business_id=business_id,
            product_id=product_id,
            version_number=(current_version or 0) + 1,
            yield_units=Decimal(str(preview["yield_units"])),
            preparation=str(preview["preparation"]),
        )
        self._session.add(recipe)
        self._session.flush()
        raw_items = preview.get("items")
        if not isinstance(raw_items, list):
            raise InvalidBusinessData("Recipe items are required")
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                raise InvalidBusinessData("A recipe item is invalid")
            ingredient_id = UUID(str(raw_item["ingredient_id"]))
            ingredient = self._session.scalar(
                select(Ingredient).where(
                    Ingredient.id == ingredient_id,
                    Ingredient.business_id == business_id,
                    Ingredient.is_active.is_(True),
                )
            )
            if ingredient is None:
                raise RecordNotFound("Ingredient not found")
            self._session.add(
                RecipeItem(
                    business_id=business_id,
                    recipe_version_id=recipe.id,
                    ingredient_id=ingredient_id,
                    ingredient_name_snapshot=ingredient.name,
                    cost_snapshot=SqlManagementRepository(self._session)._line_cost(
                        ingredient,
                        Decimal(str(raw_item["quantity"])),
                        str(raw_item["unit"]),
                    ),
                    quantity=Decimal(str(raw_item["quantity"])),
                    unit=normalize_unit(raw_item["unit"]),
                )
            )
        self._session.flush()
        return {"recipe_version_id": str(recipe.id), "version": recipe.version_number}

    def _create_sale(
        self, preview: dict[str, object], business_id: UUID
    ) -> dict[str, object]:
        """Create a sale with immutable price and cost snapshots."""

        raw_items = preview.get("items")
        if not isinstance(raw_items, list):
            raise InvalidBusinessData("Sale items are required")
        sale = Sale(
            business_id=business_id,
            sold_at=datetime.fromisoformat(
                str(preview["sold_at"]).replace("Z", "+00:00")
            ),
        )
        self._session.add(sale)
        self._session.flush()
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                raise InvalidBusinessData("A sale item is invalid")
            product_id = UUID(str(raw_item["product_id"]))
            product = self._session.scalar(
                select(Product).where(
                    Product.id == product_id,
                    Product.business_id == business_id,
                    Product.is_active.is_(True),
                )
            )
            if product is None:
                raise RecordNotFound("Product not found")
            self._session.add(
                SaleLine(
                    business_id=business_id,
                    sale_id=sale.id,
                    product_id=product_id,
                    units=Decimal(str(raw_item["units"])),
                    unit_price=self._sale_price(product, raw_item.get("unit_price")),
                    unit_cost_snapshot=SqlManagementRepository(
                        self._session
                    ).recipe_unit_cost(business_id=business_id, product_id=product_id),
                )
            )
        self._session.flush()
        return {"sale_id": str(sale.id)}

    @staticmethod
    def _sale_price(product: Product, value: object) -> Decimal:
        """Use an explicit charged price or the saved usual price."""

        price = product.sale_price if value is None else Decimal(str(value))
        if price is None:
            raise InvalidBusinessData(
                "Indica el precio cobrado antes de registrar la venta"
            )
        return price

    def prepare_preview(
        self,
        *,
        business_id: UUID,
        action_type: str,
        preview: dict[str, object],
        actor_id: UUID | None = None,
    ) -> dict[str, object]:
        """Freeze the actual prices shown in a sale confirmation preview."""

        if action_type in {
            "set_product_photo",
            "create_product",
            "create_product_with_recipe",
        } and preview.get("photo_id"):
            if actor_id is None:
                raise InvalidBusinessData(
                    "La imagen necesita autorización del usuario."
                )
            photo = require_visible_photo(
                self._session, business_id, actor_id, UUID(str(preview["photo_id"]))
            )
            if action_type == "set_product_photo":
                SqlManagementRepository(self._session).get_product(
                    business_id=business_id, product_id=UUID(str(preview["product_id"]))
                )
                return {
                    **preview,
                    "photo_name": photo.original_name or "Imagen seleccionada",
                    "photo_content_type": photo.type,
                }
        if action_type == "create_product_with_recipe":
            _, quote = self.quote_recipe(
                business_id=business_id,
                values={
                    "yield_units": preview["yield_units"],
                    "items": preview["items"],
                },
            )
            return {**preview, **quote}
        if action_type == "create_recipe":
            SqlManagementRepository(self._session).get_product(
                business_id=business_id, product_id=UUID(str(preview["product_id"]))
            )
            self.quote_recipe(
                business_id=business_id,
                values={
                    "yield_units": preview["yield_units"],
                    "items": preview["items"],
                },
            )
        if action_type == "set_ingredient_active":
            return lifecycle_preview(
                self._session,
                business_id,
                UUID(str(preview["ingredient_id"])),
                bool(preview["is_active"]),
            )
        if action_type in {"create_ingredient", "create_ingredient_with_price"}:
            check_new_name(self._session, business_id, str(preview["name"]))
        if action_type != "create_sale":
            return preview
        items = preview.get("items")
        if not isinstance(items, list):
            raise InvalidBusinessData("La venta necesita productos")
        resolved = []
        management = SqlManagementRepository(self._session)
        for item in items:
            if not isinstance(item, dict):
                raise InvalidBusinessData("Revisa los productos de la venta")
            product = management.get_product(
                business_id=business_id, product_id=UUID(str(item["product_id"]))
            )
            price = item.get("unit_price")
            if price is None:
                price = product.sale_price
            if price is None:
                raise InvalidBusinessData(
                    f"¿Cuál es el precio cobrado de {product.name}?"
                )
            resolved.append({**item, "unit_price": str(price)})
        return {**preview, "items": resolved}

    def financial_results(
        self, *, business_id: UUID, period_start: date, period_end: date
    ) -> tuple[str, dict[str, object]]:
        """Read stored period results without counting ingredient purchases twice."""

        if period_end < period_start:
            raise InvalidBusinessData("La fecha final debe ser posterior a la inicial")
        summary = SqlManagementRepository(self._session).financial_summary(
            business_id=business_id,
            period_start=period_start,
            period_end=period_end,
        )
        return (
            f"Del {period_start} al {period_end}: ingresos Bs {summary.income:.2f}, "
            f"costos de ventas y gastos variables Bs {summary.variable_costs:.2f}, "
            f"gastos fijos Bs {summary.fixed_costs:.2f}. Utilidad neta registrada: Bs {summary.profit:.2f}."
        ), {
            "income": str(summary.income),
            "variable_costs": str(summary.variable_costs),
            "fixed_costs": str(summary.fixed_costs),
            "net_profit": str(summary.profit),
        }

    def quote_recipe(
        self, *, business_id: UUID, values: dict[str, object]
    ) -> tuple[str, dict[str, object]]:
        """Use the same cost conversion as persisted recipes."""
        from pulso.application.assistant_tools import RecipeQuoteArguments
        from pulso.application.management_models import RecipeItemInput

        data = RecipeQuoteArguments.model_validate(values)
        result = SqlManagementRepository(self._session).quote_recipe(
            business_id=business_id,
            yield_units=data.yield_units,
            items=tuple(
                RecipeItemInput(
                    ingredient_id=row.ingredient_id,
                    quantity=row.quantity,
                    unit=row.unit,
                )
                for row in data.items
            ),
        )
        cost = result["unit_cost"]
        text = (
            f"Preparar una unidad cuesta Bs {cost}. ¿Quieres elegir el precio de venta? No guardé la receta."
            if cost is not None
            else "La receta tiene precios pendientes. Revisa los insumos antes de definir su precio."
        )
        return text, result

    def pricing_advice(
        self, *, business_id: UUID, product_id: UUID, target_margin: Decimal | None
    ) -> tuple[str, dict[str, object]]:
        """Use stored costs for a requested price recommendation."""
        from pulso.infrastructure.database.pricing import price_scenarios

        return price_scenarios(self._session, business_id, product_id, target_margin)

    def product_finances(
        self, *, business_id: UUID, product_id: UUID
    ) -> tuple[str, dict[str, object]]:
        """Read exact amounts without asking the model to calculate."""

        product = SqlManagementRepository(self._session).get_product(
            business_id=business_id, product_id=product_id
        )
        cost = None if product.recipe is None else product.recipe.unit_cost
        values: dict[str, object] = {
            "product": product.name,
            "unit_cost": None if cost is None else str(cost),
            "sale_price": (
                None if product.sale_price is None else str(product.sale_price)
            ),
            "gross_profit": (
                None if product.gross_profit is None else str(product.gross_profit)
            ),
            "gross_margin_percent": (
                None
                if product.gross_margin_percent is None
                else str(product.gross_margin_percent)
            ),
        }
        if cost is None:
            missing = (
                ", ".join(product.recipe.missing_prices)
                if product.recipe
                else "la receta"
            )
            return (
                f"El costo de {product.name} está incompleto. Falta: {missing}.",
                values,
            )
        if product.sale_price is None:
            return (
                f"El costo de {product.name} es Bs {cost:.2f}. ¿A qué precio lo vendes?",
                values,
            )
        markup = (
            None
            if not cost
            else ((product.sale_price - cost) / cost * 100).quantize(Decimal("0.01"))
        )
        values["markup_percent"] = None if markup is None else str(markup)
        warning = (
            " Atención: el precio está por debajo del costo de producción."
            if product.sale_price < cost
            else ""
        )
        margin = (
            "no calculable con precio cero"
            if product.gross_margin_percent is None
            else f"{product.gross_margin_percent:.2f}%"
        )
        return (
            f"{product.name}: costo Bs {cost:.2f}, precio habitual Bs {product.sale_price:.2f}, "
            f"ganancia bruta por unidad Bs {product.gross_profit:.2f}, margen bruto {margin}. "
            f"Recargo sobre el costo: {markup if markup is not None else 'no calculable'}%. "
            f"La ganancia bruta aún no descuenta alquiler, salarios y otros gastos operativos.{warning}"
        ), values

    def _get_action(
        self, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> PendingAction:
        """Find an action only for its business and original user."""

        statement = select(PendingAction).where(
            PendingAction.id == action_id,
            PendingAction.business_id == business_id,
            PendingAction.actor_id == actor_id,
        )
        action = self._session.scalar(statement.with_for_update())
        if action is None:
            raise RecordNotFound("Pending action not found")
        return action

    @staticmethod
    def _to_pending(action: PendingAction) -> PendingActionData:
        """Return safe pending-action fields."""

        return PendingActionData(
            id=action.id,
            action_type=action.action_type,
            preview=action.preview,
            status=action.status,
        )

    @staticmethod
    def _to_settings(setting: AssistantSetting) -> AssistantSettingsData:
        """Convert stored JSON parameters to typed settings."""

        temperature = setting.params.get("temperature", 0.2)
        max_output_tokens = setting.params.get("max_output_tokens", 1024)
        return AssistantSettingsData(
            prompt_version=setting.prompt_version,
            model_id=setting.model_id,
            system_prompt=setting.system_prompt,
            temperature=float(str(temperature)),
            max_output_tokens=int(str(max_output_tokens)),
        )
