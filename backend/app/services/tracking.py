
from datetime import datetime, timezone
from app.models import Order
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

    return {
        "order_id": str(order.id),
        "status": get_order_status(order),
        "total": str(order.total),
        "created_at": order.created_at.isoformat(),
    }
