
import re


CITIES = (
    "Bengaluru|Bangalore|Banglore|Mumbai|Bombay|"
    "Delhi|Hyderabad|Hderabad|Chennai|Pune"
)


def route_intent(message: str):
    text = message.strip()
    lower = text.lower()

    # View cart
    if re.fullmatch(r"(show|view|check|display)( me)? (my )?cart", lower):
        return {"intent": "VIEW_CART"}

    # Clear cart
    if re.fullmatch(r"(clear|empty|remove everything from) (my )?cart", lower):
        return {"intent": "CLEAR_CART"}

    # Menu by restaurant ID
    match = re.fullmatch(
        r"(show|get|open)( me)? (the )?menu (of |for )?(R\d+)",
        text,
        re.IGNORECASE,
    )
    if match:
        return {
            "intent": "GET_MENU",
            "restaurant_id": match.group(5).upper(),
        }

    # Context-dependent menu references
    if re.fullmatch(
        r"(show|get|open)( me)? (its|their|this|that) menu",
        lower,
    ):
        return {"intent": "LLM_REQUIRED"}

    # Menu by restaurant name
    match = re.fullmatch(
        r"(show|get|open)( me)? (the )?menu (of |for )?(.+)",
        text,
        re.IGNORECASE,
    )
    if match:
        return {
            "intent": "SEARCH_RESTAURANT_NAME",
            "name": match.group(5).strip(),
        }

    # Open restaurant menu directly
    match = re.fullmatch(
        r"(open|show|get)( me)? (.+?) menu",
        text,
        re.IGNORECASE,
    )
    if match:
        return {
            "intent": "SEARCH_RESTAURANT_NAME",
            "name": match.group(3).strip(),
        }

    # Add dish by ID
    match = re.fullmatch(
        r"(add|put)\s+(D\d+)(?:\s+(?:quantity\s+)?(\d+))?"
        r"(?:\s+to my cart)?",
        text,
        re.IGNORECASE,
    )
    if match:
        return {
            "intent": "ADD_TO_CART",
            "dish_id": match.group(2).upper(),
            "quantity": int(match.group(3) or 1),
        }

    # Add dish by ID with multiplier
    match = re.fullmatch(
        r"(add|put)\s+(D\d+)\s*(?:x|×)\s*(\d+)"
        r"(?:\s+to my cart)?",
        text,
        re.IGNORECASE,
    )
    if match:
        return {
            "intent": "ADD_TO_CART",
            "dish_id": match.group(2).upper(),
            "quantity": int(match.group(3)),
        }

    # Restaurant discovery: never an ordering request
    restaurant_request = re.search(
        r"\b(find|search|show|list|recommend|give me)\b.*\brestaurants?\b",
        lower,
    )

    if restaurant_request:
        city_match = re.search(
            rf"\b(?:in|at|of)\s+({CITIES})\b",
            text,
            re.IGNORECASE,
        )

        veg_only = bool(
            re.search(r"\b(vegetarian|veg only|pure veg)\b", lower)
        )

        result = {
            "intent": "SEARCH_RESTAURANTS",
            "browse_only": True,
        }

        if city_match:
            result["city"] = city_match.group(1)

        if veg_only:
            result["veg_only"] = True

        return result

    # Natural-language food ordering
    order_match = re.search(
        r"\b(?:order|get|want)\s+(\d+)\s+(.+)",
        text,
        re.IGNORECASE,
    )

    if order_match:
        return {
            "intent": "SEARCH_RESTAURANTS",
            "dish_query": re.sub(
                r"\s+for\s+the\s+office$",
                "",
                order_match.group(2).strip(),
                flags=re.IGNORECASE,
            ),
            "quantity": int(order_match.group(1)),
            "is_order_request": True,
        }

    # Structured restaurant search
    if lower.startswith(("find ", "search ", "show ", "recommend ")):
        city_match = re.search(
            rf"\b(?:in|at|of)\s+({CITIES})\b",
            text,
            re.IGNORECASE,
        )

        cuisine_match = re.search(
            r"\b(Chinese|Indian|Italian|Mexican|Thai|"
            r"Continental|South Indian|North Indian|"
            r"Biryani|Seafood|Coastal)\b",
            text,
            re.IGNORECASE,
        )

        rating_match = re.search(
            r"(?:rated|rating|above|over|at least)\s*"
            r"(?:above\s*)?([1-5](?:\.\d+)?)",
            text,
            re.IGNORECASE,
        )

        price_match = re.search(
            r"(?:under|below|less than|maximum|max)\s*₹?\s*(\d+)",
            text,
            re.IGNORECASE,
        )

        eta_match = re.search(
            r"(?:within|in|under|below)\s*(\d+)\s*"
            r"(?:minutes?|mins?)",
            lower,
        )

        veg_only = bool(
            re.search(r"\b(vegetarian|veg only|pure veg)\b", lower)
        )

        spicy = bool(re.search(r"\b(spicy|very spicy|hot)\b", lower))

        allergen_match = re.search(r"\bno\s+([a-z]+)", lower)

        if (
            city_match or cuisine_match or veg_only
            or rating_match or price_match or eta_match
            or spicy or allergen_match
        ):
            result = {
                "intent": "SEARCH_RESTAURANTS",
                "browse_only": True,
            }

            if city_match:
                result["city"] = city_match.group(1)
            if cuisine_match:
                result["cuisine"] = cuisine_match.group(1)
            if veg_only:
                result["veg_only"] = True
            if rating_match:
                result["min_rating"] = float(rating_match.group(1))
            if price_match:
                result["max_dish_price"] = float(price_match.group(1))
            if eta_match:
                result["max_delivery_eta_minutes"] = int(eta_match.group(1))
            if spicy:
                result["spicy"] = True
            if allergen_match:
                result["allergens"] = [allergen_match.group(1)]

            return result

        # Restaurant-name search
        name_match = re.fullmatch(
            rf"(?:find|search|show|recommend)\s+"
            rf"(?:restaurant\s+)?(.+?)"
            rf"(?:\s+in\s+({CITIES}))?",
            text,
            re.IGNORECASE,
        )

        if name_match:
            query = name_match.group(1).strip()

            if query.lower() not in {
                "something",
                "restaurants",
                "food",
                "a restaurant",
            }:
                result = {
                    "intent": "SEARCH_RESTAURANT_NAME",
                    "name": query,
                }

                if name_match.group(2):
                    result["city"] = name_match.group(2)

                return result

    return {"intent": "LLM_REQUIRED"}
