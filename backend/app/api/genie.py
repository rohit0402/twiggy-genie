
import uuid
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from decimal import Decimal

from app.core.dependencies import get_current_user
from app.db.session import SessionLocal
from app.models import Cart, UserProfile, Restaurant, OrderConfirmation, PendingAction
from app.agent.agent import TwiggyAgent
from app.agent.nlu import understand_intent
from app.services.restaurant import get_menu, search_restaurants
from app.services.orders import place_order
from app.services.confirmation import preview_order

from app.services.cart import (
    add_to_cart,
    view_cart,
)
from app.services.restaurant import get_menu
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
                    "reply": "Please complete your dietary profile before searching restaurants.",
                    "tool_calls": [],
            }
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
                "reply": "Please complete your dietary profile before searching restaurants.",
                "tool_calls": [],
            }
        city = intent.get("city") or (
            profile.city if profile else None
        )

        if not city:
            return {
                "reply": "Which city should I search in?",
                "tool_calls": [],
            }

        restaurants = search_restaurants(
            db=db,
            city=city,
            profile=profile,
            cuisine=intent.get("cuisine"),
            veg_only=intent.get("veg_only", False),
            max_dish_price=intent.get("max_dish_price"),
            min_rating=intent.get("min_rating"),
        )

        return {
            "reply": {
                "restaurants": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "cuisine": r.cuisine,
                        "rating": r.rating,
                        "price_band": r.price_band,
                    }
                    for r in restaurants
                ],
                "count": len(restaurants),
            },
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

        restaurants = (
            db.query(Restaurant)
            .filter(
                Restaurant.name.ilike(f"%{intent['name']}%"),
                Restaurant.city.ilike(city),
                Restaurant.is_open.is_(True),
            )
            .all()
        )

        matches = []

        for restaurant in restaurants:
            menu = get_menu(db, restaurant.id, profile)
            if not profile:
                    return {
                    "reply": "Please complete your dietary profile before searching restaurants.",
                    "tool_calls": [],
                }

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
     
    return None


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

    intent = await understand_intent(data.message)

    lower = data.message.strip().lower()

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
                    ]),
                )
                .with_for_update()
                .first()
            )

            if pending:
                intent = {
                    "intent": (
                        "CONFIRM_PENDING" if approved
                        else "REJECT_PENDING"
                    )
                }
                result = direct_response(intent, db, user)

                return {
                    "conversation_id": data.conversation_id or str(uuid.uuid4()),
                    "reply": result["reply"],
                    "tool_calls": [],
                    "execution": "direct",
                }

            order_result = handle_order_confirmation(
                db, user.id, approved
            )

            if order_result is not None:
                return {
                    "conversation_id": data.conversation_id or str(uuid.uuid4()),
                    "reply": order_result,
                    "tool_calls": [],
                    "execution": "direct",
                }

            intent = {"intent": "LLM_REQUIRED"}

        except ValueError as exc:
            db.rollback()
            return {
                "conversation_id": data.conversation_id or str(uuid.uuid4()),
                "reply": str(exc),
                "tool_calls": [],
                "execution": "direct",
            }

        finally:
            db.close()

    if intent["intent"] != "LLM_REQUIRED":
        db = SessionLocal()

        try:
            result = direct_response(intent, db, user)

            if result is not None:
                return {
                    "conversation_id": data.conversation_id or str(uuid.uuid4()),
                    "reply": result["reply"],
                    "tool_calls": result["tool_calls"],
                    "execution": "direct",
                }

        except ValueError as exc:
            db.rollback()
            return {
                "conversation_id": data.conversation_id or str(uuid.uuid4()),
                "reply": str(exc),
                "tool_calls": [],
                "execution": "direct",
            }

        finally:
            db.close()
        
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
                    detail="Genie agent is temporarily unavailable."
                )

            sessions[session_key] = agent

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
                detail="Genie could not process your message."
            )
