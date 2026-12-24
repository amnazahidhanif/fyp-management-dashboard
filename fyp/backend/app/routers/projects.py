"""Step 8: industry project ideas. Partner submits, coordinator reviews, students browse approved ideas."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..deps import require_role
from ..models import IndustrialMember, IndustrialProject, User

industry = APIRouter(prefix="/industry", tags=["Industry: project ideas"],
                     dependencies=[Depends(require_role("industry"))])
coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: project ideas"],
                        dependencies=[Depends(require_role("coordinator"))])
student = APIRouter(prefix="/student", tags=["Student: project ideas"],
                    dependencies=[Depends(require_role("student"))])

FIELDS = ("title", "description", "difficulty_level", "expected_deliverables", "duration",
          "skills_needed", "reference_resources", "confidentiality_notes")
STATUSES = ("Submitted", "Approved", "Rejected", "Taken")


def _clean(v):
    if v is None:
        return None
    v = v.strip()
    return v or None


def _out(p: IndustrialProject) -> schemas.ProjectOut:
    return schemas.ProjectOut(
        project_id=p.project_id, title=p.title, description=p.description, difficulty_level=p.difficulty_level,
        expected_deliverables=p.expected_deliverables, duration=p.duration, skills_needed=p.skills_needed,
        reference_resources=p.reference_resources, confidentiality_notes=p.confidentiality_notes,
        status=p.status, rejection_reason=p.rejection_reason, company_name=p.member.company_name,
        partner_name=p.member.user.full_name, group_code=p.group.group_code if p.group else None)


def _apply(p: IndustrialProject, data: schemas.ProjectIn):
    for f in FIELDS:
        v = getattr(data, f)
        setattr(p, f, v.strip() if f in ("title", "description", "difficulty_level", "expected_deliverables", "duration") else _clean(v))


def _member(db: Session, user: User) -> IndustrialMember:
    m = db.scalar(select(IndustrialMember).where(IndustrialMember.user_id == user.user_id))
    if not m:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No industry partner profile for this account")
    return m


def _own(db: Session, user: User, project_id: int) -> IndustrialProject:
    m = _member(db, user)
    p = db.get(IndustrialProject, project_id)
    if not p or p.industrial_member_id != m.industrial_member_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project idea not found")
    return p


def _any(db: Session, project_id: int) -> IndustrialProject:
    p = db.get(IndustrialProject, project_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project idea not found")
    return p


# ------------------------------------------------------------------ industry partner
@industry.get("/projects", response_model=list[schemas.ProjectOut], summary="My project ideas")
def my_projects(user: User = Depends(require_role("industry")), db: Session = Depends(get_db)):
    m = _member(db, user)
    rows = db.scalars(select(IndustrialProject).where(IndustrialProject.industrial_member_id == m.industrial_member_id)
                      .order_by(IndustrialProject.project_id.desc()))
    return [_out(p) for p in rows]


@industry.post("/projects", response_model=schemas.ProjectOut, status_code=201)
def submit_project(data: schemas.ProjectIn, user: User = Depends(require_role("industry")), db: Session = Depends(get_db)):
    m = _member(db, user)
    p = IndustrialProject(industrial_member_id=m.industrial_member_id, status="Submitted")
    _apply(p, data)
    db.add(p)
    db.commit()
    db.refresh(p)
    return _out(p)


@industry.put("/projects/{project_id}", response_model=schemas.ProjectOut,
              summary="Edit an idea. A rejected idea goes back to Submitted.")
def edit_my_project(project_id: int, data: schemas.ProjectIn, user: User = Depends(require_role("industry")),
                    db: Session = Depends(get_db)):
    p = _own(db, user, project_id)
    if p.status not in ("Submitted", "Rejected"):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This idea is {p.status}, so it can no longer be edited. Ask the coordinator if something must change.")
    _apply(p, data)
    p.status, p.rejection_reason = "Submitted", None
    db.commit()
    return _out(p)


@industry.delete("/projects/{project_id}", response_model=schemas.MessageOut)
def delete_my_project(project_id: int, user: User = Depends(require_role("industry")), db: Session = Depends(get_db)):
    p = _own(db, user, project_id)
    if p.status not in ("Submitted", "Rejected"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"This idea is {p.status}, so it cannot be deleted.")
    db.delete(p)
    db.commit()
    return {"message": "Idea deleted."}


# ------------------------------------------------------------------ coordinator
@coordinator.get("/projects", response_model=list[schemas.ProjectOut], summary="All project ideas, optionally by status")
def all_projects(status_filter: str | None = None, db: Session = Depends(get_db)):
    q = select(IndustrialProject).order_by(IndustrialProject.project_id.desc())
    if status_filter:
        if status_filter not in STATUSES:
            raise HTTPException(422, "Unknown status")
        q = q.where(IndustrialProject.status == status_filter)
    return [_out(p) for p in db.scalars(q)]


@coordinator.put("/projects/{project_id}", response_model=schemas.ProjectOut,
                 summary="Improve the wording of an idea (status does not change)")
def improve_project(project_id: int, data: schemas.ProjectIn, db: Session = Depends(get_db)):
    p = _any(db, project_id)
    if p.status == "Taken":
        raise HTTPException(status.HTTP_409_CONFLICT, "A group has already taken this idea, so it cannot be edited.")
    _apply(p, data)
    db.commit()
    return _out(p)


@coordinator.post("/projects/{project_id}/approve", response_model=schemas.ProjectOut)
def approve_project(project_id: int, db: Session = Depends(get_db)):
    p = _any(db, project_id)
    if p.status not in ("Submitted", "Rejected"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"This idea is {p.status}, so it cannot be approved.")
    p.status, p.rejection_reason = "Approved", None
    db.commit()
    return _out(p)


@coordinator.post("/projects/{project_id}/reject", response_model=schemas.ProjectOut)
def reject_project(project_id: int, data: schemas.RejectIn, db: Session = Depends(get_db)):
    p = _any(db, project_id)
    if p.status not in ("Submitted", "Approved"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"This idea is {p.status}, so it cannot be rejected.")
    p.status, p.rejection_reason = "Rejected", data.reason.strip()
    db.commit()
    return _out(p)


# ------------------------------------------------------------------ student
@student.get("/projects", response_model=list[schemas.ProjectOut], summary="Approved ideas students can choose from")
def approved_projects(db: Session = Depends(get_db)):
    rows = db.scalars(select(IndustrialProject).where(IndustrialProject.status == "Approved")
                      .order_by(IndustrialProject.project_id.desc()))
    out = [_out(p) for p in rows]
    for o in out:                      # students never need the review details
        o.rejection_reason = None
    return out
