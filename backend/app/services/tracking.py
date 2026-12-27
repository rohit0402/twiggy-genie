
from datetime import datetime, timezone

from app.models import Order, OrderItem, Restaurant, UserProfile

STAGES = [
    ("PLACED", 0),
    ("ACCEPTED", 60),
    ("PREPARING", 180),
    ("OUT_FOR_DELIVERY", 300),
    ("DELIVERED", 600),
]


def get_order_status(order):
    if order.status in {"CANCELLED", "DELIVERED"}:
        return order.status

    created = order.created_at

    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)

    elapsed = (
        datetime.now(timezone.utc) - created
    ).total_seconds()

    status = "PLACED"

    for stage, threshold in STAGES:
        if elapsed >= threshold:
            status = stage

    return status


def track_order(db, user_id, order_id):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == user_id,
    ).first()

    if not order:
        raise ValueError("Order not found")

    status = get_order_status(order)

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == order.restaurant_id
    ).first()

    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user_id
    ).first()

    items = db.query(OrderItem).filter(
        OrderItem.order_id == order.id
    ).all()

    return {
        "order_id": str(order.id),
        "status": status,
        "total": str(order.total),
        "created_at": order.created_at.isoformat(),
        "restaurant": restaurant.name if restaurant else None,
        "delivery_address": profile.address if profile else None,
        "can_cancel": status in {"PLACED", "ACCEPTED"},
        "items": [
            {
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
                "subtotal": str(item.unit_price * item.quantity),
            }
            for item in items
        ],
        "timeline": [
            {
                "status": stage,
                "completed": (
                    stage == status
                    or (
                        status in [s[0] for s in STAGES]
                        and STAGES.index((stage, threshold))
                        < next(
                            i for i, s in enumerate(STAGES)
                            if s[0] == status
                        )
                    )
                ),
            }
            for stage, threshold in STAGES
        ],
    }
