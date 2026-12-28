"""Expose manual business management and financial calculations."""

from datetime import UTC, date, datetime
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from pulso.api.dependencies import (
    CurrentUser,
    IngredientServiceDependency,
    ManagementServiceDependency,
    get_session,
)
from pulso.api.management_schemas import (
    BreakEvenRequest,
    BreakEvenResponse,
    CostImpactResponse,
    FinancialAnalysisResponse,
    FinancialSummaryResponse,
    IngredientPriceRequest,
    IngredientRegistrationRequest,
    MarginRequest,
    MarginResponse,
    MediaResponse,
    MultiProductBreakEvenRequest,
    MultiProductBreakEvenResponse,
    PricePointResponse,
    ProductBreakEvenResponse,
    ProductRequest,
    ProductResponse,
    PurchaseRequest,
    PurchaseResponse,
    RecipeRequest,
    RecipeResponse,
    SaleQuoteResponse,
    SaleRequest,
    SaleResponse,
    SimulationRequest,
    SimulationResponse,
)
from pulso.api.manual_actions import require_manual_confirmation
from pulso.application.management_models import (
    PurchaseLineInput,
    RecipeItemInput,
    SaleLineInput,
)
from pulso.domain.exceptions import InvalidBusinessData, RecordNotFound
from pulso.domain.media import (
    matches_file_signature,
    normalize_media_type,
    validate_image,
)
from pulso.infrastructure.database.models import MediaAsset
from pulso.infrastructure.database.private_media import (
    require_visible_photo,
    visible_media,
)
from pulso.infrastructure.database.repositories import SqlBusinessAccess
from pulso.infrastructure.media_storage import LocalMediaStorage

router = APIRouter(
    prefix="/businesses/{business_id}",
    dependencies=[Depends(require_manual_confirmation)],
)
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


@router.post(
    "/media", response_model=MediaResponse, status_code=status.HTTP_201_CREATED
)
async def upload_image(
    business_id: UUID,
    request: Request,
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    file: Annotated[UploadFile, File()],
) -> MediaResponse:
    """Save one private product image without calling the AI provider."""

    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    content_type = normalize_media_type(file.content_type or "")
    if content_type not in IMAGE_TYPES:
        raise InvalidBusinessData("La foto debe ser PNG, JPEG o WebP")
    maximum = request.app.state.settings.image_max_bytes
    data = await file.read(maximum + 1)
    await file.close()
    if not data or len(data) > maximum:
        raise InvalidBusinessData("La foto está vacía o supera el tamaño permitido")
    if not matches_file_signature(content_type, data):
        raise InvalidBusinessData("El contenido de la foto no coincide con su formato")
    validate_image(content_type, data)
    key = LocalMediaStorage(request.app.state.settings.media_storage_path).save(
        business_id=business_id, name=file.filename or "photo", data=data
    )
    asset = MediaAsset(
        business_id=business_id,
        type=content_type,
        storage_key=key,
        uploaded_by=user.id,
        original_name=(
            None
            if file.filename is None
            else file.filename.replace("\\", "/").rsplit("/", 1)[-1][:255]
        ),
        size_bytes=len(data),
    )
    session.add(asset)
    session.flush()
    return MediaResponse(id=asset.id, content_type=content_type)


@router.get("/media/{media_id}")
def get_image(
    business_id: UUID,
    media_id: UUID,
    request: Request,
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    """Return a private photo only to a reader of its business."""

    SqlBusinessAccess(session).require_reader(user_id=user.id, business_id=business_id)
    asset = session.scalar(
        select(MediaAsset).where(
            MediaAsset.business_id == business_id,
            MediaAsset.id == media_id,
            MediaAsset.type.in_(IMAGE_TYPES),
            MediaAsset.is_deleted.is_(False),
            visible_media(user.id, business_id),
        )
    )
    if asset is None:
        raise RecordNotFound("Foto no encontrada")
    root = Path(request.app.state.settings.media_storage_path).resolve()
    path = (root / asset.storage_key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise RecordNotFound("Foto no encontrada")
    return Response(
        path.read_bytes(),
        media_type=asset.type,
        headers={"Cache-Control": "private, no-store"},
    )


def _purchase_lines(payload: PurchaseRequest) -> tuple[PurchaseLineInput, ...]:
    return tuple(PurchaseLineInput(**line.model_dump()) for line in payload.lines)


@router.post(
    "/ingredient-registrations",
    response_model=PurchaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_ingredient_with_price(
    business_id: UUID,
    payload: IngredientRegistrationRequest,
    user: CurrentUser,
    ingredient_service: IngredientServiceDependency,
    management_service: ManagementServiceDependency,
) -> PurchaseResponse:
    """Create an ingredient and its first price without using AI."""

    ingredient = ingredient_service.create(
        user_id=user.id,
        business_id=business_id,
        name=payload.name,
        base_unit=payload.base_unit,
    )
    purchase = management_service.record_reference_price(
        user_id=user.id,
        business_id=business_id,
        purchased_at=payload.purchased_at or datetime.now(UTC),
        supplier_note=payload.supplier_note,
        line=PurchaseLineInput(
            ingredient_id=ingredient.id,
            quantity=payload.quantity,
            unit=payload.unit,
            total_price=payload.total_price,
        ),
    )
    return PurchaseResponse.from_record(purchase)


@router.post(
    "/ingredients/{ingredient_id}/prices",
    response_model=PurchaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_ingredient_price(
    business_id: UUID,
    ingredient_id: UUID,
    payload: IngredientPriceRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> PurchaseResponse:
    """Append a price without replacing previous purchase records."""

    purchase = service.record_reference_price(
        user_id=user.id,
        business_id=business_id,
        purchased_at=payload.purchased_at or datetime.now(UTC),
        supplier_note=payload.supplier_note,
        line=PurchaseLineInput(
            ingredient_id=ingredient_id,
            quantity=payload.quantity,
            unit=payload.unit,
            total_price=payload.total_price,
        ),
    )
    return PurchaseResponse.from_record(purchase)


@router.post(
    "/purchases", response_model=PurchaseResponse, status_code=status.HTTP_201_CREATED
)
def create_purchase(
    business_id: UUID,
    payload: PurchaseRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> PurchaseResponse:
    item = service.create_purchase(
        user_id=user.id,
        business_id=business_id,
        purchased_at=payload.purchased_at,
        supplier_note=payload.supplier_note,
        lines=_purchase_lines(payload),
    )
    return PurchaseResponse.from_record(item)


@router.get("/purchases", response_model=list[PurchaseResponse])
def list_purchases(
    business_id: UUID, user: CurrentUser, service: ManagementServiceDependency
) -> list[PurchaseResponse]:
    return [
        PurchaseResponse.from_record(item)
        for item in service.list_purchases(user_id=user.id, business_id=business_id)
    ]


@router.get("/purchases/{purchase_id}", response_model=PurchaseResponse)
def get_purchase(
    business_id: UUID,
    purchase_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> PurchaseResponse:
    return PurchaseResponse.from_record(
        service.get_purchase(
            user_id=user.id, business_id=business_id, purchase_id=purchase_id
        )
    )


@router.patch("/purchases/{purchase_id}", response_model=PurchaseResponse)
def update_purchase(
    business_id: UUID,
    purchase_id: UUID,
    payload: PurchaseRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> PurchaseResponse:
    item = service.update_purchase(
        user_id=user.id,
        business_id=business_id,
        purchase_id=purchase_id,
        purchased_at=payload.purchased_at,
        supplier_note=payload.supplier_note,
        lines=_purchase_lines(payload),
    )
    return PurchaseResponse.from_record(item)


@router.delete("/purchases/{purchase_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_purchase(
    business_id: UUID,
    purchase_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> Response:
    service.delete_purchase(
        user_id=user.id, business_id=business_id, purchase_id=purchase_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED
)
def create_product(
    business_id: UUID,
    payload: ProductRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
    session: Annotated[Session, Depends(get_session)],
) -> ProductResponse:
    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    if payload.photo_id is not None:
        require_visible_photo(session, business_id, user.id, payload.photo_id)
    return ProductResponse.from_record(
        service.create_product(
            user_id=user.id,
            business_id=business_id,
            name=payload.name,
            photo_id=payload.photo_id,
            sale_price=payload.sale_price,
        )
    )


@router.get("/products", response_model=list[ProductResponse])
def list_products(
    business_id: UUID, user: CurrentUser, service: ManagementServiceDependency
) -> list[ProductResponse]:
    return [
        ProductResponse.from_record(item)
        for item in service.list_products(user_id=user.id, business_id=business_id)
    ]


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product(
    business_id: UUID,
    product_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> ProductResponse:
    return ProductResponse.from_record(
        service.get_product(
            user_id=user.id, business_id=business_id, product_id=product_id
        )
    )


@router.patch("/products/{product_id}", response_model=ProductResponse)
def update_product(
    business_id: UUID,
    product_id: UUID,
    payload: ProductRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
    session: Annotated[Session, Depends(get_session)],
) -> ProductResponse:
    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    if payload.photo_id is not None:
        require_visible_photo(session, business_id, user.id, payload.photo_id)
    return ProductResponse.from_record(
        service.update_product(
            user_id=user.id,
            business_id=business_id,
            product_id=product_id,
            name=payload.name,
            photo_id=payload.photo_id,
            sale_price=payload.sale_price,
            keep_sale_price="sale_price" not in payload.model_fields_set,
        )
    )


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    business_id: UUID,
    product_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> Response:
    service.delete_product(
        user_id=user.id, business_id=business_id, product_id=product_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _recipe_items(payload: RecipeRequest) -> tuple[RecipeItemInput, ...]:
    return tuple(RecipeItemInput(**item.model_dump()) for item in payload.items)


@router.post(
    "/products/{product_id}/recipes",
    response_model=RecipeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_recipe(
    business_id: UUID,
    product_id: UUID,
    payload: RecipeRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> RecipeResponse:
    item = service.create_recipe(
        user_id=user.id,
        business_id=business_id,
        product_id=product_id,
        yield_units=payload.yield_units,
        preparation=payload.preparation,
        items=_recipe_items(payload),
    )
    return RecipeResponse.from_record(item)


@router.get("/products/{product_id}/recipes", response_model=list[RecipeResponse])
def list_recipes(
    business_id: UUID,
    product_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> list[RecipeResponse]:
    items = service.list_recipes(
        user_id=user.id, business_id=business_id, product_id=product_id
    )
    return [RecipeResponse.from_record(item) for item in items]


@router.get("/products/{product_id}/recipes/{recipe_id}", response_model=RecipeResponse)
def get_recipe(
    business_id: UUID,
    product_id: UUID,
    recipe_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> RecipeResponse:
    return RecipeResponse.from_record(
        service.get_recipe(
            user_id=user.id,
            business_id=business_id,
            product_id=product_id,
            recipe_id=recipe_id,
        )
    )


@router.delete(
    "/products/{product_id}/recipes/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_recipe(
    business_id: UUID,
    product_id: UUID,
    recipe_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> Response:
    service.delete_recipe(
        user_id=user.id,
        business_id=business_id,
        product_id=product_id,
        recipe_id=recipe_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _sale_lines(payload: SaleRequest) -> tuple[SaleLineInput, ...]:
    return tuple(SaleLineInput(**line.model_dump()) for line in payload.lines)


@router.post("/sales", response_model=SaleResponse, status_code=status.HTTP_201_CREATED)
def create_sale(
    business_id: UUID,
    payload: SaleRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> SaleResponse:
    return SaleResponse.from_record(
        service.create_sale(
            user_id=user.id,
            business_id=business_id,
            sold_at=payload.sold_at,
            lines=_sale_lines(payload),
        )
    )


@router.get("/sales", response_model=list[SaleResponse])
def list_sales(
    business_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
    period_start: date | None = None,
    period_end: date | None = None,
) -> list[SaleResponse]:
    items = service.list_sales(
        user_id=user.id,
        business_id=business_id,
        period_start=period_start,
        period_end=period_end,
    )
    return [SaleResponse.from_record(item) for item in items]


@router.post("/sales/quote", response_model=SaleQuoteResponse)
def quote_sale(
    business_id: UUID,
    payload: SaleRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> SaleQuoteResponse:
    """Calculate the displayed total on the backend."""

    return SaleQuoteResponse(
        total_income=service.quote_sale(
            user_id=user.id,
            business_id=business_id,
            lines=tuple(SaleLineInput(**line.model_dump()) for line in payload.lines),
        )
    )


@router.get("/sales/{sale_id}", response_model=SaleResponse)
def get_sale(
    business_id: UUID,
    sale_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> SaleResponse:
    return SaleResponse.from_record(
        service.get_sale(user_id=user.id, business_id=business_id, sale_id=sale_id)
    )


@router.patch("/sales/{sale_id}", response_model=SaleResponse)
def update_sale(
    business_id: UUID,
    sale_id: UUID,
    payload: SaleRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> SaleResponse:
    return SaleResponse.from_record(
        service.update_sale(
            user_id=user.id,
            business_id=business_id,
            sale_id=sale_id,
            sold_at=payload.sold_at,
            lines=_sale_lines(payload),
        )
    )


@router.delete("/sales/{sale_id}", response_model=SaleResponse)
def cancel_sale(
    business_id: UUID,
    sale_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> SaleResponse:
    return SaleResponse.from_record(
        service.cancel_sale(user_id=user.id, business_id=business_id, sale_id=sale_id)
    )


@router.get(
    "/ingredients/{ingredient_id}/price-history",
    response_model=list[PricePointResponse],
)
def price_history(
    business_id: UUID,
    ingredient_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> list[PricePointResponse]:
    items = service.price_history(
        user_id=user.id, business_id=business_id, ingredient_id=ingredient_id
    )
    return [PricePointResponse.from_record(item) for item in items]


@router.get(
    "/ingredients/{ingredient_id}/cost-impacts", response_model=list[CostImpactResponse]
)
def cost_impacts(
    business_id: UUID,
    ingredient_id: UUID,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> list[CostImpactResponse]:
    items = service.cost_impacts(
        user_id=user.id, business_id=business_id, ingredient_id=ingredient_id
    )
    return [CostImpactResponse.from_record(item) for item in items]


@router.get("/finance/summary", response_model=FinancialSummaryResponse)
def financial_summary(
    business_id: UUID,
    period_start: date,
    period_end: date,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> FinancialSummaryResponse:
    return FinancialSummaryResponse.from_record(
        service.financial_summary(
            user_id=user.id,
            business_id=business_id,
            period_start=period_start,
            period_end=period_end,
        )
    )


@router.post("/finance/margin", response_model=MarginResponse)
def calculate_margin(
    business_id: UUID,
    payload: MarginRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> MarginResponse:
    service.check_reader(user_id=user.id, business_id=business_id)
    contribution = payload.sale_price - payload.unit_cost
    margin = contribution / payload.sale_price * 100
    markup = None if payload.unit_cost == 0 else contribution / payload.unit_cost * 100
    suggested = payload.unit_cost / (1 - payload.target_margin_percent / 100)
    return MarginResponse(
        contribution=contribution.quantize(Decimal("0.01")),
        margin_percent=margin.quantize(Decimal("0.01")),
        markup_percent=None if markup is None else markup.quantize(Decimal("0.01")),
        suggested_price=suggested.quantize(Decimal("0.01")),
    )


@router.post("/finance/break-even", response_model=BreakEvenResponse)
def calculate_break_even(
    business_id: UUID,
    payload: BreakEvenRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> BreakEvenResponse:
    service.check_reader(user_id=user.id, business_id=business_id)
    contribution = payload.sale_price - payload.variable_cost
    if contribution <= 0:
        raise InvalidBusinessData("El margen de contribución debe ser mayor que cero")
    units = int(
        (payload.fixed_costs / contribution).to_integral_value(rounding=ROUND_CEILING)
    )
    return BreakEvenResponse(
        units=units,
        sales_amount=(Decimal(units) * payload.sale_price).quantize(Decimal("0.01")),
        actual_difference=(
            None
            if payload.actual_sales is None
            else (payload.actual_sales - Decimal(units) * payload.sale_price).quantize(
                Decimal("0.01")
            )
        ),
        reached=(
            None
            if payload.actual_sales is None
            else payload.actual_sales >= Decimal(units) * payload.sale_price
        ),
    )


@router.post(
    "/finance/multi-product-break-even", response_model=MultiProductBreakEvenResponse
)
def calculate_multi_product_break_even(
    business_id: UUID,
    payload: MultiProductBreakEvenRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> MultiProductBreakEvenResponse:
    service.check_reader(user_id=user.id, business_id=business_id)
    total_mix = sum((item.sales_mix_percent for item in payload.products), Decimal("0"))
    if total_mix != Decimal("100"):
        raise InvalidBusinessData("La mezcla de ventas debe sumar 100%")
    weighted = sum(
        (
            (item.sale_price - item.variable_cost) * item.sales_mix_percent / 100
            for item in payload.products
        ),
        Decimal("0"),
    )
    if weighted <= 0:
        raise InvalidBusinessData("La contribución ponderada debe ser mayor que cero")
    total_units = int(
        (payload.fixed_costs / weighted).to_integral_value(rounding=ROUND_CEILING)
    )
    products = [
        ProductBreakEvenResponse(
            name=item.name,
            units=int(
                (Decimal(total_units) * item.sales_mix_percent / 100).to_integral_value(
                    rounding=ROUND_CEILING
                )
            ),
        )
        for item in payload.products
    ]
    return MultiProductBreakEvenResponse(
        total_units=total_units,
        weighted_contribution=weighted.quantize(Decimal("0.01")),
        products=products,
    )


@router.post("/finance/simulation", response_model=SimulationResponse)
def simulate_finances(
    business_id: UUID,
    payload: SimulationRequest,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> SimulationResponse:
    service.check_reader(user_id=user.id, business_id=business_id)
    income = payload.units * payload.sale_price
    total_costs = payload.units * payload.variable_cost + payload.fixed_costs
    return SimulationResponse(
        income=income.quantize(Decimal("0.01")),
        total_costs=total_costs.quantize(Decimal("0.01")),
        profit=(income - total_costs).quantize(Decimal("0.01")),
    )


@router.get("/finance/analysis", response_model=FinancialAnalysisResponse)
def analyze_finances(
    business_id: UUID,
    period_start: date,
    period_end: date,
    user: CurrentUser,
    service: ManagementServiceDependency,
) -> FinancialAnalysisResponse:
    """Explain stored financial results with simple deterministic rules."""

    summary = service.financial_summary(
        user_id=user.id,
        business_id=business_id,
        period_start=period_start,
        period_end=period_end,
    )
    alerts: list[str] = []
    recommendations: list[str] = []
    if summary.income == 0:
        alerts.append("No hay ingresos registrados en el periodo.")
        recommendations.append(
            "Registra las ventas del periodo para completar el análisis."
        )
    if summary.profit < 0:
        alerts.append("El negocio presenta una pérdida en el periodo.")
        recommendations.append(
            "Revisa los costos y precios antes de realizar nuevos gastos."
        )
    elif summary.profit > 0:
        recommendations.append(
            "El periodo tiene utilidad positiva. Compara este resultado cada mes."
        )
    if summary.variable_costs > summary.income and summary.income > 0:
        alerts.append("Los costos variables superan los ingresos.")
    return FinancialAnalysisResponse(
        summary=FinancialSummaryResponse.from_record(summary),
        alerts=alerts,
        recommendations=recommendations,
    )
