
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import UserProfile
from app.core.dependencies import get_current_user
from app.services.restaurant import search_restaurants, get_menu
from app.services.cart import add_to_cart, view_cart
from app.services.confirmation import preview_order
from app.services.orders import place_order
from app.services.tracking import track_order
from app.services.cancellation import cancel_order

router = APIRouter(prefix="/api", tags=["Commerce"])


class AddCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(ge=1, le=20)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_acknowledged: bool = False


@router.get("/restaurants")
def restaurants(
    city: str,
    cuisine: str | None = None,
    min_rating: float | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user.id
    ).first()

    if not profile:
        raise HTTPException(400, "User profile missing")
    
    return [
        {
            "id": r.id,
            "name": r.name,
            "cuisine": r.cuisine,
            "rating": r.rating,
            "price_band": r.price_band,
        }
        for r in search_restaurants(
            db, city, profile=profile, cuisine=cuisine, min_rating=min_rating
        )
    ]


@router.get("/restaurants/{restaurant_id}/menu")
def menu(
    restaurant_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user.id
    ).first()

    try:
        result = get_menu(db, restaurant_id, profile)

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

    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/cart/items")
def add_item(
    data: AddCartRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user.id
    ).first()

    if not profile:
        raise HTTPException(400, "User profile missing")

    try:
        add_to_cart(db, user.id, profile, data.dish_id, data.quantity)
        return view_cart(db, user.id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/cart")
def cart(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return view_cart(db, user.id)


@router.post("/orders/preview")
def order_preview(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        return preview_order(db, user.id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/orders/place")
def order_place(
    data: PlaceOrderRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        return place_order(
            db,
            user.id,
            data.confirmation_id,
            data.high_value_acknowledged,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/orders/{order_id}")
def order_track(
    order_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        return track_order(db, user.id, order_id)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/orders/{order_id}/cancel")
def order_cancel(
    order_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        return cancel_order(db, user.id, order_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
