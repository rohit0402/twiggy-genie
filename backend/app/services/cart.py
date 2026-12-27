
from decimal import Decimal
import copy
from app.models import Cart, CartItem, Dish, Restaurant
from app.services.safety import check_dish_safety
from types import SimpleNamespace

def add_to_cart(db, user_id, profile, dish_id, quantity, commit: bool = True):
    if quantity < 1 or quantity > 20:
        raise ValueError("Quantity must be between 1 and 20")

    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if not dish:
        raise ValueError("Dish not found")

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == dish.restaurant_id
    ).first()

    if not restaurant or not restaurant.is_open:
        raise ValueError("Restaurant is currently closed")

    cart = db.query(Cart).filter(
        Cart.user_id == user_id
    ).with_for_update().first()

    if not cart:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()

    effective_profile = SimpleNamespace(
    diet=profile.diet,
    allergens=list(
        set(profile.allergens or [])
        | set(cart.request_allergens or [])
    ),
)

    allowed, reason = check_dish_safety(dish, effective_profile)
    if not allowed:
        raise ValueError(reason)

    if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
        raise ValueError(
            "One cart can contain dishes from only one restaurant"
        )

    cart.restaurant_id = dish.restaurant_id

    item = db.query(CartItem).filter(
        CartItem.cart_id == cart.id,
        CartItem.dish_id == dish_id,
    ).first()

    if item:
        if item.quantity + quantity > 20:
            raise ValueError("Maximum quantity per dish is 20")
        item.quantity += quantity
    else:
        item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=quantity,
            unit_price=Decimal(str(dish.price)),
        )
        db.add(item)

    cart.version += 1

    if commit:
        db.commit()
    return cart


def view_cart(db, user_id):
    cart = db.query(Cart).filter(
        Cart.user_id == user_id
    ).first()

    if not cart:
        return {"items": [], "total": "0.00"}

    items = db.query(CartItem, Dish).join(
        Dish, Dish.id == CartItem.dish_id
    ).filter(CartItem.cart_id == cart.id).all()

    total = sum(
        (item.unit_price * item.quantity for item, dish in items),
        Decimal("0.00"),
    )

    return {
        "cart_id": str(cart.id),
        "restaurant_id": cart.restaurant_id,
        "version": cart.version,
        "items": [
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
                "subtotal": str(item.unit_price * item.quantity),
            }
            for item, dish in items
        ],
        "total": str(total),
    }


def clear_cart(db, user_id):
    cart = (
        db.query(Cart)
        .filter(Cart.user_id == user_id)
        .with_for_update()
        .first()
    )

    if not cart:
        return view_cart(db, user_id)

    try:
        db.query(CartItem).filter(
            CartItem.cart_id == cart.id
        ).delete(synchronize_session=False)

        cart.restaurant_id = None
        cart.request_allergens = []
        cart.version += 1

        db.commit()

        return view_cart(db, user_id)

    except Exception:
        db.rollback()
        raise

