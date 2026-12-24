import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import require_role
from ..models import IndustrialMember, PanelMember, Student, Supervisor, User
from ..security import new_invite_token, now
from datetime import timedelta

log = logging.getLogger("fyp")
router = APIRouter(prefix="/coordinator", tags=["Coordinator"],
                   dependencies=[Depends(require_role("coordinator"))])


# ------------------------------------------------------------------ sign-up approval
def _pending_out(db: Session, u: User) -> schemas.PendingUserOut:
    details: dict = {}
    if u.role == "student":
        s = db.scalar(select(Student).where(Student.user_id == u.user_id))
        if s:
            details = {"reg_no": s.reg_no, "mobile": s.mobile, "batch": s.batch.batch_name}
    elif u.role == "industry":
        i = db.scalar(select(IndustrialMember).where(IndustrialMember.user_id == u.user_id))
        if i:
            details = {"company": i.company_name, "designation": i.designation, "sector": i.sector,
                       "phone": i.contact_phone}
    return schemas.PendingUserOut(user_id=u.user_id, full_name=u.full_name, email=u.email, role=u.role,
                                  account_status=u.account_status, details=details)


@router.get("/pending-users", response_model=list[schemas.PendingUserOut],
            summary="Students and industry partners waiting for approval")
def pending_users(db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.account_status == "pending",
                                         User.role.in_(["student", "industry"])).order_by(User.user_id))
    return [_pending_out(db, u) for u in rows]


def _decide(db: Session, user_id: int, new_status: str) -> User:
    u = db.get(User, user_id)
    if not u or u.role not in ("student", "industry"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such sign-up request")
    if u.account_status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request was already decided ({u.account_status})")
    u.account_status = new_status
    db.commit()
    return u


@router.post("/users/{user_id}/approve", response_model=schemas.MessageOut)
def approve(user_id: int, db: Session = Depends(get_db)):
    u = _decide(db, user_id, "active")
    return {"message": f"{u.full_name} approved. They can log in now."}


@router.post("/users/{user_id}/reject", response_model=schemas.MessageOut)
def reject(user_id: int, db: Session = Depends(get_db)):
    u = _decide(db, user_id, "rejected")
    return {"message": f"{u.full_name} rejected."}


# ------------------------------------------------------------------ staff accounts and invites
def _invite_link(user: User) -> schemas.InviteCreated:
    token, token_hash = new_invite_token()
    expires = now() + timedelta(days=config.INVITE_DAYS)
    user.invite_token_hash = token_hash
    user.invite_expires_on = expires
    user.invite_status = "pending"
    url = f"{config.FRONTEND_URL}/accept-invite?token={token}"
    log.warning("INVITE LINK for %s: %s", user.email, url)       # no email server yet
    return schemas.InviteCreated(user_id=user.user_id, email=user.email, invite_url=url,
                                 expires_on=expires.isoformat(sep=" ", timespec="minutes"))


@router.post("/staff", response_model=schemas.InviteCreated, status_code=201,
             summary="Create a supervisor or panel member and get their invite link")
def create_staff(data: schemas.StaffCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User.user_id).where(User.email == data.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    try:
        user = User(full_name=data.full_name.strip(), email=data.email, role=data.role,
                    password_hash=None, account_status="invited")
        db.add(user)
        db.flush()
        sup_id = None
        if data.role == "supervisor":
            sup = Supervisor(user_id=user.user_id, designation=data.designation.strip(),
                             department=data.department.strip())
            db.add(sup)
            db.flush()
            sup_id = sup.supervisor_id
        if data.role == "panel_member" or data.also_panel_member:
            db.add(PanelMember(user_id=user.user_id, supervisor_id=sup_id,
                               designation=data.designation.strip(), department=data.department.strip()))
        out = _invite_link(user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    return out


@router.get("/staff", response_model=list[schemas.StaffOut], summary="All supervisors and panel members")
def list_staff(db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.role.in_(["supervisor", "panel_member"])).order_by(User.user_id))
    return [schemas.StaffOut(user_id=u.user_id, full_name=u.full_name, email=u.email, role=u.role,
                             account_status=u.account_status, invite_status=u.invite_status,
                             invite_expires_on=u.invite_expires_on.isoformat(sep=" ", timespec="minutes")
                             if u.invite_expires_on else None) for u in rows]


@router.post("/staff/{user_id}/resend-invite", response_model=schemas.InviteCreated,
             summary="New invite link (old one stops working)")
def resend_invite(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or u.role not in ("supervisor", "panel_member"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such staff account")
    if u.account_status != "invited":
        raise HTTPException(status.HTTP_409_CONFLICT, "This person has already activated their account")
    out = _invite_link(u)
    db.commit()
    return out
