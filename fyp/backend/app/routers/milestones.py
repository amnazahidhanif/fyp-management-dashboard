"""Step 11a: milestones and deadlines, group uploads, supervisor progress reports. No schema change."""
import os
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import require_role
from ..models import (Batch, FypGroup, Milestone, MilestoneSubmission, ProgressReport, Student, Supervisor, User)
from .groups import _my_active, _names
from .marking import _coordinator_id

coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: milestones"], dependencies=[Depends(require_role("coordinator"))])
student = APIRouter(prefix="/student", tags=["Student: milestones"], dependencies=[Depends(require_role("student"))])
supervisor = APIRouter(prefix="/supervisor", tags=["Supervisor: progress"], dependencies=[Depends(require_role("supervisor"))])

ALLOWED = {b"%PDF-": ".pdf", b"PK\x03\x04": ".zip"}          # PDF, or zip (also covers .docx)


def local_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=config.LOCAL_UTC_OFFSET_HOURS)


def fmt(d: datetime | None) -> str | None:
    return d.strftime("%Y-%m-%d %H:%M") if d else None


def status_of(m: Milestone, sub: MilestoneSubmission | None) -> str:
    """Pending until the due date; then On time / Late (if uploaded) or Missing."""
    if sub is not None and sub.submitted_at is not None:
        return "On time" if sub.submitted_at <= m.due_date else "Late"
    return "Missing" if local_now() > m.due_date else "Pending"


def _sub(db: Session, milestone_id: int, group_id: int) -> MilestoneSubmission | None:
    return db.scalar(select(MilestoneSubmission).where(MilestoneSubmission.milestone_id == milestone_id,
                                                       MilestoneSubmission.group_id == group_id))


def _tracked_groups(db: Session, batch_id: int) -> list[FypGroup]:
    """Groups that are expected to submit: every group of the batch that is past the Forming stage."""
    return list(db.scalars(select(FypGroup).where(FypGroup.batch_id == batch_id, FypGroup.status != "Forming").order_by(FypGroup.group_code)))


def _tracker(db: Session, m: Milestone) -> schemas.Tracker:
    rows, counts = [], {"On time": 0, "Late": 0, "Missing": 0, "Pending": 0}
    for g in _tracked_groups(db, m.batch_id):
        sub = _sub(db, m.milestone_id, g.group_id)
        st = status_of(m, sub)
        counts[st] += 1
        rows.append(schemas.TrackerRow(group_id=g.group_id, group_code=g.group_code, status=st,
                                       submitted_at=fmt(sub.submitted_at) if sub else None,
                                       has_file=bool(sub and sub.file_path),
                                       milestone_submission_id=sub.milestone_submission_id if sub else None))
    has_uploads = db.scalar(select(func.count()).select_from(MilestoneSubmission)
                            .where(MilestoneSubmission.milestone_id == m.milestone_id, MilestoneSubmission.submitted_at.is_not(None))) or 0
    out = schemas.MilestoneOut(milestone_id=m.milestone_id, batch_id=m.batch_id, batch_name=m.batch.batch_name, title=m.title,
                               description=m.description, phase=m.phase, due_date=fmt(m.due_date), groups=len(rows),
                               on_time=counts["On time"], late=counts["Late"], missing=counts["Missing"], pending=counts["Pending"],
                               can_delete=has_uploads == 0)
    return schemas.Tracker(milestone=out, rows=rows)


def _get(db: Session, milestone_id: int) -> Milestone:
    m = db.get(Milestone, milestone_id)
    if not m:
        raise HTTPException(404, "Milestone not found")
    return m


def _dup(db: Session, batch_id: int, title: str, phase: str, exclude: int | None = None):
    q = select(Milestone.milestone_id).where(Milestone.batch_id == batch_id, func.lower(Milestone.title) == title.lower(), Milestone.phase == phase)
    if exclude:
        q = q.where(Milestone.milestone_id != exclude)
    if db.scalar(q.limit(1)):
        raise HTTPException(409, "This batch already has a milestone with that title in that phase.")


def _file_response(path: str | None, name: str):
    if not path or not os.path.isfile(os.path.join(os.path.dirname(config.UPLOAD_DIR), path)):
        raise HTTPException(404, "No uploaded file (demo data has none).")
    return FileResponse(os.path.join(os.path.dirname(config.UPLOAD_DIR), path), filename=name)


# ------------------------------------------------------------------ coordinator: milestones
@coordinator.get("/milestones", response_model=list[schemas.MilestoneOut], summary="Milestones with on-time/late/missing counts")
def list_milestones(batch_id: int | None = None, db: Session = Depends(get_db)):
    q = select(Milestone).order_by(Milestone.batch_id, Milestone.due_date)
    if batch_id:
        q = q.where(Milestone.batch_id == batch_id)
    return [_tracker(db, m).milestone for m in db.scalars(q)]


@coordinator.post("/milestones", response_model=schemas.MilestoneOut, status_code=201, summary="Create a milestone for a batch")
def create_milestone(data: schemas.MilestoneIn, user: User = Depends(require_role("coordinator")), db: Session = Depends(get_db)):
    batch = db.get(Batch, data.batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    _dup(db, data.batch_id, data.title.strip(), data.phase)
    m = Milestone(batch_id=data.batch_id, coordinator_id=_coordinator_id(db, user), title=data.title.strip(),
                  description=(data.description or "").strip() or None, phase=data.phase, due_date=data.due_date)
    db.add(m)
    db.commit()
    return _tracker(db, m).milestone


@coordinator.put("/milestones/{milestone_id}", response_model=schemas.MilestoneOut, summary="Change a milestone (title, phase, due date)")
def update_milestone(milestone_id: int, data: schemas.MilestoneUpdate, db: Session = Depends(get_db)):
    m = _get(db, milestone_id)
    _dup(db, m.batch_id, data.title.strip(), data.phase, exclude=m.milestone_id)
    m.title, m.phase, m.due_date = data.title.strip(), data.phase, data.due_date
    m.description = (data.description or "").strip() or None
    db.commit()
    return _tracker(db, m).milestone


@coordinator.delete("/milestones/{milestone_id}", summary="Delete a milestone nobody has submitted to")
def delete_milestone(milestone_id: int, db: Session = Depends(get_db)):
    m = _get(db, milestone_id)
    if not _tracker(db, m).milestone.can_delete:
        raise HTTPException(409, "Groups have already submitted to this milestone, so it cannot be deleted.")
    for s in db.scalars(select(MilestoneSubmission).where(MilestoneSubmission.milestone_id == milestone_id)):
        db.delete(s)
    db.delete(m)
    db.commit()
    return {"message": "Milestone deleted."}


@coordinator.get("/milestones/{milestone_id}/tracker", response_model=schemas.Tracker, summary="Who submitted, who is late or missing")
def milestone_tracker(milestone_id: int, db: Session = Depends(get_db)):
    return _tracker(db, _get(db, milestone_id))


@coordinator.get("/milestones/{milestone_id}/groups/{group_id}/file", summary="Download a group's upload")
def coordinator_file(milestone_id: int, group_id: int, db: Session = Depends(get_db)):
    sub = _sub(db, milestone_id, group_id)
    return _file_response(sub.file_path if sub else None, os.path.basename(sub.file_path) if sub and sub.file_path else "file")


@coordinator.get("/groups/{group_id}/reports", response_model=list[schemas.ReportOut], summary="A group's progress reports")
def coordinator_reports(group_id: int, db: Session = Depends(get_db)):
    if not db.get(FypGroup, group_id):
        raise HTTPException(404, "Group not found")
    return _reports(db, group_id, None)


# ------------------------------------------------------------------ student
def _my_group(db: Session, user: User) -> FypGroup:
    s = db.scalar(select(Student).where(Student.user_id == user.user_id))
    row = _my_active(db, s.student_id) if s else None
    if not row:
        raise HTTPException(404, "You are not in a group")
    return row[1]


def _my_milestones(db: Session, g: FypGroup) -> list[schemas.MyMilestone]:
    out = []
    for m in db.scalars(select(Milestone).where(Milestone.batch_id == g.batch_id).order_by(Milestone.due_date)):
        sub = _sub(db, m.milestone_id, g.group_id)
        out.append(schemas.MyMilestone(
            milestone_id=m.milestone_id, title=m.title, description=m.description, phase=m.phase, due_date=fmt(m.due_date),
            status=status_of(m, sub), submitted_at=fmt(sub.submitted_at) if sub else None, has_file=bool(sub and sub.file_path),
            can_submit=g.status in ("Formed", "Active")))
    return out


def _reports(db: Session, group_id: int, editable_supervisor: int | None) -> list[schemas.ReportOut]:
    rows = list(db.scalars(select(ProgressReport).where(ProgressReport.group_id == group_id)
                           .order_by(ProgressReport.report_date.desc(), ProgressReport.report_id.desc())))
    return [schemas.ReportOut(report_id=r.report_id, report_date=str(r.report_date), implementation_pct=float(r.implementation_pct),
                              completed_iterations=r.completed_iterations, issues=r.issues, next_steps=r.next_steps,
                              can_edit=(i == 0 and editable_supervisor is not None and r.supervisor_id == editable_supervisor))
            for i, r in enumerate(rows)]


@student.get("/milestones", response_model=list[schemas.MyMilestone], summary="My group's milestones and their status")
def my_milestones(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    return _my_milestones(db, _my_group(db, user))


@student.post("/milestones/{milestone_id}/submit", response_model=schemas.MyMilestone, summary="Upload the group's file for a milestone")
async def submit_milestone(milestone_id: int, file: UploadFile = File(...), user: User = Depends(require_role("student")),
                           db: Session = Depends(get_db)):
    g = _my_group(db, user)
    m = db.get(Milestone, milestone_id)
    if not m or m.batch_id != g.batch_id:
        raise HTTPException(404, "Milestone not found")
    if g.status not in ("Formed", "Active"):
        raise HTTPException(409, "Only groups that are formed or active can submit.")
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB.")
    ext = next((e for magic, e in ALLOWED.items() if data.startswith(magic)), None)
    if not ext:
        raise HTTPException(400, "Upload a PDF, or a .zip / .docx file.")
    folder = os.path.join(config.UPLOAD_DIR, "milestones")
    os.makedirs(folder, exist_ok=True)
    name = f"{g.group_code}_m{m.milestone_id}_{uuid.uuid4().hex[:8]}{ext}"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    sub = _sub(db, m.milestone_id, g.group_id)
    if sub is None:
        sub = MilestoneSubmission(milestone_id=m.milestone_id, group_id=g.group_id)
        db.add(sub)
    if sub.file_path:                                           # replacing: drop the old file so none are orphaned
        try:
            os.remove(os.path.join(os.path.dirname(config.UPLOAD_DIR), sub.file_path))
        except OSError:
            pass
    sub.file_path, sub.submitted_at = f"uploads/milestones/{name}", local_now()
    sub.status = status_of(m, sub)
    db.commit()
    return [x for x in _my_milestones(db, g) if x.milestone_id == m.milestone_id][0]


@student.get("/milestones/{milestone_id}/file", summary="Download my group's upload")
def my_file(milestone_id: int, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    g = _my_group(db, user)
    sub = _sub(db, milestone_id, g.group_id)
    return _file_response(sub.file_path if sub else None, os.path.basename(sub.file_path) if sub and sub.file_path else "file")


@student.get("/reports", response_model=list[schemas.ReportOut], summary="Progress reports my supervisor wrote about my group")
def my_reports(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    return _reports(db, _my_group(db, user).group_id, None)


# ------------------------------------------------------------------ supervisor
def _sup(db: Session, user: User) -> Supervisor:
    sp = db.scalar(select(Supervisor).where(Supervisor.user_id == user.user_id))
    if not sp:
        raise HTTPException(403, "No supervisor profile for this account")
    return sp


def _my_supervised(db: Session, user: User, group_id: int) -> tuple[Supervisor, FypGroup]:
    sp = _sup(db, user)
    g = db.get(FypGroup, group_id)
    if not g or g.supervisor_id != sp.supervisor_id:
        raise HTTPException(404, "Group not found among your groups")
    return sp, g


@supervisor.get("/groups/{group_id}/progress", response_model=schemas.GroupProgress, summary="Milestones and progress reports of one of my groups")
def group_progress(group_id: int, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    sp, g = _my_supervised(db, user, group_id)
    return schemas.GroupProgress(group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, status=g.status,
                                 supervisor=sp.user.full_name if getattr(sp, "user", None) else None,
                                 milestones=_my_milestones(db, g), reports=_reports(db, g.group_id, sp.supervisor_id))


@supervisor.get("/groups/{group_id}/milestones/{milestone_id}/file", summary="Download one of my group's uploads")
def sup_file(group_id: int, milestone_id: int, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    _my_supervised(db, user, group_id)
    sub = _sub(db, milestone_id, group_id)
    return _file_response(sub.file_path if sub else None, os.path.basename(sub.file_path) if sub and sub.file_path else "file")


def _check_report(db: Session, g: FypGroup, data: schemas.ReportIn, exclude_id: int | None = None):
    if g.status != "Active":
        raise HTTPException(409, "Progress reports can only be written for active groups.")
    if data.report_date > local_now().date():
        raise HTTPException(400, "The report date cannot be in the future.")
    q = select(ProgressReport).where(ProgressReport.group_id == g.group_id)
    if exclude_id:
        q = q.where(ProgressReport.report_id != exclude_id)
    others = list(db.scalars(q))
    before = [r for r in others if r.report_date <= data.report_date]
    after = [r for r in others if r.report_date > data.report_date]
    if before and data.implementation_pct < float(max(r.implementation_pct for r in before)):
        raise HTTPException(400, "Implementation cannot be lower than in an earlier report.")
    if after and data.implementation_pct > float(min(r.implementation_pct for r in after)):
        raise HTTPException(400, "Implementation cannot be higher than in a later report.")


@supervisor.post("/groups/{group_id}/reports", response_model=list[schemas.ReportOut], status_code=201, summary="Write a progress report")
def add_report(group_id: int, data: schemas.ReportIn, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    sp, g = _my_supervised(db, user, group_id)
    _check_report(db, g, data)
    db.add(ProgressReport(group_id=g.group_id, supervisor_id=sp.supervisor_id, report_date=data.report_date,
                          implementation_pct=data.implementation_pct, completed_iterations=data.completed_iterations,
                          issues=(data.issues or "").strip() or None, next_steps=(data.next_steps or "").strip() or None,
                          created_at=local_now()))
    db.commit()
    return _reports(db, g.group_id, sp.supervisor_id)


@supervisor.put("/groups/{group_id}/reports/{report_id}", response_model=list[schemas.ReportOut], summary="Correct the latest report")
def edit_report(group_id: int, report_id: int, data: schemas.ReportIn, user: User = Depends(require_role("supervisor")),
                db: Session = Depends(get_db)):
    sp, g = _my_supervised(db, user, group_id)
    latest = _reports(db, g.group_id, sp.supervisor_id)
    if not latest or latest[0].report_id != report_id or not latest[0].can_edit:
        raise HTTPException(409, "Only your most recent report can be corrected.")
    _check_report(db, g, data, exclude_id=report_id)
    r = db.get(ProgressReport, report_id)
    r.report_date, r.implementation_pct, r.completed_iterations = data.report_date, data.implementation_pct, data.completed_iterations
    r.issues, r.next_steps = (data.issues or "").strip() or None, (data.next_steps or "").strip() or None
    db.commit()
    return _reports(db, g.group_id, sp.supervisor_id)
