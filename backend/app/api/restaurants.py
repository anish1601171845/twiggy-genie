"""Restaurant discovery and menus (REST twin of search_restaurants / get_menu)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import current_user, db_session
from app.services import cart_service, catalog_service, recommendation_service
from app.services.context import UserContext

router = APIRouter(prefix="/api", tags=["catalogue"])


@router.get("/restaurants")
async def list_restaurants(
    ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session),
    query: str | None = Query(default=None, max_length=200), city: str | None = None, cuisine: str | None = None,
    diet: str | None = None, max_price: float | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5), max_eta_minutes: int | None = Query(default=None, ge=10),
    exclude_allergens: Annotated[list[str] | None, Query()] = None, spice_level: str | None = None,
    include_closed: bool = False, limit: int = Query(default=10, ge=1, le=25), offset: int = Query(default=0, ge=0),
) -> dict:
    cart = await cart_service.get_cart(db, ctx.user_id)
    p = catalog_service.SearchParams(query=query, city=city, cuisine=cuisine, diet=diet, max_price=max_price,
                                     min_rating=min_rating, max_eta_minutes=max_eta_minutes,
                                     exclude_allergens=exclude_allergens, spice_level=spice_level,
                                     include_closed=include_closed, limit=limit, offset=offset)
    return await catalog_service.search(db, ctx, p, ctx.constraints(cart))


@router.get("/restaurants/{restaurant_id}")
async def get_restaurant(restaurant_id: str, ctx: UserContext = Depends(current_user),
                         db: AsyncSession = Depends(db_session)) -> dict:
    from app.utils.clock import local_time_now
    r = await catalog_service.get_restaurant(db, restaurant_id)
    return catalog_service.restaurant_card(r, local_time_now())


@router.get("/restaurants/{restaurant_id}/menu")
async def get_menu(restaurant_id: str, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session),
                   include_ineligible: bool = False) -> dict:
    cart = await cart_service.get_cart(db, ctx.user_id)
    return await catalog_service.menu(db, ctx, restaurant_id, ctx.constraints(cart),
                                      include_ineligible=include_ineligible)


@router.get("/recommendations")
async def recommendations(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session),
                          weather: str | None = None) -> dict:
    cart = await cart_service.get_cart(db, ctx.user_id)
    return await recommendation_service.recommend(db, ctx, ctx.constraints(cart), weather=weather)
