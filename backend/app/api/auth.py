"""Login, logout and "who am I"."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.core.security import (
    DUMMY_HASH,
    SESSION_COOKIE,
    create_session_token,
    verify_password,
)
from app.models import User
from app.schemas import LoginIn, UserOut
from app.services import Services

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    services: Services = request.app.state.services
    client = request.client.host if request.client else "unknown"
    if not services.login_limiter.allow(client):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Aguarde.")

    email = body.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    # Always verify a hash, even for unknown e-mails, so timing does not reveal accounts.
    valid = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if not user or not valid or not user.is_active:
        # Same message for every failure: do not reveal which part was wrong.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos")

    settings = services.settings
    token = create_session_token(user.id, settings.secret_key, settings.session_hours)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,  # JavaScript cannot read it
        secure=settings.cookie_secure,  # only over HTTPS in production
        samesite="lax",  # not sent on cross-site POSTs (CSRF protection)
        path="/",
    )
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
