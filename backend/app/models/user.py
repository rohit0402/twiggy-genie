import uuid
from sqlalchemy import String, Boolean, Numeric, JSON, ForeignKey, Float
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from sqlalchemy import ForeignKey


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )
    hashed_password: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
    ForeignKey("users.id"), unique=True, index=True
)
    city: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    diet: Mapped[str] = mapped_column(String(30))
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    default_budget: Mapped[float] = mapped_column(Numeric(10, 2), default=500)
    delivery_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    delivery_lng: Mapped[float | None] = mapped_column(Float, nullable=True)