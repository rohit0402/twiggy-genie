import uuid
from sqlalchemy import ForeignKey, Numeric, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from sqlalchemy import JSON as SAJSON


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), unique=True, index=True
    )
    restaurant_id: Mapped[str | None] = mapped_column(
        ForeignKey("restaurants.id"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    request_allergens: Mapped[list] = mapped_column(
        SAJSON, default=list, nullable=False
    )



class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    cart_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("carts.id"), index=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))