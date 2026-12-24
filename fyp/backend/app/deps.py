from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import decode_access_token

# tokenUrl makes the "Authorize" button on /docs work (it posts a form to /auth/token)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in or session expired",
                                 headers={"WWW-Authenticate": "Bearer"})
    payload = decode_access_token(token)
    if not payload:
        raise unauthorized
    user = db.get(User, int(payload["sub"]))
    if not user or user.account_status != "active":
        raise unauthorized
    return user


def require_role(*roles: str):
    """Use as: Depends(require_role('coordinator'))"""
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to do this")
        return user
    return checker
