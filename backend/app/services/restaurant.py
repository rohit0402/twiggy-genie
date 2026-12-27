
import math
from sqlalchemy.orm import Session

from app.models import Restaurant, Dish
from app.services.safety import check_dish_safety, normalize_city


AVERAGE_SPEED_KMH = 20


def calculate_eta_minutes(restaurant, profile, prep_minutes):
    if profile.delivery_lat is None or profile.delivery_lng is None:
        raise ValueError("DELIVERY_ADDRESS_REQUIRED: Add delivery coordinates to calculate ETA.")

    if restaurant.lat is None or restaurant.lng is None:
        return None

    lat1 = math.radians(float(profile.delivery_lat))
    lon1 = math.radians(float(profile.delivery_lng))
    lat2 = math.radians(float(restaurant.lat))
    lon2 = math.radians(float(restaurant.lng))

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    distance_km = 6371 * 2 * math.asin(math.sqrt(a))
    travel_minutes = math.ceil(distance_km / AVERAGE_SPEED_KMH * 60)

    return int(prep_minutes) + travel_minutes


def search_restaurants(
    db: Session,
    city: str,
    profile,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price_band: int | None = None,
    max_dish_price: float | None = None,
    min_rating: float | None = None,
    max_delivery_eta_minutes: int | None = None,
    spicy: bool = False,
):
    if not profile or not profile.diet or profile.allergens is None:
        raise ValueError("Complete dietary profile required")

    if max_delivery_eta_minutes is not None:
        if profile.delivery_lat is None or profile.delivery_lng is None:
            raise ValueError(
                "DELIVERY_ADDRESS_REQUIRED: Add delivery coordinates to filter by ETA."
            )

    city = normalize_city(city)

    query = db.query(Restaurant).filter(
        Restaurant.city.ilike(city),
        Restaurant.is_open.is_(True),
    )

    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))

    if max_price_band is not None:
        query = query.filter(Restaurant.price_band <= max_price_band)

    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)

    restaurants = query.all()

    if not restaurants:
        return []

    dishes = db.query(Dish).filter(
        Dish.restaurant_id.in_([r.id for r in restaurants])
    ).all()

    eligible_restaurants = {}

    for dish in dishes:
        safe, _ = check_dish_safety(dish, profile)

        if not safe:
            continue

        if veg_only and dish.veg_type != "veg":
            continue

        if max_dish_price is not None and dish.price > max_dish_price:
            continue

        if spicy and (dish.spice_level is None or dish.spice_level < 3):
            continue

        

        restaurant = next(
            (r for r in restaurants if r.id == dish.restaurant_id),
            None,
        )

        if restaurant is None:
            continue

        eta = None

        if max_delivery_eta_minutes is not None:
            eta = calculate_eta_minutes(
                restaurant, profile, dish.prep_minutes
            )

            if eta is None or eta > max_delivery_eta_minutes:
                continue

        if restaurant.id not in eligible_restaurants:
            eligible_restaurants[restaurant.id] = eta
        elif eta is not None:
            previous = eligible_restaurants[restaurant.id]
            if previous is None or eta < previous:
                eligible_restaurants[restaurant.id] = eta

    results = []

    for restaurant in restaurants:
        if restaurant.id in eligible_restaurants:
            restaurant.estimated_eta_minutes = eligible_restaurants[restaurant.id]
            results.append(restaurant)

    return results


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
