from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import LoginIn, TokenOut, UserOut
from ..security import client_key, create_token, current_user, login_limiter, verify_password

router = APIRouter(prefix="/auth", tags=["autenticación"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    login_limiter.check(client_key(request))
    user = db.scalars(select(User).where(User.email == body.email.strip().lower())).first()
    if user is None or not user.active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Credenciales incorrectas")
    return TokenOut(token=create_token(user.id), user=UserOut.model_validate(user), organization=user.organization.name)


@router.get("/me", response_model=TokenOut)
def me(user: User = Depends(current_user)):
    return TokenOut(token="", user=UserOut.model_validate(user), organization=user.organization.name)
