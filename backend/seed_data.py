
import json
from pathlib import Path

from sqlalchemy import text
from app.db.session import SessionLocal
from app.models import Restaurant, Dish

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load_json(filename):
    with open(DATA / filename, "r", encoding="utf-8") as file:
        records = json.load(file)

    if not isinstance(records, list):
        raise ValueError(f"{filename} must contain a JSON array")

    return records


def seed():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    db = SessionLocal()

    try:
        # Avoid duplicate imports.
        if db.query(Restaurant).count() or db.query(Dish).count():
            raise RuntimeError(
                "Database already contains restaurant or dish data."
            )

        restaurant_objects = [
            Restaurant(
                id=r["id"],
                name=r["name"],
                city=r["city"],
                cuisine=r["cuisine"],
                description=r["description"],
                rating=r["rating"],
                lat=r["lat"],
                lng=r["lng"],
                is_open=r["is_open"],
                open_hours=r["open_hours"],
                price_band=r["price_band"],
            )
            for r in restaurants
        ]

        db.add_all(restaurant_objects)
        db.flush()

        dish_objects = [
            Dish(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                price=d["price"],
                veg_type=d["veg_type"],
                jain_friendly=d["jain_friendly"],
                allergens=d["allergens"],
                rating=d["rating"],
                prep_minutes=d["prep_minutes"],
                spice_level=d["spice_level"],
            )
            for d in dishes
        ]

        db.add_all(dish_objects)
        db.commit()

        print(f"Restaurants imported: {len(restaurant_objects)}")
        print(f"Dishes imported: {len(dish_objects)}")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
