
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session
from app.services.restaurant import get_menu

from app.models import PendingAction, Cart, CartItem, UserProfile
from app.services.cart import add_to_cart


def create_pending_action(
    db: Session,
    user_id,
    action_type: str,
    payload: dict | None = None,
    cart_version: int = 0,
):
    db.query(PendingAction).filter(
        PendingAction.user_id == user_id,
        PendingAction.consumed.is_(False),
    ).update(
        {"consumed": True},
        synchronize_session=False,
    )

    action = PendingAction(
        user_id=user_id,
        action_type=action_type,
        payload=payload or {},
        cart_version=cart_version,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )

    db.add(action)
    db.commit()
    db.refresh(action)
    return action


def resolve_pending_action(db: Session, user_id, approved: bool):
    try:
        action = (
            db.query(PendingAction)
            .filter(
                PendingAction.user_id == user_id,
                PendingAction.consumed.is_(False),
            )
            .order_by(PendingAction.created_at.desc())
            .with_for_update()
            .first()
        )

        if not action:
            return {
                "success": False,
                "message": "There is no pending confirmation.",
            }

        now = datetime.now(timezone.utc)
        expires_at = action.expires_at

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if expires_at <= now:
            action.consumed = True
            db.commit()
            return {
                "success": False,
                "message": "Confirmation expired. Please try again.",
            }

        if action.action_type == "OPEN_RESTAURANT_MENU":
            if not approved:
                action.consumed = True
                db.commit()
                return {
                    "success": True,
                    "message": "Okay, I won't open that restaurant.",
                }

            profile = db.query(UserProfile).filter(
                UserProfile.user_id == user_id
            ).first()

            if not profile:
                raise ValueError("User profile not found")

            menu = get_menu(
                db=db,
                restaurant_id=action.payload["restaurant_id"],
                profile=profile,
            )

            action.consumed = True
            db.commit()

            restaurant = menu["restaurant"]
            dishes = menu["dishes"]

            dish_list = "\n".join(
                f"- {dish.name}: ₹{dish.price}"
                for dish in dishes
            )

            return {
                "success": True,
                "message": (
                    f"Menu for {restaurant.name}:\n"
                    f"{dish_list}\n"
                    f"{menu['excluded_dish_count']} dishes excluded "
                    "due to your dietary restrictions."
                ),
            }

        cart = (
            db.query(Cart)
            .filter(Cart.user_id == user_id)
            .with_for_update()
            .first()
        )

        current_version = cart.version if cart else 0

        if current_version != action.cart_version:
            action.consumed = True
            db.commit()
            return {
                "success": False,
                "message": "Your cart has changed. Please try again.",
            }

        if not approved:
            action.consumed = True
            db.commit()
            return {
                "success": True,
                "message": "Cancelled. Your cart has not been changed.",
            }

        if action.action_type == "CLEAR_CART":
            if cart:
                db.query(CartItem).filter(
                    CartItem.cart_id == cart.id
                ).delete(synchronize_session=False)

                cart.restaurant_id = None
                cart.version += 1

            action.consumed = True
            db.commit()

            return {
                "success": True,
                "message": "Your cart has been cleared.",
            }

        if action.action_type == "REPLACE_CART_AND_ADD":
            if cart:
                db.query(CartItem).filter(
                    CartItem.cart_id == cart.id
                ).delete(synchronize_session=False)

                cart.restaurant_id = None
                cart.version += 1

            profile = db.query(UserProfile).filter(
                UserProfile.user_id == user_id
            ).first()

            if not profile:
                raise ValueError("User profile not found")

            action.consumed = True

            add_to_cart(
                db=db,
                user_id=user_id,
                profile=profile,
                dish_id=action.payload["dish_id"],
                quantity=action.payload["quantity"],
                commit=False,
            )
            action.consumed = True
            db.commit()
            return {
                "success": True,
                "message": "Your previous cart was cleared and the requested dish was added.",
            }

        raise ValueError("Unsupported pending action")

    except Exception:
        db.rollback()
        raise
