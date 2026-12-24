from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..deps import current_user
from ..models import AuditLog, Batch, IndustrialMember, PanelMember, Student, User
from ..security import (create_access_token, hash_password, hash_token, now,
                        verify_password)

router = APIRouter(prefix="/auth", tags=["Auth"])

_DUMMY_HASH = hash_password("dummy-password-for-timing")


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if user.account_status == "pending":
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Your account is waiting for coordinator approval. Please try again later.")
    if user.account_status == "rejected":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your sign-up request was not approved.")
    if user.account_status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is not active.")
    return user


def _login(db: Session, email: str, password: str) -> schemas.TokenOut:
    user = _authenticate(db, email, password)
    db.add(AuditLog(user_id=user.user_id, action="login", logged_at=now()))
    db.commit()
    return schemas.TokenOut(access_token=create_access_token(user.user_id, user.role),
                            role=user.role, full_name=user.full_name)


@router.post("/login", response_model=schemas.TokenOut, summary="Log in (JSON, used by the React app)")
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    return _login(db, data.email, data.password)


@router.post("/token", response_model=schemas.TokenOut, include_in_schema=True,
             summary="Log in (form, used by the Authorize button on /docs)")
def login_form(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return _login(db, form.username, form.password)


@router.post("/logout", response_model=schemas.MessageOut)
def logout(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.add(AuditLog(user_id=user.user_id, action="logout", logged_at=now()))
    db.commit()
    return {"message": "Logged out. Delete the token on the client."}


@router.get("/me", response_model=schemas.MeOut)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    is_pm = db.scalar(select(PanelMember.panel_member_id).where(PanelMember.user_id == user.user_id)) is not None
    return schemas.MeOut(user_id=user.user_id, full_name=user.full_name, email=user.email,
                         role=user.role, is_panel_member=is_pm)


# ------------------------------------------------------------------ sign-up
def _ensure_email_free(db: Session, email: str):
    if db.scalar(select(User.user_id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")


SIGNUP_DONE = "Sign-up received. You can log in after the coordinator approves your account."


@router.post("/signup/student", response_model=schemas.MessageOut, status_code=201)
def signup_student(data: schemas.StudentSignup, db: Session = Depends(get_db)):
    _ensure_email_free(db, data.email)
    batch = db.get(Batch, data.batch_id)
    if not batch or batch.status not in ("Active", "Upcoming"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a batch that is open for registration")
    if db.scalar(select(Student.student_id).where(Student.reg_no == data.reg_no.strip())):
        raise HTTPException(status.HTTP_409_CONFLICT, "This registration number is already used")
    try:
        user = User(full_name=data.full_name.strip(), email=data.email, role="student",
                    password_hash=hash_password(data.password), account_status="pending")
        db.add(user)
        db.flush()
        db.add(Student(user_id=user.user_id, batch_id=batch.batch_id, reg_no=data.reg_no.strip(),
                       mobile=data.mobile.strip()))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email or registration number already exists")
    return {"message": SIGNUP_DONE}


@router.post("/signup/industry", response_model=schemas.MessageOut, status_code=201)
def signup_industry(data: schemas.IndustrySignup, db: Session = Depends(get_db)):
    _ensure_email_free(db, data.email)
    try:
        user = User(full_name=data.full_name.strip(), email=data.email, role="industry",
                    password_hash=hash_password(data.password), account_status="pending")
        db.add(user)
        db.flush()
        db.add(IndustrialMember(user_id=user.user_id, company_name=data.company_name.strip(),
                                designation=data.designation.strip(), sector=data.sector.strip(),
                                contact_phone=data.contact_phone.strip()))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    return {"message": SIGNUP_DONE}


# ------------------------------------------------------------------ staff invites
def _user_for_invite(db: Session, token: str) -> User:
    user = db.scalar(select(User).where(User.invite_token_hash == hash_token(token)))
    if not user or user.account_status != "invited":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This invite link is not valid")
    if user.invite_expires_on and user.invite_expires_on < now():
        user.invite_status = "expired"
        db.commit()
        raise HTTPException(status.HTTP_410_GONE, "This invite link has expired. Ask the coordinator for a new one.")
    return user


@router.get("/invite/{token}", response_model=schemas.InviteInfo, summary="Check an invite link")
def invite_info(token: str, db: Session = Depends(get_db)):
    user = _user_for_invite(db, token)
    return schemas.InviteInfo(full_name=user.full_name, email=user.email, role=user.role)


@router.post("/accept-invite", response_model=schemas.MessageOut, summary="Staff sets a password and activates the account")
def accept_invite(data: schemas.AcceptInvite, db: Session = Depends(get_db)):
    user = _user_for_invite(db, data.token)
    user.password_hash = hash_password(data.password)
    user.account_status = "active"
    user.invite_status = "accepted"
    user.invite_token_hash = None
    user.invite_expires_on = None
    db.commit()
    return {"message": "Password set. You can now log in."}
