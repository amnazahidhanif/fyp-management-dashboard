"""Step 10: panels, group allocation, supervisor assignment, evaluation permission, panel member view."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import current_user, require_role
from ..models import (EvaluationPermission, FypGroup, GroupMembership, GroupPanel, Panel, PanelAssignment,
                      PanelMember, Supervisor, SupervisorRequest, User)
from ..security import now
from .groups import _count, _names
from .marking import _coordinator_id

coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: panels and allocation"],
                        dependencies=[Depends(require_role("coordinator"))])
panel_view = APIRouter(prefix="/panel", tags=["Panel member"])


# ------------------------------------------------------------------ helpers
def _panel(db: Session, panel_id: int) -> Panel:
    p = db.get(Panel, panel_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Panel not found")
    return p


def _has_evaluations(db: Session, panel_id: int) -> bool:
    return db.execute(text("SELECT 1 FROM Evaluation e JOIN Group_panel gp ON gp.group_panel_id = e.group_panel_id "
                           "WHERE gp.panel_id = :p LIMIT 1"), {"p": panel_id}).first() is not None


def _group_has_evaluation(db: Session, group_panel_id: int) -> bool:
    return db.execute(text("SELECT 1 FROM Evaluation WHERE group_panel_id = :g LIMIT 1"), {"g": group_panel_id}).first() is not None


def _member_name(m: PanelMember) -> str:
    return m.user.full_name


def _panel_out(db: Session, p: Panel) -> schemas.PanelOut:
    groups = []
    for gp in p.group_panels:
        g = gp.group
        groups.append(schemas.PanelGroupRef(
            group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name,
            supervisor=g.supervisor.user.full_name if g.supervisor else None, members=_names(db, g.group_id),
            can_remove=not _group_has_evaluation(db, gp.group_panel_id)))
    return schemas.PanelOut(
        panel_id=p.panel_id, panel_name=p.panel_name, panel_type=p.panel_type,
        eval_date=p.eval_date.isoformat() if p.eval_date else None,
        members=[schemas.PanelMemberRef(panel_member_id=a.panel_member_id, full_name=_member_name(a.member),
                                        is_supervisor=a.member.supervisor_id is not None) for a in p.assignments],
        groups=groups, has_evaluations=_has_evaluations(db, p.panel_id))


def _panel_supervisor_ids(p: Panel) -> dict[int, str]:
    return {a.member.supervisor_id: _member_name(a.member) for a in p.assignments if a.member.supervisor_id is not None}


def _permission_state(db: Session, panel_member_id: int) -> str:
    rows = db.scalars(select(EvaluationPermission.status).where(EvaluationPermission.panel_member_id == panel_member_id)).all()
    return "Active" if "Active" in rows else ("Revoked" if rows else "None")


def _pool_row(db: Session, m: PanelMember) -> schemas.PoolMember:
    n = db.scalar(select(func.count()).select_from(PanelAssignment).where(PanelAssignment.panel_member_id == m.panel_member_id)) or 0
    return schemas.PoolMember(panel_member_id=m.panel_member_id, full_name=m.user.full_name, email=m.user.email,
                              designation=m.designation, department=m.department, is_supervisor=m.supervisor_id is not None,
                              account_status=m.user.account_status, permission=_permission_state(db, m.panel_member_id), panels=n)


# ------------------------------------------------------------------ panels
@coordinator.get("/panels", response_model=list[schemas.PanelOut])
def list_panels(db: Session = Depends(get_db)):
    return [_panel_out(db, p) for p in db.scalars(select(Panel).order_by(Panel.panel_id))]


@coordinator.post("/panels", response_model=schemas.PanelOut, status_code=201)
def create_panel(data: schemas.PanelIn, db: Session = Depends(get_db)):
    p = Panel(panel_name=data.panel_name.strip(), panel_type=data.panel_type, eval_date=data.eval_date)
    db.add(p)
    db.commit()
    return _panel_out(db, p)


@coordinator.put("/panels/{panel_id}", response_model=schemas.PanelOut, summary="Rename, change type or presentation date")
def update_panel(panel_id: int, data: schemas.PanelIn, db: Session = Depends(get_db)):
    p = _panel(db, panel_id)
    p.panel_name, p.panel_type, p.eval_date = data.panel_name.strip(), data.panel_type, data.eval_date
    db.commit()
    return _panel_out(db, p)


@coordinator.delete("/panels/{panel_id}", response_model=schemas.MessageOut)
def delete_panel(panel_id: int, db: Session = Depends(get_db)):
    p = _panel(db, panel_id)
    if _has_evaluations(db, panel_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Evaluations already exist for this panel, so it cannot be deleted.")
    for gp in list(p.group_panels):
        db.delete(gp)
    for a in list(p.assignments):
        db.delete(a)
    db.flush()
    db.delete(p)
    db.commit()
    return {"message": "Panel deleted."}


@coordinator.post("/panels/{panel_id}/members", response_model=schemas.PanelOut, status_code=201)
def add_member(panel_id: int, data: schemas.AddMemberIn, db: Session = Depends(get_db)):
    p = _panel(db, panel_id)
    m = db.get(PanelMember, data.panel_member_id)
    if not m:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Panel member not found")
    if m.user.account_status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, f"{m.user.full_name} has not accepted the invite yet.")
    if any(a.panel_member_id == m.panel_member_id for a in p.assignments):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{m.user.full_name} is already on this panel.")
    if m.supervisor_id is not None:
        for gp in p.group_panels:
            if gp.group.supervisor_id == m.supervisor_id:
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    f"{m.user.full_name} supervises {gp.group.group_code}, which is allocated to this panel. "
                                    "A supervisor cannot sit on the panel that evaluates their own group.")
    db.add(PanelAssignment(panel_id=p.panel_id, panel_member_id=m.panel_member_id, assigned_on=now()))
    db.commit()
    db.refresh(p)
    return _panel_out(db, p)


@coordinator.delete("/panels/{panel_id}/members/{panel_member_id}", response_model=schemas.PanelOut)
def remove_member(panel_id: int, panel_member_id: int, db: Session = Depends(get_db)):
    p = _panel(db, panel_id)
    a = next((x for x in p.assignments if x.panel_member_id == panel_member_id), None)
    if not a:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That member is not on this panel")
    used = db.execute(text("SELECT 1 FROM Evaluation e JOIN Group_panel gp ON gp.group_panel_id = e.group_panel_id "
                           "JOIN Evaluation_permission ep ON ep.permission_id = e.permission_id "
                           "WHERE gp.panel_id = :p AND ep.panel_member_id = :m LIMIT 1"), {"p": panel_id, "m": panel_member_id}).first()
    if used:
        raise HTTPException(status.HTTP_409_CONFLICT, "This member already entered an evaluation for this panel, so they cannot be removed.")
    p.assignments.remove(a)
    db.commit()
    return _panel_out(db, p)


@coordinator.post("/panels/{panel_id}/groups", response_model=schemas.PanelOut, status_code=201)
def add_group(panel_id: int, data: schemas.AddGroupIn, db: Session = Depends(get_db)):
    p = _panel(db, panel_id)
    g = db.get(FypGroup, data.group_id)
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    if g.supervisor_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{g.group_code} has no supervisor yet. Assign a supervisor first.")
    if any(gp.group_id == g.group_id for gp in p.group_panels):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{g.group_code} is already on this panel.")
    clash = _panel_supervisor_ids(p).get(g.supervisor_id)
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"{clash} supervises {g.group_code} and sits on this panel. A supervisor cannot evaluate their own group.")
    db.add(GroupPanel(group_id=g.group_id, panel_id=p.panel_id, assigned_on=now()))
    db.commit()
    db.refresh(p)
    return _panel_out(db, p)


@coordinator.delete("/panels/{panel_id}/groups/{group_id}", response_model=schemas.PanelOut)
def remove_group(panel_id: int, group_id: int, db: Session = Depends(get_db)):
    p = _panel(db, panel_id)
    gp = next((x for x in p.group_panels if x.group_id == group_id), None)
    if not gp:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That group is not on this panel")
    if _group_has_evaluation(db, gp.group_panel_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "An evaluation already exists for this group on this panel.")
    p.group_panels.remove(gp)
    db.commit()
    return _panel_out(db, p)


# ------------------------------------------------------------------ people lists
@coordinator.get("/panel-members", response_model=list[schemas.PoolMember], summary="Everyone who can sit on a panel")
def pool(db: Session = Depends(get_db)):
    return [_pool_row(db, m) for m in db.scalars(select(PanelMember).order_by(PanelMember.panel_member_id))]


@coordinator.get("/supervisors", response_model=list[schemas.SupervisorChoice])
def supervisors(db: Session = Depends(get_db)):
    out = []
    for s in db.scalars(select(Supervisor).order_by(Supervisor.supervisor_id)):
        if s.user.account_status != "active":
            continue
        n = db.scalar(select(func.count()).select_from(FypGroup).where(FypGroup.supervisor_id == s.supervisor_id)) or 0
        out.append(schemas.SupervisorChoice(supervisor_id=s.supervisor_id, full_name=s.user.full_name, groups=n))
    return out


# ------------------------------------------------------------------ evaluation permission
def _member(db: Session, panel_member_id: int) -> PanelMember:
    m = db.get(PanelMember, panel_member_id)
    if not m:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Panel member not found")
    return m


@coordinator.post("/panel-members/{panel_member_id}/permission/grant", response_model=schemas.PoolMember)
def grant(panel_member_id: int, user: User = Depends(require_role("coordinator")), db: Session = Depends(get_db)):
    m = _member(db, panel_member_id)
    if m.user.account_status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, f"{m.user.full_name} has not accepted the invite yet.")
    if _permission_state(db, panel_member_id) == "Active":
        raise HTTPException(status.HTTP_409_CONFLICT, "This member already has permission to evaluate.")
    db.add(EvaluationPermission(panel_member_id=panel_member_id, supervisor_id=m.supervisor_id,
                                coordinator_id=_coordinator_id(db, user), granted_on=now(), status="Active"))
    db.commit()
    return _pool_row(db, m)


@coordinator.post("/panel-members/{panel_member_id}/permission/revoke", response_model=schemas.PoolMember)
def revoke(panel_member_id: int, db: Session = Depends(get_db)):
    m = _member(db, panel_member_id)
    rows = db.scalars(select(EvaluationPermission).where(EvaluationPermission.panel_member_id == panel_member_id,
                                                         EvaluationPermission.status == "Active")).all()
    if not rows:
        raise HTTPException(status.HTTP_409_CONFLICT, "This member has no active permission.")
    for r in rows:
        r.status = "Revoked"
    db.commit()
    return _pool_row(db, m)


# ------------------------------------------------------------------ supervisor assignment by the coordinator
@coordinator.put("/groups/{group_id}/supervisor", response_model=schemas.MessageOut,
                 summary="Assign or change a group's supervisor")
def assign_supervisor(group_id: int, data: schemas.AssignSupervisorIn, db: Session = Depends(get_db)):
    g = db.get(FypGroup, group_id)
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    sp = db.get(Supervisor, data.supervisor_id)
    if not sp or sp.user.account_status != "active":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supervisor not found")
    if g.status == "Completed":
        raise HTTPException(status.HTTP_409_CONFLICT, "This group is completed, so its supervisor cannot change.")
    if g.supervisor_id == sp.supervisor_id:
        return {"message": f"{sp.user.full_name} is already the supervisor of {g.group_code}."}
    if _count(db, g.group_id, "Active") < config.MIN_GROUP:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{g.group_code} has fewer than {config.MIN_GROUP} active members.")
    for gp in db.scalars(select(GroupPanel).where(GroupPanel.group_id == g.group_id)):
        for a in gp.panel.assignments:
            if a.member.supervisor_id == sp.supervisor_id:
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    f"{sp.user.full_name} sits on panel '{gp.panel.panel_name}', which evaluates {g.group_code}. "
                                    "Remove them from that panel or the group from it first.")
    if g.supervisor_id is not None:
        work = db.execute(text(
            "SELECT 1 FROM Progress_report WHERE group_id = :g UNION "
            "SELECT 1 FROM Evaluation e JOIN Group_panel gp ON gp.group_panel_id = e.group_panel_id WHERE gp.group_id = :g LIMIT 1"),
            {"g": g.group_id}).first()
        if work:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "The current supervisor already submitted reports or marks for this group, so it cannot be changed here.")
    # keep Supervisor_request in step: pending requests go, exactly one Accepted request names the supervisor
    for r in db.scalars(select(SupervisorRequest).where(SupervisorRequest.group_id == g.group_id, SupervisorRequest.status == "Pending")):
        db.delete(r)
    accepted = db.scalar(select(SupervisorRequest).where(SupervisorRequest.group_id == g.group_id, SupervisorRequest.status == "Accepted"))
    if accepted:
        accepted.supervisor_id, accepted.responded_on = sp.supervisor_id, now()
    else:
        db.add(SupervisorRequest(group_id=g.group_id, supervisor_id=sp.supervisor_id, status="Accepted",
                                 requested_on=now(), responded_on=now()))
    g.supervisor_id, g.supervisor_assigned_on = sp.supervisor_id, now()
    if g.status in ("Forming", "Formed"):
        g.status = "Active"
        g.formed_on = g.formed_on or now()
    db.commit()
    return {"message": f"{sp.user.full_name} is now the supervisor of {g.group_code}."}


# ------------------------------------------------------------------ panel member view
def _panel_member(user: User = Depends(current_user), db: Session = Depends(get_db)) -> PanelMember:
    m = db.scalar(select(PanelMember).where(PanelMember.user_id == user.user_id))
    if not m:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not a panel member")
    return m


@panel_view.get("/my", response_model=schemas.MyPanels, summary="Panels I sit on, with their groups")
def my_panels(m: PanelMember = Depends(_panel_member), db: Session = Depends(get_db)):
    out = []
    for a in db.scalars(select(PanelAssignment).where(PanelAssignment.panel_member_id == m.panel_member_id).order_by(PanelAssignment.panel_id)):
        p = a.panel
        out.append(schemas.MyPanel(
            panel_id=p.panel_id, panel_name=p.panel_name, panel_type=p.panel_type,
            eval_date=p.eval_date.isoformat() if p.eval_date else None,
            fellow_members=[_member_name(x.member) for x in p.assignments if x.panel_member_id != m.panel_member_id],
            groups=[schemas.MyPanelGroup(group_code=gp.group.group_code, batch_name=gp.group.batch.batch_name, title=gp.group.title,
                                         supervisor=gp.group.supervisor.user.full_name if gp.group.supervisor else None,
                                         members=_names(db, gp.group_id)) for gp in p.group_panels]))
    return schemas.MyPanels(permission=_permission_state(db, m.panel_member_id), panels=out)
