
from app.models import Order
from app.services.tracking import get_order_status


def cancel_order(db, user_id, order_id):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == user_id,
    ).with_for_update().first()

    if not order:
        raise ValueError("Order not found")

    current_status = get_order_status(order)

    if current_status not in {"PLACED", "ACCEPTED"}:
        raise ValueError(
            "Order can no longer be cancelled at this stage"
        )

    order.status = "CANCELLED"
    db.commit()

    return {
        "order_id": str(order.id),
        "status": "CANCELLED",
    }
