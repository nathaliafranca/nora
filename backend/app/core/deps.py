"""FastAPI dependencies shared by the routers: current user, role checks, services.

Authorization is always checked here, on the server. The frontend hiding a button is UX,
not security.
"""

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import get_db
from app.core.security import SESSION_COOKIE, read_session_token
from app.models import Role, User


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    user_id = read_session_token(token, settings.secret_key) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "HR access only")
    return user
