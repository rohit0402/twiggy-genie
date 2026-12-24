from app.db.session import SessionLocal
from app.services.restaurant import search_restaurants, get_menu

db = SessionLocal()

try:
    restaurants = search_restaurants(db, city="Bengaluru")
    print("Open restaurants:", len(restaurants))

    menu = get_menu(db, "R001")
    print("Restaurant:", menu["restaurant"].name)
    print("Menu dishes:", len(menu["dishes"]))

finally:
    db.close()