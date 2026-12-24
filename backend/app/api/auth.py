
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User, UserProfile
from app.core.security import (
    hash_password, verify_password, create_access_token
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    city: str
    diet: str
    allergens: list[str] = []
    address: str | None = None
    budget: float = 500


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/signup")
def signup(data: SignupRequest, db: Session = Depends(get_db)):
    if data.diet not in {"veg", "jain", "eggetarian", "nonveg"}:
        raise HTTPException(400, "Invalid diet")

    if data.budget <= 0:
        raise HTTPException(400, "Budget must be positive")

    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, "Email already registered")

    user = User(
        email=data.email,
        hashed_password=hash_password(data.password),
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        city=data.city,
        address=data.address,
        diet=data.diet,
        allergens=data.allergens,
        default_budget=data.budget,
    )

    db.add(profile)
    db.commit()

    return {
        "token": create_access_token(str(user.id)),
        "user_id": str(user.id),
    }


@router.post("/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()

    if not user or not user.hashed_password:
        raise HTTPException(401, "Invalid email or password")

    if not verify_password(data.password, user.hashed_password):
        raise HTTPException(401, "Invalid email or password")

    return {"token": create_access_token(str(user.id))}
