
from types import SimpleNamespace
from app.services.safety import check_dish_safety

dish = SimpleNamespace(
    veg_type="nonveg",
    jain_friendly=False,
    allergens=["shellfish"],
)

profile = SimpleNamespace(
    diet="veg",
    allergens=["shellfish"],
)

allowed, reason = check_dish_safety(dish, profile)

print("Allowed:", allowed)
print("Reason:", reason)
