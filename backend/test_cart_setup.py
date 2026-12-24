from sqlalchemy import inspect, text
from app.db.session import engine

inspector = inspect(engine)

print("Cart tables exist:",
      "carts" in inspector.get_table_names(),
      "cart_items" in inspector.get_table_names())

with engine.connect() as conn:
    restaurants = conn.execute(
        text("SELECT COUNT(*) FROM restaurants")
    ).scalar()

    dishes = conn.execute(
        text("SELECT COUNT(*) FROM dishes")
    ).scalar()

print("Restaurants:", restaurants)
print("Dishes:", dishes)