
ALLERGEN_ALIASES = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "dairy": "milk",
    "milk": "milk",
    "tree nut": "tree nut",
    "tree nuts": "tree nut",
    "tree_nut": "tree nut",
    "treenut": "tree nut",
    "soy": "soy",
    "soya": "soy",
    "shellfish": "shellfish",
}

CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "banglore": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "hyderabad": "Hyderabad",
    "hderabad": "Hyderabad",
}


def normalize_allergen(value: str) -> str:
    normalized = value.strip().lower().replace("_", " ")
    return ALLERGEN_ALIASES.get(normalized, normalized)


def normalize_city(value: str) -> str:
    normalized = " ".join(value.strip().lower().split())
    return CITY_ALIASES.get(normalized, value.strip())



def check_dish_safety(dish, profile):
    if not profile or not profile.diet:
        return False, "Dietary profile missing or unclear"

    if profile.allergens is None:
        return False, "Allergen information missing from user profile"

    if dish.veg_type not in {"veg", "egg", "nonveg"}:
        return False, "Dish dietary classification missing or unclear"

    if dish.allergens is None:
        return False, "Dish allergen information missing"

    if not all(isinstance(a, str) for a in profile.allergens):
        return False, "Invalid allergen information in user profile"

    if not all(isinstance(a, str) for a in dish.allergens):
        return False, "Invalid dish allergen information"

    diet = profile.diet.strip().lower()

    if diet not in {"veg", "jain", "eggetarian", "nonveg"}:
        return False, "Unknown dietary preference"

    if diet == "veg" and dish.veg_type != "veg":
        return False, "Dish is not vegetarian"

    if diet == "jain":
        if dish.veg_type != "veg" or dish.jain_friendly is not True:
            return False, "Dish is not Jain-friendly"

    if diet == "eggetarian" and dish.veg_type == "nonveg":
        return False, "Non-vegetarian dish not allowed"

    dish_allergens = {
        normalize_allergen(a) for a in dish.allergens
    }

    user_allergens = {
        normalize_allergen(a) for a in profile.allergens
    }

    conflicts = dish_allergens.intersection(user_allergens)

    if conflicts:
        return False, (
            "Contains restricted allergens: "
            + ", ".join(sorted(conflicts))
        )

    return True, "Dish passed safety checks"
