
from decimal import Decimal
import unittest
from datetime import datetime, timedelta, timezone

from app.db.session import SessionLocal
from app.models import (
    User, UserProfile, Restaurant, Dish, Cart, CartItem,
    Order, OrderItem, OrderConfirmation, PendingAction,
)
from app.services.safety import check_dish_safety
from app.services.cart import add_to_cart, view_cart
from app.services.confirmation import preview_order
from app.services.orders import place_order
from app.services.tracking import track_order
from app.services.cancellation import cancel_order


class BackendTests(unittest.TestCase):

    def setUp(self):
        self.db = SessionLocal()

        restaurant = (
            self.db.query(Restaurant)
            .filter(Restaurant.is_open.is_(True))
            .first()
        )

        if not restaurant:
            self.db.close()
            self.fail("No open restaurant found in database")

        self.user = User()
        self.db.add(self.user)
        self.db.flush()

        self.profile = UserProfile(
            user_id=self.user.id,
            city=restaurant.city,
            diet="veg",
            allergens=[],
            default_budget=500,
        )
        self.db.add(self.profile)
        self.db.commit()

        self.user_id = self.user.id

    
    def tearDown(self):
        try:
            self.db.rollback()

            # Delete dependent records first.
            cart_ids = [
                row[0]
                for row in self.db.query(Cart.id)
                .filter(Cart.user_id == self.user_id)
                .all()
            ]

            order_ids = [
                row[0]
                for row in self.db.query(Order.id)
                .filter(Order.user_id == self.user_id)
                .all()
            ]

            if order_ids:
                self.db.query(OrderItem).filter(
                    OrderItem.order_id.in_(order_ids)
                ).delete(synchronize_session=False)

            if cart_ids:
                self.db.query(CartItem).filter(
                    CartItem.cart_id.in_(cart_ids)
                ).delete(synchronize_session=False)

            self.db.query(OrderConfirmation).filter(
                OrderConfirmation.user_id == self.user_id
            ).delete(synchronize_session=False)

            self.db.query(PendingAction).filter(
                PendingAction.user_id == self.user_id
            ).delete(synchronize_session=False)

            self.db.query(Order).filter(
                Order.user_id == self.user_id
            ).delete(synchronize_session=False)

            self.db.query(Cart).filter(
                Cart.user_id == self.user_id
            ).delete(synchronize_session=False)

            self.db.query(UserProfile).filter(
                UserProfile.user_id == self.user_id
            ).delete(synchronize_session=False)

            self.db.query(User).filter(
                User.id == self.user_id
            ).delete(synchronize_session=False)

            self.db.commit()
            print("\n[CLEANUP] Temporary user data deleted.")

        except Exception as exc:
            self.db.rollback()
            print(f"\n[CLEANUP ERROR] {exc}")
            raise
        finally:
            self.db.close()


    def safe_dish(self):
        dishes = (
            self.db.query(Dish)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .filter(
                Restaurant.is_open.is_(True),
                Restaurant.city == self.profile.city,
                Dish.veg_type == "veg",
            )
            .all()
        )

        for dish in dishes:
            allowed, _ = check_dish_safety(dish, self.profile)
            if allowed:
                return dish

        self.fail("No safe vegetarian dish found")

    def test_01_vegetarian_safety(self):
        dish = (
            self.db.query(Dish)
            .filter(Dish.veg_type == "nonveg")
            .first()
        )

        if not dish:
            self.skipTest("No non-vegetarian dish found")

        allowed, reason = check_dish_safety(dish, self.profile)

        self.assertFalse(allowed)
        self.assertTrue(reason)

    def test_02_add_and_view_cart(self):
        dish = self.safe_dish()

        add_to_cart(
            self.db, self.user_id, self.profile, dish.id, 1
        )

        cart = view_cart(self.db, self.user_id)

        self.assertEqual(len(cart["items"]), 1)
        self.assertEqual(cart["items"][0]["dish_id"], dish.id)

    def test_03_quantity_limit(self):
        dish = self.safe_dish()

        with self.assertRaises(ValueError):
            add_to_cart(
                self.db, self.user_id, self.profile, dish.id, 21
            )

    def test_04_cart_rejects_another_restaurant(self):
        first_dish = self.safe_dish()

        add_to_cart(
            self.db, self.user_id, self.profile, first_dish.id, 1
        )

        other_dish = (
            self.db.query(Dish)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .filter(
                Restaurant.is_open.is_(True),
                Restaurant.city == self.profile.city,
                Restaurant.id != first_dish.restaurant_id,
                Dish.veg_type == "veg",
            )
            .first()
        )

        if not other_dish:
            self.skipTest("No second open restaurant with a veg dish")

        with self.assertRaisesRegex(
            ValueError, "One cart can contain dishes"
        ):
            add_to_cart(
                self.db, self.user_id, self.profile,
                other_dish.id, 1
            )

    def test_05_closed_restaurant_rejects_order(self):
        restaurant = (
            self.db.query(Restaurant)
            .filter(Restaurant.is_open.is_(False))
            .first()
        )

        if not restaurant:
            self.skipTest("No closed restaurant found")

        dish = (
            self.db.query(Dish)
            .filter(Dish.restaurant_id == restaurant.id)
            .first()
        )

        if not dish:
            self.skipTest("Closed restaurant has no dishes")

        with self.assertRaisesRegex(ValueError, "closed"):
            add_to_cart(
                self.db, self.user_id, self.profile, dish.id, 1
            )

    def test_06_preview_order(self):
        dish = self.safe_dish()

        add_to_cart(
            self.db, self.user_id, self.profile, dish.id, 1
        )

        result = preview_order(self.db, self.user_id)

        self.assertIn("confirmation_id", result)
        self.assertGreater(Decimal(result["total"]), Decimal("0"))
        self.assertFalse(
            result["requires_high_value_acknowledgement"]
        )

    def test_07_expired_confirmation_rejected(self):
        dish = self.safe_dish()

        add_to_cart(
            self.db, self.user_id, self.profile, dish.id, 1
        )

        preview = preview_order(self.db, self.user_id)

        confirmation = self.db.query(OrderConfirmation).filter(
            OrderConfirmation.id == preview["confirmation_id"]
        ).first()

        confirmation.expires_at = (
            datetime.now(timezone.utc) - timedelta(minutes=1)
        )
        self.db.commit()

        with self.assertRaises(ValueError):
            place_order(
                self.db,
                self.user_id,
                confirmation.id,
            )

    def test_08_place_and_track_order(self):
        dish = self.safe_dish()

        add_to_cart(
            self.db, self.user_id, self.profile, dish.id, 1
        )

        preview = preview_order(self.db, self.user_id)

        result = place_order(
            self.db,
            self.user_id,
            preview["confirmation_id"],
        )

        self.assertEqual(result["status"], "PLACED")

        tracked = track_order(
            self.db, self.user_id, result["order_id"]
        )

        self.assertEqual(tracked["status"], "PLACED")

    def test_09_cancel_order(self):
        dish = self.safe_dish()

        add_to_cart(
            self.db, self.user_id, self.profile, dish.id, 1
        )

        preview = preview_order(self.db, self.user_id)

        result = place_order(
            self.db,
            self.user_id,
            preview["confirmation_id"],
        )

        cancelled = cancel_order(
            self.db, self.user_id, result["order_id"]
        )

        self.assertEqual(cancelled["status"], "CANCELLED")

    def test_10_cannot_cancel_preparing_order(self):
        dish = self.safe_dish()

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)
        preview = preview_order(self.db, self.user_id)

        result = place_order(
            self.db, self.user_id, preview["confirmation_id"]
        )

        order = self.db.query(Order).filter(
            Order.id == result["order_id"]
        ).first()

        order.created_at = datetime.now(timezone.utc) - timedelta(minutes=4)
        self.db.commit()

        with self.assertRaises(ValueError):
            cancel_order(self.db, self.user_id, result["order_id"])

    

    def test_11_high_value_requires_acknowledgement(self):
        dishes = (
            self.db.query(Dish)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .filter(
                Restaurant.is_open.is_(True),
                Restaurant.city == self.profile.city,
                Dish.veg_type == "veg",
                Dish.price > Decimal("100"),
            )
            .all()
        )

        dish = next(
            (
                d for d in dishes
                if check_dish_safety(d, self.profile)[0]
            ),
            None,
        )

        if not dish:
            self.skipTest("No suitable dish priced above ₹100")

        add_to_cart(
            self.db, self.user_id, self.profile, dish.id, 20
        )

        preview = preview_order(self.db, self.user_id)

        if not preview["requires_high_value_acknowledgement"]:
            self.skipTest("Test cart did not exceed ₹2,000")

        with self.assertRaises(ValueError):
            place_order(
                self.db,
                self.user_id,
                preview["confirmation_id"],
                high_value_acknowledged=False,
            )

        result = place_order(
            self.db,
            self.user_id,
            preview["confirmation_id"],
            high_value_acknowledged=True,
        )

        self.assertEqual(result["status"], "PLACED")

    def test_12_user_cannot_track_another_users_order(self):
        dish = self.safe_dish()

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)
        preview = preview_order(self.db, self.user_id)

        result = place_order(
            self.db, self.user_id, preview["confirmation_id"]
        )

        another_user_id = User().id

        with self.assertRaisesRegex(ValueError, "Order not found"):
            track_order(
                self.db, another_user_id, result["order_id"]
            )

    def test_13_user_cannot_cancel_another_users_order(self):
        dish = self.safe_dish()

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)
        preview = preview_order(self.db, self.user_id)

        result = place_order(
            self.db, self.user_id, preview["confirmation_id"]
        )

        another_user_id = User().id

        with self.assertRaisesRegex(ValueError, "Order not found"):
            cancel_order(
                self.db, another_user_id, result["order_id"]
            )

        # Verify the actual order remains unchanged.
        order = self.db.query(Order).filter(
            Order.id == result["order_id"]
        ).first()

        self.assertEqual(order.status, "PLACED")

    def test_14_allergen_restriction(self):
        self.profile.allergens = ["peanut"]
        self.db.commit()

        dish = (
            self.db.query(Dish)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .filter(
                Restaurant.is_open.is_(True),
                Dish.allergens.isnot(None),
            )
            .all()
        )

        unsafe_dish = next(
            (
                d for d in dish
                if check_dish_safety(d, self.profile)[0] is False
                and "peanut" in str(d.allergens).lower()
            ),
            None,
        )

        if not unsafe_dish:
            self.skipTest("No peanut-containing dish found")

        with self.assertRaises(ValueError):
            add_to_cart(
                self.db,
                self.user_id,
                self.profile,
                unsafe_dish.id,
                1,
            )

    def test_15_preview_rechecks_allergens(self):
        dish = self.safe_dish()

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)

        # Change profile after adding the dish.
        self.profile.allergens = ["peanut"]
        self.db.commit()

        dish.allergens = ["peanut"]
        self.db.commit()

        with self.assertRaises(ValueError):
            preview_order(self.db, self.user_id)

    def test_16_place_order_rechecks_allergens(self):
        dishes = (
            self.db.query(Dish)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .filter(
                Restaurant.is_open.is_(True),
                Restaurant.city == self.profile.city,
                Dish.veg_type == "veg",
            )
            .all()
        )

        dish = next(
            (
                d for d in dishes
                if check_dish_safety(d, self.profile)[0]
                and "peanut" in str(d.allergens).lower()
            ),
            None,
        )

        if not dish:
            self.skipTest("No suitable peanut-containing vegetarian dish")

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)
        preview = preview_order(self.db, self.user_id)

        # Change the user's restrictions after preview.
        self.profile.allergens = ["peanut"]
        self.db.commit()

        with self.assertRaises(ValueError):
            place_order(
                self.db,
                self.user_id,
                preview["confirmation_id"],
            )

    def test_17_cart_change_invalidates_confirmation(self):
        dish = self.safe_dish()

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)
        preview = preview_order(self.db, self.user_id)

        # Modify cart after preview.
        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)

        with self.assertRaisesRegex(ValueError, "Cart has changed"):
            place_order(
                self.db,
                self.user_id,
                preview["confirmation_id"],
            )
    def test_18_confirmation_cannot_be_reused(self):
        dish = self.safe_dish()

        add_to_cart(self.db, self.user_id, self.profile, dish.id, 1)
        preview = preview_order(self.db, self.user_id)

        confirmation_id = preview["confirmation_id"]

        result = place_order(
            self.db, self.user_id, confirmation_id
        )

        self.assertEqual(result["status"], "PLACED")

        with self.assertRaisesRegex(ValueError, "already been used"):
            place_order(
                self.db, self.user_id, confirmation_id
            )
            
                        
if __name__ == "__main__":
    unittest.main(verbosity=2)
