
import uuid
import asyncio
import logging
import json
import copy
from app.services.restaurant import calculate_eta_minutes
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from decimal import Decimal
from difflib import SequenceMatcher
import re
from app.agent.intent_router import route_intent
from app.models import (
    Cart,
    UserProfile,
    Restaurant,
    Dish,
    OrderConfirmation,
    PendingAction,
)
from app.core.dependencies import get_current_user
from app.db.session import SessionLocal
from app.agent.agent import TwiggyAgent
from app.agent.nlu import understand_intent
from app.services.restaurant import get_menu, search_restaurants
from app.services.orders import place_order
from app.services.confirmation import preview_order

from app.services.cart import (
    add_to_cart,
    view_cart,
)
from app.services.pending_actions import (
    create_pending_action,
    resolve_pending_action,
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/genie", tags=["Genie"])

sessions = {}
session_locks = {}
sessions_lock = asyncio.Lock()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None

def confirm_order(db, user_id, high_value_acknowledged=False):
    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.consumed.is_(False),
        )
        .order_by(OrderConfirmation.expires_at.desc())
        .first()
    )

    if not confirmation:
        return "No pending order confirmation. Please preview your cart again."

    result = place_order(
        db=db,
        user_id=user_id,
        confirmation_id=confirmation.id,
        high_value_acknowledged=high_value_acknowledged,
    )

    return (
        f"Order placed successfully!\n"
        f"Order ID: {result['order_id']}\n"
        f"Status: {result['status']}\n"
        f"Total: ₹{result['total']}"
    )

def handle_order_confirmation(db, user_id, approved):
    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.consumed.is_(False),
            OrderConfirmation.expires_at > datetime.now(timezone.utc),
        )
        .order_by(OrderConfirmation.expires_at.desc())
        .with_for_update()
        .first()
    )

    if not confirmation:
        return None

    if not approved:
        confirmation.consumed = True
        db.commit()
        return "Order cancelled. Your cart remains unchanged."

    if confirmation.total > Decimal("2000"):
        if not confirmation.high_value_acknowledged:
            confirmation.high_value_acknowledged = True
            db.commit()
            return (
                f"Your order total is ₹{confirmation.total}. "
                "Please reply YES again to confirm this order."
            )

    result = place_order(
        db=db,
        user_id=user_id,
        confirmation_id=confirmation.id,
        high_value_acknowledged=confirmation.total > Decimal("2000"),
    )

    return (
        "Order placed successfully!\n"
        f"Order ID: {result['order_id']}\n"
        f"Status: {result['status']}\n"
        f"Total: ₹{result['total']}"
    )


def direct_response(intent, db, user):
    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user.id
    ).first()

    

    if intent["intent"] == "VIEW_CART":
        return {
            "reply": view_cart(db, user.id),
            "tool_calls": [],
        }

    if intent["intent"] == "CLEAR_CART":
        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        if not cart or not view_cart(db, user.id).get("items"):
            return {
                "reply": "Your cart is already empty.",
                "tool_calls": [],
            }

        create_pending_action(
            db,
            user.id,
            "CLEAR_CART",
            cart_version=cart.version,
        )

        return {
            "reply": "Are you sure you want to clear your cart? Reply yes or no.",
            "tool_calls": [],
        }

    if intent["intent"] == "GET_MENU":
        if not profile:
                return {
                    "reply": "Please complete your dietary profile before searching restaurants.",
                    "tool_calls": [],
            }
        result = get_menu(
            db,
            intent["restaurant_id"],
            profile,
        )

        restaurant = result["restaurant"]

        return {
            "reply": {
                "restaurant": {
                    "id": restaurant.id,
                    "name": restaurant.name,
                },
                "dishes": [
                    {
                        "id": dish.id,
                        "name": dish.name,
                        "price": str(dish.price),
                        "veg_type": dish.veg_type,
                        "allergens": dish.allergens,
                    }
                    for dish in result["dishes"]
                ],
                "excluded_dish_count": result["excluded_dish_count"],
            },
            "tool_calls": [],
        }

    if intent["intent"] == "PREVIEW_ORDER":
        if not profile:
            return {
                "reply": "Please complete your dietary profile first.",
                "tool_calls": [],
            }

        preview = preview_order(db, user.id)
        cart = view_cart(db, user.id)

        return {
            "reply": {
                "message": "Please review your order. Reply YES to confirm or NO to cancel.",
                "cart": cart,
                "confirmation": preview,
            },
            "tool_calls": [],
        }

    if intent["intent"] == "ADD_TO_CART":
        
        if not intent.get("dish_id") or not intent.get("quantity"):
            return None
        
        if not profile:
            return {
                "reply": "Please complete your dietary profile before ordering.",
                "tool_calls": [],
            }

        try:
            add_to_cart(
                db=db,
                user_id=user.id,
                profile=profile,
                dish_id=intent["dish_id"],
                quantity=intent["quantity"],
            )

            return {
                "reply": view_cart(db, user.id),
                "tool_calls": [],
            }

        except ValueError as exc:
            if "One cart can contain dishes from only one restaurant" not in str(exc):
                return {
                    "reply": str(exc),
                    "tool_calls": [],
                }

            cart = db.query(Cart).filter(
                Cart.user_id == user.id
            ).first()

            create_pending_action(
                db,
                user.id,
                "REPLACE_CART_AND_ADD",
                payload={
                    "dish_id": intent["dish_id"],
                    "quantity": intent["quantity"],
                },
                cart_version=cart.version if cart else 0,
            )

            return {
                "reply": (
                    "Your cart contains dishes from another restaurant. "
                    "Would you like to clear it and add this dish instead? "
                    "Reply yes or no."
                ),
                "tool_calls": [],
            }

    if intent["intent"] in {"CONFIRM_PENDING", "REJECT_PENDING"}:
        result = resolve_pending_action(
            db,
            user.id,
            approved=intent["intent"] == "CONFIRM_PENDING",
        )

        return {
            "reply": result["message"],
            "tool_calls": [],
        }


    if intent["intent"] == "SEARCH_RESTAURANTS":
        if not profile:
            return {
                "reply": "Please complete your dietary profile first.",
                "tool_calls": [],
            }

        city = intent.get("city") or profile.city

        if not city:
            return {
                "reply": "Which city should I search in?",
                "tool_calls": [],
            }

        request_allergens = intent.get("allergens") or []

        search_profile = copy.copy(profile)
        search_profile.allergens = list(
            set(profile.allergens or []) | set(request_allergens)
        )

        # Search restaurants
        restaurants = search_restaurants(
            db=db,
            city=city,
            profile=search_profile,
            cuisine=intent.get("cuisine"),
            veg_only=intent.get("veg_only", False),
            max_dish_price=intent.get("max_dish_price"),
            min_rating=intent.get("min_rating"),
            max_delivery_eta_minutes=intent.get("max_delivery_eta_minutes"),
            spicy=intent.get("spicy", False),
        )

        # Browsing must NEVER add dishes to the cart.
        # Only an explicit ordering request can continue below.
        is_order_request = intent.get("is_order_request", False)

        if not is_order_request:
            restaurant_results = [
                {
                    "id": restaurant.id,
                    "name": restaurant.name,
                    "city": restaurant.city,
                    "cuisine": restaurant.cuisine,
                    "rating": restaurant.rating,
                }
                for restaurant in restaurants
            ]

            return {
                "reply": {
                    "restaurants": restaurant_results,
                    "count": len(restaurant_results),
                    "message": (
                        f"Found {len(restaurant_results)} restaurants in {city}."
                        if restaurant_results
                        else f"No matching restaurants found in {city}."
                    ),
                },
                "tool_calls": [],
            }

        # From here onward, only explicit order requests are handled.
        dish_query = intent.get("dish_query", "").lower().strip()

        selected = None

        for restaurant in restaurants:
            menu = get_menu(db, restaurant.id, search_profile)

            for dish in menu["dishes"]:
                if dish_query and dish_query not in dish.name.lower():
                    continue

                if (
                    intent.get("max_dish_price") is not None
                    and float(dish.price) > intent["max_dish_price"]
                ):
                    continue

                if intent.get("spicy") and (
                    dish.spice_level is None or dish.spice_level < 3
                ):
                    continue

                eta = None
                max_eta = intent.get("max_delivery_eta_minutes")

                if max_eta is not None:
                    eta = calculate_eta_minutes(
                        restaurant,
                        search_profile,
                        dish.prep_minutes,
                    )
                    if eta is None or eta > max_eta:
                        continue

                selected = (restaurant, dish, eta)
                break

            if selected:
                break

        if not selected:
            if dish_query:
                available_cities = (
                    db.query(Restaurant.city)
                    .join(Dish, Dish.restaurant_id == Restaurant.id)
                    .filter(
                        Dish.name.ilike(f"%{dish_query}%"),
                        Restaurant.is_open.is_(True),
                    )
                    .distinct()
                    .all()
                )

                cities = [row[0] for row in available_cities]

                if cities:
                    return {
                        "reply": (
                            f"{dish_query.title()} is not available in {city}. "
                            f"It is available in {', '.join(cities)}. "
                            "Would you like to search in one of these cities?"
                        ),
                        "tool_calls": [],
                    }

            return {
                "reply": (
                    f"I couldn't find {dish_query or 'a matching dish'} in {city}. "
                    "Would you like to try another dish or city?"
                ),
                "tool_calls": [],
            }

        restaurant, dish, eta = selected

        # Update cart only for explicit order requests.
        try:
            cart = (
                db.query(Cart)
                .filter(Cart.user_id == user.id)
                .with_for_update()
                .first()
            )

            if not cart:
                cart = Cart(user_id=user.id)
                db.add(cart)
                db.flush()

            cart.request_allergens = list(
                set(cart.request_allergens or []) | set(request_allergens)
            )
            db.commit()

            add_to_cart(
                db=db,
                user_id=user.id,
                profile=profile,
                dish_id=dish.id,
                quantity=int(intent.get("quantity", 1)),
            )

            preview = preview_order(db, user.id)
            cart_view = view_cart(db, user.id)

            return {
                "reply": {
                    "message": (
                        f"I found {dish.name} at {restaurant.name}. "
                        f"Price: ₹{dish.price}. "
                        f"Estimated delivery: "
                        f"{eta if eta is not None else 'Not available'} minutes. "
                        "Your cart is ready. Please review the order "
                        "and reply YES to confirm or NO to cancel."
                    ),
                    "cart": cart_view,
                    "selected_dish": {
                        "id": dish.id,
                        "name": dish.name,
                        "price": float(dish.price),
                        "veg_type": dish.veg_type,
                        "jain_friendly": dish.jain_friendly,
                        "allergens": dish.allergens or [],
                    },
                    "confirmation": preview,
                },
                "tool_calls": [],
            }

        except ValueError as exc:
            db.rollback()
            return {
                "reply": str(exc),
                "tool_calls": [],
            }


    
    if intent["intent"] == "SEARCH_RESTAURANT_NAME":

        if not profile:
            return {
                "reply": "Please complete your dietary profile first.",
                "tool_calls": [],
            }

        city = intent.get("city") or profile.city

        if not city:
            return {
                "reply": "Which city should I search in?",
                "tool_calls": [],
            }

        requested_name = intent.get("name", "").strip()

        restaurants = (
            db.query(Restaurant)
            .filter(
                Restaurant.city.ilike(city),
                Restaurant.is_open.is_(True),
            )
            .all()
        )

        def normalize_name(name):
            return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()

        exact_matches = [
            restaurant for restaurant in restaurants
            if normalize_name(requested_name)
            in normalize_name(restaurant.name)
        ]

        candidates = exact_matches

        # If direct matching fails, check similar restaurant names.
        if not candidates:
            scored = []

            for restaurant in restaurants:
                score = SequenceMatcher(
                    None,
                    normalize_name(requested_name),
                    normalize_name(restaurant.name),
                ).ratio()

                if score >= 0.65:
                    scored.append((score, restaurant))

            scored.sort(key=lambda item: item[0], reverse=True)

            if scored:
                best_score = scored[0][0]

                close_matches = [
                    restaurant
                    for score, restaurant in scored
                    if score >= best_score - 0.08
                ]

                if len(close_matches) == 1 and best_score >= 0.65:
                    restaurant = close_matches[0]

                    pending = create_pending_action(
                        db=db,
                        user_id=user.id,
                        action_type="OPEN_RESTAURANT_MENU",
                        payload={"restaurant_id": restaurant.id},
                    )

                    return {
                        "reply": (
                            f"I couldn't find '{requested_name}' exactly. "
                            f"Did you mean '{restaurant.name}'? "
                            "Please reply yes or no."
                        ),
                        "tool_calls": [],
                    }

                names = [restaurant.name for restaurant in close_matches[:3]]

                return {
                    "reply": (
                        f"I couldn't identify '{requested_name}' confidently. "
                        f"Did you mean one of these: {', '.join(names)}? "
                        "Please tell me the exact restaurant name."
                    ),
                    "tool_calls": [],
                }

        matches = []

        for restaurant in candidates:
            menu = get_menu(db, restaurant.id, profile)

            if menu["dishes"]:
                matches.append({
                    "id": restaurant.id,
                    "name": restaurant.name,
                    "city": restaurant.city,
                    "cuisine": restaurant.cuisine,
                    "rating": restaurant.rating,
                })

        return {
            "reply": {
                "restaurants": matches,
                "count": len(matches),
            },
            "tool_calls": [],
        }



@router.post("/chat")
async def chat(
    data: ChatRequest,
    request: Request,
    user=Depends(get_current_user),
):
    authorization = request.headers.get("authorization", "")

    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")

    token = authorization.split(" ", 1)[1]

    conversation_id = data.conversation_id or str(uuid.uuid4())
    session_key = f"{user.id}:{conversation_id}"

    async with sessions_lock:
        if session_key not in session_locks:
            session_locks[session_key] = asyncio.Lock()

        lock = session_locks[session_key]

    async with lock:
        agent = sessions.get(session_key)

        if agent is None:
            agent = TwiggyAgent(token)

            try:
                await agent.start()
            except Exception:
                logger.exception("Failed to start Genie agent")
                raise HTTPException(
                    status_code=503,
                    detail="Genie agent is temporarily unavailable.",
                )

            sessions[session_key] = agent

        # Classify using previous conversation history.
        intent = route_intent(data.message)

        if intent["intent"] == "LLM_REQUIRED":
            intent = await understand_intent(
                data.message,
                agent.history,
            )

        lower = data.message.strip().lower()

        # Handle explicit confirmations.
        if lower in {
            "yes", "yes clear it", "confirm", "clear it",
            "yes place it", "yes, place it",
            "place the order", "confirm order", "confirm my order",
            "no", "don't clear it", "do not clear it", "keep my cart",
        }:
            approved = lower in {
                "yes", "yes clear it", "confirm", "clear it",
                "yes place it", "yes, place it",
                "place the order", "confirm order", "confirm my order",
            }

            db = SessionLocal()

            try:
                pending = (
                    db.query(PendingAction)
                    .filter(
                        PendingAction.user_id == user.id,
                        PendingAction.consumed.is_(False),
                        PendingAction.expires_at > datetime.now(timezone.utc),
                        PendingAction.action_type.in_([
                            "CLEAR_CART",
                            "REPLACE_CART_AND_ADD",
                            "OPEN_RESTAURANT_MENU",
                        ]),
                    )
                    .with_for_update()
                    .first()
                )

                if pending:
                    result = direct_response(
                        {
                            "intent": (
                                "CONFIRM_PENDING"
                                if approved
                                else "REJECT_PENDING"
                            )
                        },
                        db,
                        user,
                    )

                    reply = result["reply"]

                    agent.history.extend([
                        {"role": "user", "content": data.message},
                        {
                            "role": "assistant",
                            "content": json.dumps(reply, default=str),
                        },
                    ])

                    return {
                        "conversation_id": conversation_id,
                        "reply": reply,
                        "tool_calls": [],
                        "execution": "direct",
                    }

                order_result = handle_order_confirmation(
                    db, user.id, approved
                )

                if order_result is not None:
                    agent.history.extend([
                        {"role": "user", "content": data.message},
                        {
                            "role": "assistant",
                            "content": order_result,
                        },
                    ])

                    return {
                        "conversation_id": conversation_id,
                        "reply": order_result,
                        "tool_calls": [],
                        "execution": "direct",
                    }

                intent = {"intent": "LLM_REQUIRED"}

            except ValueError as exc:
                db.rollback()
                return {
                    "conversation_id": conversation_id,
                    "reply": str(exc),
                    "tool_calls": [],
                    "execution": "direct",
                }

            finally:
                db.close()

        # Handle deterministic requests.
        if intent["intent"] != "LLM_REQUIRED":
            db = SessionLocal()

            try:
                result = direct_response(intent, db, user)

                if result is not None:
                    reply = result["reply"]

                    # Save direct responses in shared conversation history.
                    agent.history.extend([
                        {
                            "role": "user",
                            "content": data.message,
                        },
                        {
                            "role": "assistant",
                            "content": json.dumps(
                                reply,
                                default=str,
                            ),
                        },
                    ])

                    return {
                        "conversation_id": conversation_id,
                        "reply": reply,
                        "tool_calls": result["tool_calls"],
                        "execution": "direct",
                    }

            except ValueError as exc:
                db.rollback()
                return {
                    "conversation_id": conversation_id,
                    "reply": str(exc),
                    "tool_calls": [],
                    "execution": "direct",
                }

            finally:
                db.close()

        # Use the existing LLM agent for contextual requests.
        try:
            result = await agent.chat(data.message)

            return {
                "conversation_id": conversation_id,
                "reply": result["reply"],
                "tool_calls": result["tool_calls"],
                "execution": "llm",
            }

        except Exception:
            logger.exception("Genie chat execution failed")
            raise HTTPException(
                status_code=500,
                detail="Genie could not process your message.",
            )

