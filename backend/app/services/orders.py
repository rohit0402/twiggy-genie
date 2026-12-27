
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
import copy
from sqlalchemy import delete
from app.models import (
    Order, OrderItem, OrderConfirmation,
    Cart, CartItem, Dish, UserProfile, Restaurant
)
from app.services.confirmation import get_cart_snapshot
from app.services.safety import check_dish_safety
from types import SimpleNamespace


def place_order(
    db,
    user_id,
    confirmation_id,
    high_value_acknowledged=False,
):
    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.id == UUID(str(confirmation_id)),
            OrderConfirmation.user_id == user_id,
        )
        .with_for_update()
        .first()
    )

    if not confirmation:
        raise ValueError("Invalid confirmation ID")

    if confirmation.consumed:
        raise ValueError("Confirmation has already been used")

    now = datetime.now(timezone.utc)

    if confirmation.expires_at <= now:
        raise ValueError("Confirmation has expired. Preview your cart again.")

    locked_cart = (
        db.query(Cart)
        .filter(Cart.user_id == user_id)
        .with_for_update()
        .first()
    )

    if not locked_cart:
        raise ValueError("Your cart is empty")

    cart, rows, total, current_hash = get_cart_snapshot(db, user_id)

    if confirmation.cart_id != cart.id:
        raise ValueError("Cart has changed. Preview your cart again.")

    if confirmation.cart_hash != current_hash:
        raise ValueError("Cart has changed. Preview your cart again.")

    if confirmation.total != total:
        raise ValueError("Cart total has changed. Preview again.")

    if total > Decimal("2000") and not high_value_acknowledged:
        raise ValueError("Explicit confirmation required for orders above ₹2,000")

    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user_id
    ).first()

    if not profile or not profile.diet or profile.allergens is None:
        raise ValueError(
        "PROFILE_REQUIRED: Complete dietary and allergen profile required"
    )

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == cart.restaurant_id
    ).first()

    if not restaurant or not restaurant.is_open:
        raise ValueError("Restaurant is closed and cannot accept orders")

    effective_profile = SimpleNamespace(
    diet=profile.diet,
    allergens=list(
        set(profile.allergens or [])
        | set(locked_cart.request_allergens or [])
    ),
)
    effective_profile.allergens = list(
        set(profile.allergens or [])
        | set(locked_cart.request_allergens or [])
    )
    # Recheck every dish at placement.
    for item, dish in rows:
        allowed, reason = check_dish_safety(dish, effective_profile)
        if not allowed:
            raise ValueError(f"{dish.name}: {reason}")

    order = Order(
        user_id=user_id,
        restaurant_id=restaurant.id,
        status="PLACED",
        total=total,
    )
    db.add(order)
    db.flush()

    for item, dish in rows:
        db.add(OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            dish_name=dish.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
        ))

    # Consume confirmation and clear cart atomically.
    confirmation.consumed = True

    db.execute(
        delete(CartItem).where(CartItem.cart_id == cart.id)
    )
    cart.restaurant_id = None

    db.commit()
    db.refresh(order)

    return {
        "order_id": str(order.id),
        "status": order.status,
        "total": str(order.total),
    }
