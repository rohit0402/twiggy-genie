import pytest

from app.db.session import SessionLocal
from app.models import User, UserProfile
from app.services.restaurant import search_restaurants, get_menu


def test_restaurant_service():
    db = SessionLocal()
    user = None

    try:
        user = User(
            email="restaurant_test@example.com",
            is_active=True,
        )
        db.add(user)
        db.flush()

        profile = UserProfile(
            user_id=user.id,
            city="Bengaluru",
            diet="veg",
            allergens=[],
            default_budget=500,
        )
        db.add(profile)
        db.flush()

        restaurants = search_restaurants(
            db,
            city="Bengaluru",
            profile=profile,
        )

        assert isinstance(restaurants, list)

        menu = get_menu(db, "R001", profile)

        assert menu["restaurant"] is not None
        assert isinstance(menu["dishes"], list)

    finally:
        if user:
            db.query(UserProfile).filter(
                UserProfile.user_id == user.id
            ).delete(synchronize_session=False)

            db.delete(user)
            db.commit()

        db.close()