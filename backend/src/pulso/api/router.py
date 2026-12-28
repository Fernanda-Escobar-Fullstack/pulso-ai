"""Group HTTP endpoints in one router."""

from fastapi import APIRouter

from pulso.api.assistant import router as assistant_router
from pulso.api.assistant_admin import router as assistant_admin_router
from pulso.api.auth import router as auth_router
from pulso.api.businesses import router as businesses_router
from pulso.api.expenses import router as expenses_router
from pulso.api.health import router as health_router
from pulso.api.ingredient_lifecycle import router as ingredient_lifecycle_router
from pulso.api.ingredients import router as ingredients_router
from pulso.api.management import router as management_router
from pulso.api.manual_actions import router as manual_actions_router
from pulso.api.models import router as models_router
from pulso.api.workspace import router as workspace_router

# Register all public and protected API routes.
router = APIRouter()
router.include_router(health_router, tags=["system"])
router.include_router(auth_router, tags=["authentication"])
router.include_router(businesses_router, tags=["businesses"])
router.include_router(ingredients_router, tags=["ingredients"])
router.include_router(expenses_router, tags=["expenses"])
router.include_router(management_router, tags=["business management"])
router.include_router(assistant_router, tags=["assistant"])
router.include_router(assistant_admin_router, tags=["assistant administration"])
router.include_router(models_router, tags=["models"])
router.include_router(workspace_router, tags=["workspace"])

router.include_router(ingredient_lifecycle_router, tags=["ingredients"])

router.include_router(manual_actions_router, tags=["manual confirmations"])
