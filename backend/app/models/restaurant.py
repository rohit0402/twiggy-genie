from sqlalchemy import String, Boolean, Numeric, Float
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(100), index=True)
    cuisine: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1000))
    rating: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    open_hours: Mapped[str] = mapped_column(String(30))
    price_band: Mapped[int] = mapped_column()