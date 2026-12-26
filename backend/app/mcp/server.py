
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from jose import jwt, JWTError
from mcp.server.fastmcp import FastMCP, Context
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User, UserProfile


@asynccontextmanager
async def lifespan(server):
    yield


mcp = FastMCP(
    "Twiggy Genie",
    instructions="Food ordering tools. Never place orders without explicit user confirmation.",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
)


def get_authenticated_user(ctx: Context):
    request = ctx.request_context.request
    authorization = request.headers.get("authorization", "")

    if not authorization.startswith("Bearer "):
        raise ValueError("AUTH_REQUIRED: Bearer token required")

    token = authorization.split(" ", 1)[1]

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError as exc:
        print("MCP JWT decode failed:", type(exc).__name__, str(exc))
        raise ValueError("INVALID_TOKEN: JWT decode failed")

    try:
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, KeyError, TypeError) as exc:
        print("MCP JWT subject failed:", type(exc).__name__, str(exc))
        raise ValueError("INVALID_TOKEN: Invalid user ID in token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(
            User.id == user_id,
            User.is_active.is_(True),
        ).first()

        if not user:
            raise ValueError("USER_NOT_FOUND: Account unavailable")

        return user_id
    finally:
        db.close()


def get_user_context(ctx: Context):
    user_id = get_authenticated_user(ctx)
    db = SessionLocal()
    return db, user_id




@mcp.tool()
def search_restaurants(
    ctx: Context,
    city: str = "",
    cuisine: str = "",
    veg_only: bool = False,
    max_dish_price: float | None = None,
    min_rating: float = 0,
    max_delivery_eta_minutes: int | None = None,
) -> list[dict[str, Any]]:
    """
    Search open restaurants using the user's dietary and allergen profile.
    ETA filtering requires saved delivery coordinates.
    ETA includes dish preparation and estimated travel time.
    """
    from app.services.restaurant import search_restaurants as search

    db, user_id = get_user_context(ctx)

    try:
        profile = db.query(UserProfile).filter(
            UserProfile.user_id == user_id
        ).first()

        if not profile or not profile.diet or profile.allergens is None:
            raise ValueError("PROFILE_REQUIRED: Complete dietary profile required")

        resolved_city = (city or "").strip() or (profile.city or "").strip()

        if not resolved_city:
            raise ValueError("CITY_REQUIRED: Please provide a city or add one to your profile")

        restaurants = search(
            db,
            resolved_city,
            profile=profile,
            cuisine=cuisine.strip() or None,
            veg_only=veg_only,
            max_dish_price=max_dish_price,
            min_rating=min_rating or None,
            max_delivery_eta_minutes=max_delivery_eta_minutes,
        )

        price_note = (
            f" priced at or below ₹{max_dish_price}"
            if max_dish_price is not None else ""
        )

        results = []

        for r in restaurants:
            item = {
                "id": r.id,
                "name": r.name,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "price_band": r.price_band,
                "match_reason": (
                    f"At least one dish{price_note} matches the user's "
                    "dietary and allergen restrictions."
                ),
            }

            if max_delivery_eta_minutes is not None:
                item["estimated_eta_minutes"] = r.estimated_eta_minutes

            results.append(item)

        return results

    finally:
        db.close()


@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> dict:
    """Get menu dishes matching the user's dietary profile."""
    from app.services.restaurant import get_menu as fetch_menu

    db, user_id = get_user_context(ctx)

    try:
        profile = (
            db.query(UserProfile)
            .filter(UserProfile.user_id == user_id)
            .first()
        )

        result = fetch_menu(db, restaurant_id, profile)

        return {
            "restaurant": result["restaurant"].name,
            "dishes": [
                {
                    "id": d.id,
                    "name": d.name,
                    "price": str(d.price),
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "allergens": d.allergens,
                }
                for d in result["dishes"]
            ],
            "excluded_dish_count": result["excluded_dish_count"],
            "safety_notice": "Only dishes matching your dietary profile are shown."
        }

    finally:
        db.close()


@mcp.tool()
def update_delivery_location(
    ctx: Context,
    address: str = "",
    latitude: float | None = None,
    longitude: float | None = None,
    confirm_change: bool = False,
) -> dict:
    """Save or change the user's delivery address and coordinates."""

    import httpx

    db, user_id = get_user_context(ctx)

    try:
        profile = db.query(UserProfile).filter(
            UserProfile.user_id == user_id
        ).first()

        if not profile:
            raise ValueError("PROFILE_REQUIRED")

        if profile.address and not confirm_change:
            if address.strip() != profile.address.strip():
                raise ValueError(
                    "LOCATION_CHANGE_CONFIRMATION_REQUIRED: "
                    "Ask the user to confirm changing their saved location."
                )

        if latitude is not None or longitude is not None:
            if latitude is None or longitude is None:
                raise ValueError("Both coordinates are required")

            if not -90 <= latitude <= 90:
                raise ValueError("Invalid latitude")

            if not -180 <= longitude <= 180:
                raise ValueError("Invalid longitude")

        else:
            if not address.strip():
                raise ValueError("Address is required")

            response = httpx.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": address,
                    "format": "json",
                    "limit": 1,
                },
                headers={"User-Agent": "TwiggyGenie/1.0"},
                timeout=15,
            )
            response.raise_for_status()
            results = response.json()

            if not results:
                raise ValueError("Address could not be located")

            latitude = float(results[0]["lat"])
            longitude = float(results[0]["lon"])

        profile.address = address.strip() or (
            f"{latitude}, {longitude}"
        )
        profile.delivery_lat = latitude
        profile.delivery_lng = longitude

        db.commit()

        return {
            "success": True,
            "address": profile.address,
            "delivery_lat": latitude,
            "delivery_lng": longitude,
            "message": "Delivery location updated successfully",
        }

    finally:
        db.close()


@mcp.tool()
def add_to_cart(
    ctx: Context,
    dish_id: str,
    quantity: int = 1,
) -> dict:
    """Add a dish after checking the user's dietary restrictions."""
    from app.models import UserProfile
    from app.services.cart import add_to_cart as add
    from app.services.cart import view_cart
    db, user_id = get_user_context(ctx)
    try:
        profile = db.query(UserProfile).filter(
            UserProfile.user_id == user_id
        ).first()

        if not profile:
            raise ValueError("PROFILE_REQUIRED: User profile missing")

        add(db, user_id, profile, dish_id, quantity)
        return view_cart(db, user_id)
    finally:
        db.close()


@mcp.tool()
def view_cart(ctx: Context) -> dict:
    """View the authenticated user's cart."""
    from app.services.cart import view_cart as fetch_cart
    db, user_id = get_user_context(ctx)
    try:
        return fetch_cart(db, user_id)
    finally:
        db.close()



@mcp.tool()
def preview_order(ctx: Context) -> dict:
    """Preview the cart and create a confirmation ID."""
    from app.services.confirmation import preview_order as preview
    db, user_id = get_user_context(ctx)
    try:
        return preview(db, user_id)
    finally:
        db.close()


@mcp.tool()
def place_order(
    ctx: Context,
    confirmation_id: str,
    high_value_acknowledged: bool = False,
) -> dict:
    """Place an order only after explicit user confirmation."""
    raise ValueError(
        "DIRECT_PLACEMENT_DISABLED: The Genie must obtain user confirmation "
        "and invoke placement through the trusted confirmation workflow."
    )


@mcp.tool()
def track_order(ctx: Context, order_id: str) -> dict:
    """Track an order belonging to the authenticated user."""
    from app.services.tracking import track_order as track
    db, user_id = get_user_context(ctx)
    try:
        return track(db, user_id, order_id)
    finally:
        db.close()


@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> dict:
    """Cancel an eligible order belonging to the authenticated user."""
    from app.services.cancellation import cancel_order as cancel
    db, user_id = get_user_context(ctx)
    try:
        return cancel(db, user_id, order_id)
    finally:
        db.close()


mcp_app = mcp.streamable_http_app()
