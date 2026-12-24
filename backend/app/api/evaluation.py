
import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User, UserProfile
from app.core.security import create_access_token

router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


class EvalTokenRequest(BaseModel):
    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: float = 500


@router.post("/token")
def create_eval_token(
    request: EvalTokenRequest,
    db: Session = Depends(get_db),
):
    if request.diet not in {"veg", "jain", "eggetarian", "nonveg"}:
        raise HTTPException(400, "Invalid diet")

    if request.budget <= 0:
        raise HTTPException(400, "Budget must be positive")

    user = User()
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=request.diet,
        allergens=request.allergens,
        city=request.city,
        default_budget=request.budget,
    )

    db.add(profile)
    db.commit()

    return {"token": create_access_token(str(user.id))}
