"""Step 9b/9c: groups, invitations and supervisor requests.

No schema change: a pending invitation is a Group_membership row with status 'Invited'
(later 'Declined' or 'Withdrawn'); 'Active' and 'Left' are the original values.
Group status: Forming (fewer than 2 active members), Formed (2 to 4, no supervisor), Active (supervisor accepted).
"""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import require_role
from ..models import (Batch, FypGroup, GroupMembership, Registration, ResultRecord, Student, Supervisor,
                      SupervisorRequest, User)
from ..security import now
from .eligibility import has_active_group, is_approved, latest_record, student_of

student = APIRouter(prefix="/student", tags=["Student: group"], dependencies=[Depends(require_role("student"))])
supervisor = APIRouter(prefix="/supervisor", tags=["Supervisor: groups"], dependencies=[Depends(require_role("supervisor"))])
coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: groups"], dependencies=[Depends(require_role("coordinator"))])

OPEN = ("Forming", "Formed")          # membership can still change


def fmt(d):
    return d.isoformat(sep=" ", timespec="minutes") if d else None


# ------------------------------------------------------------------ helpers
def _memberships(db: Session, group_id: int, st: str):
    return db.execute(
        select(GroupMembership, Student, User)
        .join(Registration, Registration.registration_id == GroupMembership.registration_id)
        .join(ResultRecord, ResultRecord.result_id == Registration.result_id)
        .join(Student, Student.student_id == ResultRecord.student_id)
        .join(User, User.user_id == Student.user_id)
        .where(GroupMembership.group_id == group_id, GroupMembership.status == st)
        .order_by(GroupMembership.membership_id)).all()


def _members(db: Session, group_id: int, st: str) -> list[schemas.MemberOut]:
    return [schemas.MemberOut(membership_id=m.membership_id, student_id=s.student_id, full_name=u.full_name,
                              reg_no=s.reg_no, status=m.status) for m, s, u in _memberships(db, group_id, st)]


def _names(db: Session, group_id: int) -> list[str]:
    return [u.full_name for _, _, u in _memberships(db, group_id, "Active")]


def _my_active(db: Session, student_id: int):
    """(membership, group) for the student's Active membership, or None."""
    return db.execute(
        select(GroupMembership, FypGroup)
        .join(FypGroup, FypGroup.group_id == GroupMembership.group_id)
        .join(Registration, Registration.registration_id == GroupMembership.registration_id)
        .join(ResultRecord, ResultRecord.result_id == Registration.result_id)
        .where(ResultRecord.student_id == student_id, GroupMembership.status == "Active").limit(1)).first()


def _count(db: Session, group_id: int, st: str) -> int:
    return db.scalar(select(func.count()).select_from(GroupMembership)
                     .where(GroupMembership.group_id == group_id, GroupMembership.status == st)) or 0


def _sync_status(db: Session, g: FypGroup):
    if g.status in ("Active", "Completed"):
        return
    n = _count(db, g.group_id, "Active")
    if n >= config.MIN_GROUP:
        g.status = "Formed"
        g.formed_on = g.formed_on or now()
    else:
        g.status = "Forming"


def _short(name: str, batch_id: int) -> str:
    m = re.match(r"\s*([A-Za-z])\w*\s+(?:\d{2})?(\d{2})\b", name)
    return f"{m.group(1).upper()}{m.group(2)}" if m else f"B{batch_id}"


def _new_code(db: Session, batch: Batch) -> str:
    short = _short(batch.batch_name, batch.batch_id)
    n = (db.scalar(select(func.count()).select_from(FypGroup).where(FypGroup.batch_id == batch.batch_id)) or 0) + 1
    while db.scalar(select(FypGroup.group_id).where(FypGroup.group_code == f"FYP-{short}-{n:02d}")):
        n += 1
    return f"FYP-{short}-{n:02d}"


def _need_eligible(db: Session, s: Student) -> Registration:
    rec = latest_record(db, s.student_id)
    if not rec or not is_approved(rec[1]):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "You must be eligible first. Submit your credit hours under Eligibility and wait for the coordinator.")
    return rec[1]


def _group_of(db: Session, s: Student):
    row = _my_active(db, s.student_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "You are not in a group")
    return row


def _requests(db: Session, group_id: int) -> list[schemas.RequestOut]:
    rows = db.scalars(select(SupervisorRequest).where(SupervisorRequest.group_id == group_id).order_by(SupervisorRequest.request_id))
    return [schemas.RequestOut(request_id=r.request_id, supervisor_id=r.supervisor_id, supervisor_name=r.supervisor.user.full_name,
                               status=r.status, requested_on=fmt(r.requested_on), responded_on=fmt(r.responded_on)) for r in rows]


def _view(db: Session, g: FypGroup) -> schemas.GroupView:
    members = _members(db, g.group_id, "Active")
    invites = _members(db, g.group_id, "Invited")
    reqs = _requests(db, g.group_id)
    open_ = g.status in OPEN
    pending = any(r.status == "Pending" for r in reqs)
    can_invite = open_ and len(members) + len(invites) < config.MAX_GROUP
    can_request = open_ and len(members) >= config.MIN_GROUP and g.supervisor_id is None and not pending
    if g.status == "Active":
        hint = "Your group has a supervisor. Membership is locked; contact the coordinator for changes."
    elif len(members) < config.MIN_GROUP:
        hint = f"A group needs at least {config.MIN_GROUP} members. Invite classmates below."
    elif pending:
        hint = "Waiting for the supervisor to answer your request."
    else:
        hint = "Your group is formed. Choose a supervisor to send a request to."
    sup = None
    if g.supervisor:
        sup = schemas.SupervisorBrief(supervisor_id=g.supervisor.supervisor_id, full_name=g.supervisor.user.full_name,
                                      designation=g.supervisor.designation, department=g.supervisor.department)
    return schemas.GroupView(group_id=g.group_id, group_code=g.group_code, status=g.status, batch_name=g.batch.batch_name,
                             members=members, invites=invites, supervisor=sup, requests=reqs, min_members=config.MIN_GROUP,
                             max_members=config.MAX_GROUP, can_invite=can_invite, can_leave=open_, can_request_supervisor=can_request,
                             hint=hint)


def _open_group(db: Session, user: User):
    s = student_of(db, user)
    m, g = _group_of(db, s)
    return s, m, g


# ------------------------------------------------------------------ student: group
@student.get("/group", response_model=schemas.GroupView | None, summary="My group (null when I have none)")
def my_group(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = student_of(db, user)
    row = _my_active(db, s.student_id)
    return _view(db, row[1]) if row else None


@student.post("/group", response_model=schemas.GroupView, status_code=201)
def create_group(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = student_of(db, user)
    reg = _need_eligible(db, s)
    if _my_active(db, s.student_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "You are already in a group")
    g = FypGroup(batch_id=s.batch_id, group_code=_new_code(db, s.batch), status="Forming")
    db.add(g)
    db.flush()
    db.add(GroupMembership(registration_id=reg.registration_id, group_id=g.group_id, joined_on=now(), status="Active"))
    # open invitations elsewhere are no longer wanted
    for m, _, _ in db.execute(select(GroupMembership, Student, User).join(Registration, Registration.registration_id == GroupMembership.registration_id)
                              .join(ResultRecord, ResultRecord.result_id == Registration.result_id)
                              .join(Student, Student.student_id == ResultRecord.student_id).join(User, User.user_id == Student.user_id)
                              .where(Student.student_id == s.student_id, GroupMembership.status == "Invited")).all():
        m.status, m.left_on = "Declined", now()
    db.commit()
    db.refresh(g)
    return _view(db, g)


@student.get("/group/candidates", response_model=list[schemas.CandidateOut], summary="Classmates I can invite")
def candidates(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s, _, g = _open_group(db, user)
    invited = {st.student_id for _, st, _ in _memberships(db, g.group_id, "Invited")}
    out = []
    for st in db.scalars(select(Student).where(Student.batch_id == g.batch_id, Student.student_id != s.student_id).order_by(Student.reg_no)):
        rec = latest_record(db, st.student_id)
        if not rec or not is_approved(rec[1]) or st.student_id in invited or has_active_group(db, st.student_id):
            continue
        out.append(schemas.CandidateOut(student_id=st.student_id, full_name=st.user.full_name, reg_no=st.reg_no))
    return out


@student.post("/group/invite", response_model=schemas.GroupView)
def invite(data: schemas.InviteIn, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s, _, g = _open_group(db, user)
    if g.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Membership is locked because your group has a supervisor")
    if _count(db, g.group_id, "Active") + _count(db, g.group_id, "Invited") >= config.MAX_GROUP:
        raise HTTPException(status.HTTP_409_CONFLICT, f"A group can have at most {config.MAX_GROUP} members, including pending invitations")
    target = db.get(Student, data.student_id)
    if not target or target.batch_id != g.batch_id or target.student_id == s.student_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That student is not in your batch")
    rec = latest_record(db, target.student_id)
    if not rec or not is_approved(rec[1]):
        raise HTTPException(status.HTTP_409_CONFLICT, "That student is not eligible yet")
    if has_active_group(db, target.student_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "That student is already in a group")
    if any(st.student_id == target.student_id for _, st, _ in _memberships(db, g.group_id, "Invited")):
        raise HTTPException(status.HTTP_409_CONFLICT, "That student is already invited")
    db.add(GroupMembership(registration_id=rec[1].registration_id, group_id=g.group_id, joined_on=now(), status="Invited"))
    db.commit()
    return _view(db, g)


@student.delete("/group/invites/{membership_id}", response_model=schemas.GroupView, summary="Cancel a pending invitation")
def cancel_invite(membership_id: int, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    _, _, g = _open_group(db, user)
    m = db.get(GroupMembership, membership_id)
    if not m or m.group_id != g.group_id or m.status != "Invited":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    m.status, m.left_on = "Withdrawn", now()
    db.commit()
    return _view(db, g)


@student.post("/group/leave", response_model=schemas.MessageOut, summary="Leave my group (the last member deletes it)")
def leave(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s, m, g = _open_group(db, user)
    if g.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your group already has a supervisor. Ask the coordinator to change membership.")
    if _count(db, g.group_id, "Active") == 1:
        for r in db.scalars(select(SupervisorRequest).where(SupervisorRequest.group_id == g.group_id)):
            db.delete(r)
        for row in db.scalars(select(GroupMembership).where(GroupMembership.group_id == g.group_id)):
            db.delete(row)
        db.delete(g)
        db.commit()
        return {"message": "You were the last member, so the group was deleted."}
    m.status, m.left_on = "Left", now()
    db.flush()
    _sync_status(db, g)
    db.commit()
    return {"message": "You left the group."}


# ------------------------------------------------------------------ student: invitations
@student.get("/invitations", response_model=list[schemas.InvitationOut])
def my_invitations(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = student_of(db, user)
    rows = db.execute(
        select(GroupMembership, FypGroup)
        .join(FypGroup, FypGroup.group_id == GroupMembership.group_id)
        .join(Registration, Registration.registration_id == GroupMembership.registration_id)
        .join(ResultRecord, ResultRecord.result_id == Registration.result_id)
        .where(ResultRecord.student_id == s.student_id, GroupMembership.status == "Invited")
        .order_by(GroupMembership.membership_id)).all()
    return [schemas.InvitationOut(membership_id=m.membership_id, group_code=g.group_code, batch_name=g.batch.batch_name,
                                  members=_names(db, g.group_id), invited_on=fmt(m.joined_on)) for m, g in rows]


def _my_invite(db: Session, s: Student, membership_id: int) -> GroupMembership:
    m = db.get(GroupMembership, membership_id)
    if not m or m.status != "Invited" or m.registration.result.student_id != s.student_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    return m


@student.post("/invitations/{membership_id}/accept", response_model=schemas.GroupView)
def accept(membership_id: int, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = student_of(db, user)
    m = _my_invite(db, s, membership_id)
    g = m.group
    if _my_active(db, s.student_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "You are already in a group. Leave it first.")
    _need_eligible(db, s)
    if g.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "That group is no longer open")
    if _count(db, g.group_id, "Active") >= config.MAX_GROUP:
        raise HTTPException(status.HTTP_409_CONFLICT, "That group is already full")
    m.status, m.joined_on, m.left_on = "Active", now(), None
    for other, _, _ in db.execute(select(GroupMembership, Student, User).join(Registration, Registration.registration_id == GroupMembership.registration_id)
                                  .join(ResultRecord, ResultRecord.result_id == Registration.result_id)
                                  .join(Student, Student.student_id == ResultRecord.student_id).join(User, User.user_id == Student.user_id)
                                  .where(Student.student_id == s.student_id, GroupMembership.status == "Invited",
                                         GroupMembership.membership_id != membership_id)).all():
        other.status, other.left_on = "Declined", now()
    db.flush()
    _sync_status(db, g)
    db.commit()
    return _view(db, g)


@student.post("/invitations/{membership_id}/decline", response_model=schemas.MessageOut)
def decline(membership_id: int, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = student_of(db, user)
    m = _my_invite(db, s, membership_id)
    m.status, m.left_on = "Declined", now()
    db.commit()
    return {"message": "Invitation declined."}


# ------------------------------------------------------------------ student: supervisor request
@student.get("/supervisors", response_model=list[schemas.SupervisorListItem])
def supervisors(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    out = []
    for sp in db.scalars(select(Supervisor).order_by(Supervisor.supervisor_id)):
        if sp.user.account_status != "active":
            continue
        n = db.scalar(select(func.count()).select_from(FypGroup).where(FypGroup.supervisor_id == sp.supervisor_id)) or 0
        out.append(schemas.SupervisorListItem(supervisor_id=sp.supervisor_id, full_name=sp.user.full_name,
                                              designation=sp.designation, department=sp.department, groups=n))
    return out


@student.post("/group/supervisor-requests", response_model=schemas.GroupView, status_code=201)
def request_supervisor(data: schemas.SupervisorRequestIn, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    _, _, g = _open_group(db, user)
    if g.supervisor_id is not None or g.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your group already has a supervisor")
    if _count(db, g.group_id, "Active") < config.MIN_GROUP:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Your group needs at least {config.MIN_GROUP} members before asking a supervisor")
    sp = db.get(Supervisor, data.supervisor_id)
    if not sp or sp.user.account_status != "active":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supervisor not found")
    existing = db.scalars(select(SupervisorRequest).where(SupervisorRequest.group_id == g.group_id)).all()
    if any(r.status == "Pending" for r in existing):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a pending request. Wait for the answer or cancel it first.")
    if any(r.supervisor_id == sp.supervisor_id for r in existing):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already sent a request to this supervisor")
    db.add(SupervisorRequest(group_id=g.group_id, supervisor_id=sp.supervisor_id, status="Pending", requested_on=now()))
    db.commit()
    return _view(db, g)


@student.delete("/group/supervisor-requests/{request_id}", response_model=schemas.GroupView, summary="Cancel a pending request")
def cancel_request(request_id: int, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    _, _, g = _open_group(db, user)
    r = db.get(SupervisorRequest, request_id)
    if not r or r.group_id != g.group_id or r.status != "Pending":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending request not found")
    db.delete(r)
    db.commit()
    return _view(db, g)


# ------------------------------------------------------------------ supervisor
def _sup(db: Session, user: User) -> Supervisor:
    sp = db.scalar(select(Supervisor).where(Supervisor.user_id == user.user_id))
    if not sp:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No supervisor profile for this account")
    return sp


@supervisor.get("/requests", response_model=list[schemas.IncomingRequest], summary="Requests addressed to me (newest first)")
def incoming(user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    sp = _sup(db, user)
    rows = db.scalars(select(SupervisorRequest).where(SupervisorRequest.supervisor_id == sp.supervisor_id)
                      .order_by(SupervisorRequest.request_id.desc()))
    return [schemas.IncomingRequest(request_id=r.request_id, group_code=r.group.group_code, batch_name=r.group.batch.batch_name,
                                    status=r.status, requested_on=fmt(r.requested_on), responded_on=fmt(r.responded_on),
                                    members=_names(db, r.group_id)) for r in rows]


def _my_request(db: Session, user: User, request_id: int) -> SupervisorRequest:
    sp = _sup(db, user)
    r = db.get(SupervisorRequest, request_id)
    if not r or r.supervisor_id != sp.supervisor_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    if r.status != "Pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request was already answered ({r.status})")
    return r


@supervisor.post("/requests/{request_id}/accept", response_model=schemas.MessageOut)
def accept_request(request_id: int, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    r = _my_request(db, user, request_id)
    g = r.group
    if g.supervisor_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This group already has a supervisor")
    if _count(db, g.group_id, "Active") < config.MIN_GROUP:
        raise HTTPException(status.HTTP_409_CONFLICT, "This group now has fewer than 2 members, so it cannot be accepted")
    r.status, r.responded_on = "Accepted", now()
    g.supervisor_id, g.supervisor_assigned_on, g.status = r.supervisor_id, now(), "Active"
    g.formed_on = g.formed_on or now()
    db.commit()
    return {"message": f"You are now the supervisor of {g.group_code}."}


@supervisor.post("/requests/{request_id}/reject", response_model=schemas.MessageOut)
def reject_request(request_id: int, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    r = _my_request(db, user, request_id)
    r.status, r.responded_on = "Rejected", now()
    db.commit()
    return {"message": f"Request from {r.group.group_code} rejected."}


@supervisor.get("/groups", response_model=list[schemas.AssignedGroup], summary="Groups I supervise")
def my_groups(user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    sp = _sup(db, user)
    rows = db.scalars(select(FypGroup).where(FypGroup.supervisor_id == sp.supervisor_id).order_by(FypGroup.group_id))
    return [schemas.AssignedGroup(group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, status=g.status,
                                  title=g.title, members=_names(db, g.group_id)) for g in rows]


# ------------------------------------------------------------------ coordinator overview
@coordinator.get("/groups", response_model=list[schemas.GroupRow], summary="All groups")
def all_groups(db: Session = Depends(get_db)):
    out = []
    for g in db.scalars(select(FypGroup).order_by(FypGroup.batch_id, FypGroup.group_id)):
        out.append(schemas.GroupRow(
            group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, status=g.status,
            supervisor_id=g.supervisor_id, supervisor=g.supervisor.user.full_name if g.supervisor else None, members=_names(db, g.group_id),
            pending_invites=_count(db, g.group_id, "Invited"),
            pending_requests=db.scalar(select(func.count()).select_from(SupervisorRequest)
                                       .where(SupervisorRequest.group_id == g.group_id, SupervisorRequest.status == "Pending")) or 0))
    return out
