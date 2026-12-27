
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import copy
from app.models import Cart, CartItem, Dish, Restaurant, OrderConfirmation
from types import SimpleNamespace

def get_cart_snapshot(db, user_id):
    cart = db.query(Cart).filter(Cart.user_id == user_id).first()

    if not cart:
        raise ValueError("Your cart is empty")

    rows = db.query(CartItem, Dish).join(
        Dish, Dish.id == CartItem.dish_id
    ).filter(CartItem.cart_id == cart.id).all()

    if not rows:
        raise ValueError("Your cart is empty")

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == cart.restaurant_id
    ).first()

    if not restaurant or not restaurant.is_open:
        raise ValueError("Restaurant is currently closed")

    items = [
        {
            "dish_id": dish.id,
            "quantity": item.quantity,
            "price": str(item.unit_price),
        }
        for item, dish in rows
    ]

    total = sum(
        (item.unit_price * item.quantity for item, dish in rows),
        Decimal("0.00"),
    )

    snapshot = {
        "cart_id": str(cart.id),
        "restaurant_id": restaurant.id,
        "items": sorted(items, key=lambda x: x["dish_id"]),
        "total": str(total),
        "cart_version": cart.version,
    }

    cart_hash = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True).encode()
    ).hexdigest()

    return cart, rows, total, cart_hash


def preview_order(db, user_id):
    from app.models import UserProfile
    from app.services.safety import check_dish_safety

    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user_id
    ).first()

    if not profile or not profile.diet or profile.allergens is None:
        raise ValueError(
        "PROFILE_REQUIRED: Complete dietary and allergen profile required"
    )

    cart, rows, total, cart_hash = get_cart_snapshot(db, user_id)

    effective_profile = SimpleNamespace(
    diet=profile.diet,
    allergens=list(
        set(profile.allergens or [])
        | set(cart.request_allergens or [])
    ),
)
    effective_profile.allergens = list(
        set(profile.allergens or [])
        | set(cart.request_allergens or [])
    )

    for item, dish in rows:
        allowed, reason = check_dish_safety(dish, effective_profile)
        if not allowed:
            raise ValueError(
                f"SAFETY_CHECK_FAILED: {dish.name}: {reason}"
            )

    confirmation = OrderConfirmation(
        user_id=user_id,
        cart_id=cart.id,
        cart_hash=cart_hash,
        total=total,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )

    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return {
        "confirmation_id": str(confirmation.id),
        "total": str(total),
        "expires_at": confirmation.expires_at.isoformat(),
        "requires_high_value_acknowledgement": total > Decimal("2000"),
    }