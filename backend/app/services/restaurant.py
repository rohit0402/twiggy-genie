
from collections import defaultdict

from sqlalchemy.orm import Session
from app.services.safety import check_dish_safety, normalize_city
from app.models import Restaurant, Dish
from app.services.safety import check_dish_safety


def search_restaurants(
    db: Session,
    city: str,
    profile,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price_band: int | None = None,
    min_rating: float | None = None,
):
    if not profile or not profile.diet or profile.allergens is None:
        raise ValueError("Complete dietary profile required")
    city = normalize_city(city)
    query = db.query(Restaurant).filter(
        Restaurant.city.ilike(city),
        Restaurant.is_open.is_(True),
    )

    if cuisine:
        query = query.filter(
            Restaurant.cuisine.ilike(f"%{cuisine}%")
        )

    if max_price_band is not None:
        query = query.filter(
            Restaurant.price_band <= max_price_band
        )

    if min_rating is not None:
        query = query.filter(
            Restaurant.rating >= min_rating
        )

    restaurants = query.all()

    if not restaurants:
        return []

    restaurant_ids = [r.id for r in restaurants]

    dishes = db.query(Dish).filter(
        Dish.restaurant_id.in_(restaurant_ids)
    ).all()

    eligible_restaurants = set()

    for dish in dishes:
        safe, _ = check_dish_safety(dish, profile)

        if not safe:
            continue

        # Additional per-request vegetarian filter.
        if veg_only and dish.veg_type != "veg":
            continue

        eligible_restaurants.add(dish.restaurant_id)

    return [
        restaurant for restaurant in restaurants
        if restaurant.id in eligible_restaurants
    ]


def get_menu(db, restaurant_id, profile):
    if not profile or not profile.diet or profile.allergens is None:
        raise ValueError("PROFILE_REQUIRED: Complete your dietary profile.")

    restaurant = (
        db.query(Restaurant)
        .filter(Restaurant.id == restaurant_id)
        .first()
    )

    if not restaurant:
        raise ValueError("Restaurant not found")

    dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == restaurant_id)
        .all()
    )

    safe_dishes = []
    excluded_count = 0

    for dish in dishes:
        allowed, _ = check_dish_safety(dish, profile)

        if allowed:
            safe_dishes.append(dish)
        else:
            excluded_count += 1

    return {
        "restaurant": restaurant,
        "dishes": safe_dishes,
        "excluded_dish_count": excluded_count,
    }