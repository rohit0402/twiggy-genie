
import re


CITIES = (
    "Bengaluru|Bangalore|Banglore|Mumbai|Bombay|"
    "Delhi|Hyderabad|Hderabad|Chennai|Pune"
)


def route_intent(message: str):
    text = message.strip()
    lower = text.lower()

    if re.fullmatch(r"(show|view|check|display)( me)? (my )?cart", lower):
        return {"intent": "VIEW_CART"}

    if re.fullmatch(r"(clear|empty|remove everything from) (my )?cart", lower):
        return {"intent": "CLEAR_CART"}

    match = re.fullmatch(
        r"(show|get|open)( me)? (the )?menu (of |for )?(R\d+)",
        text, re.IGNORECASE,
    )
    if match:
        return {"intent": "GET_MENU", "restaurant_id": match.group(5).upper()}

    match = re.fullmatch(
        r"(add|put)\s+(D\d+)(?:\s+(?:quantity\s+)?(\d+))?"
        r"(?:\s+to my cart)?",
        text, re.IGNORECASE,
    )
    if match:
        return {
            "intent": "ADD_TO_CART",
            "dish_id": match.group(2).upper(),
            "quantity": int(match.group(3) or 1),
        }

    match = re.fullmatch(
        r"(add|put)\s+(D\d+)\s*(?:x|×)\s*(\d+)"
        r"(?:\s+to my cart)?",
        text, re.IGNORECASE,
    )
    if match:
        return {
            "intent": "ADD_TO_CART",
            "dish_id": match.group(2).upper(),
            "quantity": int(match.group(3)),
        }


    # Structured restaurant search
    if lower.startswith(("find ", "search ", "show ", "recommend ")):
        city_match = re.search(
            rf"\b(?:in|at)\s+({CITIES})\b",
            text, re.IGNORECASE,
        )

        cuisine_match = re.search(
            r"\b(Chinese|Indian|Italian|Mexican|Thai|"
            r"Continental|South Indian|North Indian|"
            r"Biryani|Seafood|Coastal)\b",
            text, re.IGNORECASE,
        )

        rating_match = re.search(
            r"(?:rated|rating|above|over|at least)\s*(?:above\s*)?([1-5](?:\.\d+)?)",
            text,
            re.IGNORECASE,
        )

        price_match = re.search(
            r"(?:under|below|less than|maximum|max)\s*₹?\s*(\d+)",
            text, re.IGNORECASE,
        )

        veg_only = bool(
            re.search(r"\b(vegetarian|veg only|pure veg)\b", lower)
        )

        if city_match or cuisine_match or veg_only or rating_match or price_match:
            result = {"intent": "SEARCH_RESTAURANTS"}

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

            return result

        # Restaurant-name search: preserve the name for database matching.
        name_match = re.fullmatch(
            rf"(?:find|search|show|recommend)\s+"
            rf"(?:restaurant\s+)?(.+?)"
            rf"(?:\s+in\s+({CITIES}))?",
            text,
            re.IGNORECASE,
        )

        if name_match:
            query = name_match.group(1).strip()

            if (
                query
                and query.lower() not in {
                    "something", "restaurants", "food", "a restaurant"
                }
                and not re.search(
                    r"\b(something|spicy|under|below|budget|cheap|food)\b",
                    query,
                    re.IGNORECASE,
                )
            ):
                result = {
                    "intent": "SEARCH_RESTAURANT_NAME",
                    "name": query,
                }
                if name_match.group(2):
                    result["city"] = name_match.group(2)
                return result

    return {"intent": "LLM_REQUIRED"}
