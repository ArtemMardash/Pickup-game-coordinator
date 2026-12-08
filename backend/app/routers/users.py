from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import Response
from sqlalchemy import select

from ..database import get_db
from ..deps import CurrentUser
from ..models.user import User
from ..schemas.user import PasswordChange, UserRead, UserUpdate
from ..security import hash_password, verify_password


router = APIRouter(prefix="/api/users", tags=["Users"])

DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/me", response_model=UserRead)
def read_current_user(current_user: CurrentUser) -> User:
    return current_user


@router.patch("/me", response_model=UserRead)
def update_current_user(
    payload: UserUpdate,
    current_user: CurrentUser,
    db: DatabaseSession,
) -> User:
    changes = payload.model_dump(exclude_unset=True)

    for field, value in changes.items():
        setattr(current_user, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()

        diagnostic = getattr(exc.orig, "diag", None)
        constraint_name = getattr(diagnostic, "constraint_name", None)

        if constraint_name == "uq_users_email_lower":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email is already in use",
            ) from exc
        if constraint_name == "uq_users_username_lower":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username is already in use",
            ) from exc
        raise

    db.refresh(current_user)
    return current_user

@router.post(
    "/me/password",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def change_password(
    payload: PasswordChange,
    current_user: CurrentUser,
    db: DatabaseSession,
) -> Response:
    # Serialize simultaneous password changes and read the latest hash.
    user = db.scalar(
        select(User)
        .where(User.id == current_user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if user is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(payload.current_password, user.password_hash):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Current password is incorrect",
        )

    user.password_hash = hash_password(payload.new_password)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)