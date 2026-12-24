from sqlalchemy import String, Boolean, Numeric, Float, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id"), index=True
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    price: Mapped[float] = mapped_column(Numeric(10, 2))
    veg_type: Mapped[str] = mapped_column(String(20))
    jain_friendly: Mapped[bool] = mapped_column(Boolean)
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    rating: Mapped[float] = mapped_column(Float)
    prep_minutes: Mapped[int]
    spice_level: Mapped[int]