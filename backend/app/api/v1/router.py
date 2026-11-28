from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.admin.router import admin_router
from app.modules.engagement.router import analytics_router
from app.modules.identity.router import auth_router, guard_router
from app.modules.listings.router import businesses_router, reference_router
from app.modules.maps.router import maps_router
from app.modules.moderation.router import trust_router
from app.modules.monetization.router import monetization_router
from app.modules.search.router import search_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(guard_router)
api_v1_router.include_router(reference_router)
api_v1_router.include_router(maps_router)
api_v1_router.include_router(businesses_router)
api_v1_router.include_router(search_router)
api_v1_router.include_router(trust_router)
api_v1_router.include_router(monetization_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(analytics_router)
