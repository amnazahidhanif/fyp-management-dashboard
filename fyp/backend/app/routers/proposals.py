"""Step 11b: group project (own proposal or industry idea), similarity check, coordinator decision, Turnitin document checks."""
import os
import re
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import require_role
from ..models import (ArchiveProposal, DeferralRecord, DocumentCheck, EvaluationPermission, FypGroup, IndustrialProject, Proposal,
                      SimilarityCheck, Submission, User)
from ..security import now
from .groups import _my_active
from .marking import _coordinator_id
from .projects import _out
from ..models import Student

student = APIRouter(prefix="/student", tags=["Student: project and proposal"], dependencies=[Depends(require_role("student"))])
coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: proposals and documents"], dependencies=[Depends(require_role("coordinator"))])

DOC_TYPES = ("Proposal", "Project Proposal", "FYP-I Report", "Final Report")
STOP = set("the a an and or of to in for on with by is are be as at from this that it its into using based system app application project new".split())


# ------------------------------------------------------------------ similarity
def _grams(text: str) -> set[str]:
    words = [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP]
    return set(words) | {a + " " + b for a, b in zip(words, words[1:])}


def similarity(a: str, b: str) -> float:
    """Jaccard overlap of words and word pairs, as a percentage."""
    ga, gb = _grams(a), _grams(b)
    if not ga or not gb:
        return 0.0
    return round(100.0 * len(ga & gb) / len(ga | gb), 2)


def _text(p: Proposal) -> str:
    return f"{p.title}. {p.title}. {p.problem_statement} {p.objectives} {p.scope_description}"


# ------------------------------------------------------------------ helpers
def _group(db: Session, user: User) -> FypGroup:
    s = db.scalar(select(Student).where(Student.user_id == user.user_id))
    row = _my_active(db, s.student_id) if s else None
    if not row:
        raise HTTPException(404, "You are not in a group")
    return row[1]


def _proposals(db: Session, group_id: int) -> list[Proposal]:
    return list(db.scalars(select(Proposal).where(Proposal.group_id == group_id).order_by(Proposal.version_no)))


def _sub(db: Session, proposal_id: int) -> Submission | None:
    return db.scalar(select(Submission).where(Submission.proposal_id == proposal_id).order_by(Submission.submission_id.desc()).limit(1))


def _deferred(db: Session, group_id: int) -> bool:
    return db.scalar(select(DeferralRecord.deferral_id).join(Submission, Submission.submission_id == DeferralRecord.submission_id)
                     .join(Proposal, Proposal.proposal_id == Submission.proposal_id).where(Proposal.group_id == group_id).limit(1)) is not None


def _industrial(db: Session, group_id: int) -> IndustrialProject | None:
    return db.scalar(select(IndustrialProject).where(IndustrialProject.group_id == group_id).limit(1))


def _checks(db: Session, group_id: int) -> list[schemas.DocCheckOut]:
    ids = [r for r in db.scalars(select(Submission.submission_id).join(Proposal, Proposal.proposal_id == Submission.proposal_id)
                                 .where(Proposal.group_id == group_id))]
    proj = _industrial(db, group_id)
    q = select(DocumentCheck).where(DocumentCheck.submission_id.in_(ids) if ids else DocumentCheck.doc_check_id < 0)
    rows = list(db.scalars(q))
    if proj:
        rows += list(db.scalars(select(DocumentCheck).where(DocumentCheck.project_id == proj.project_id)))
    rows.sort(key=lambda c: (c.received_on, c.doc_check_id))
    return [schemas.DocCheckOut(doc_check_id=c.doc_check_id, document_type=c.document_type, received_on=str(c.received_on),
                                turnitin_pct=float(c.turnitin_pct), status=c.status) for c in rows]


def passing_report(db: Session, group_id: int, doc_type: str) -> int | None:
    """doc_check_id of the newest passing check of this document type, or None."""
    for c in reversed(_checks(db, group_id)):
        if c.document_type == doc_type and c.status == "Pass":
            return c.doc_check_id
    return None


def _matches(db: Session, p: Proposal) -> list[str]:
    rows = db.execute(select(ArchiveProposal.title, SimilarityCheck.similarity_pct).join(
        SimilarityCheck, SimilarityCheck.archive_id == ArchiveProposal.archive_id).where(SimilarityCheck.proposal_id == p.proposal_id)
        .order_by(SimilarityCheck.similarity_pct.desc()).limit(3)).all()
    return [f"{t} ({float(s):.0f}%)" for t, s in rows]


def _p_out(db: Session, p: Proposal) -> schemas.ProposalOut:
    sub = _sub(db, p.proposal_id)
    pct = float(p.similarity_pct) if p.similarity_pct is not None else None
    return schemas.ProposalOut(proposal_id=p.proposal_id, version_no=p.version_no, title=p.title, problem_statement=p.problem_statement,
                               objectives=p.objectives, scope_description=p.scope_description, similarity_pct=pct,
                               flagged=pct is not None and pct >= config.SIMILARITY_FLAG, outcome=p.outcome,
                               decision_reason=sub.decision_reason if sub else None, submitted_on=p.submitted_on.strftime("%Y-%m-%d"),
                               lock_until=str(p.lock_until) if p.lock_until else None, matches=_matches(db, p))


def _view(db: Session, g: FypGroup) -> schemas.MyProject:
    props = _proposals(db, g.group_id)
    proj = _industrial(db, g.group_id)
    deferred = _deferred(db, g.group_id)
    latest = props[-1] if props else None
    accepted = any(p.outcome == "Accepted" for p in props)
    base = dict(group_code=g.group_code, similarity_flag_pct=config.SIMILARITY_FLAG, turnitin_limit=config.TURNITIN_LIMIT,
                doc_checks=_checks(db, g.group_id), deferred=deferred)
    if proj:
        return schemas.MyProject(kind="industrial", can_choose=False, project=_out(proj), notice=f"Your group works on the industry project \"{proj.title}\".", **base)
    if props:
        pending = latest.outcome is None
        can_submit = g.status in ("Formed", "Active") and not pending and not accepted and not deferred
        notice = ("Your proposal was accepted." if accepted else "Waiting for the coordinator's decision." if pending else
                  "A deferral was recorded after two rejections. You repeat the proposal stage next semester." if deferred else
                  "Revise your proposal and submit it again.")
        return schemas.MyProject(kind="own", can_choose=False, proposals=[_p_out(db, p) for p in reversed(props)], can_submit=can_submit, notice=notice, **base)
    ok = g.status in ("Formed", "Active")
    return schemas.MyProject(kind="none", can_choose=ok, can_submit=ok, notice=(
        "Choose an approved industry idea, or submit your own proposal." if ok else "Your group needs at least 2 members before choosing a project."), **base)


# ------------------------------------------------------------------ student
@student.get("/project", response_model=schemas.MyProject, summary="My group's project: proposals, industry idea and document checks")
def my_project(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    return _view(db, _group(db, user))


@student.post("/project/choose", response_model=schemas.MyProject, summary="Take an approved industry idea")
def choose(data: schemas.ChooseProjectIn, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    g = _group(db, user)
    if g.status not in ("Formed", "Active"):
        raise HTTPException(409, "Your group needs at least 2 members first.")
    if _proposals(db, g.group_id) or _industrial(db, g.group_id):
        raise HTTPException(409, "Your group already has a project or a proposal.")
    p = db.get(IndustrialProject, data.project_id)
    if not p or p.status != "Approved":
        raise HTTPException(404, "That idea is not available.")
    p.group_id, p.status = g.group_id, "Taken"
    g.title = p.title
    db.commit()
    return _view(db, g)


@student.delete("/project/choose", response_model=schemas.MyProject, summary="Give the industry idea back")
def release(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    g = _group(db, user)
    p = _industrial(db, g.group_id)
    if not p:
        raise HTTPException(404, "Your group has no industry project.")
    if g.status == "Active" or _checks(db, g.group_id):
        raise HTTPException(409, "The project cannot be given back once your group has a supervisor or document checks.")
    p.group_id, p.status, g.title = None, "Approved", None
    db.commit()
    return _view(db, g)


@student.post("/project/proposals", response_model=schemas.MyProject, status_code=201, summary="Submit (or resubmit) an own proposal with its PDF")
async def submit_proposal(title: str = Form(..., min_length=3, max_length=255), problem_statement: str = Form(..., min_length=10, max_length=4000),
                          objectives: str = Form(..., min_length=10, max_length=4000), scope_description: str = Form(..., min_length=10, max_length=4000),
                          file: UploadFile = File(...), user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    g = _group(db, user)
    view = _view(db, g)
    if view.kind == "industrial":
        raise HTTPException(409, "Your group works on an industry project, so it does not submit its own proposal.")
    if g.status not in ("Formed", "Active"):
        raise HTTPException(409, "Your group needs at least 2 members first.")
    if view.deferred:
        raise HTTPException(409, "A deferral was recorded for your group. You repeat the proposal stage next semester.")
    if view.kind == "own" and not view.can_submit:
        raise HTTPException(409, view.notice)
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(400, "The proposal file must be a PDF.")

    props = _proposals(db, g.group_id)
    p = Proposal(group_id=g.group_id, title=title.strip(), problem_statement=problem_statement.strip(), objectives=objectives.strip(),
                 scope_description=scope_description.strip(), version_no=len(props) + 1, submitted_on=now())
    text = _text(p)
    scores = []
    for a in db.scalars(select(ArchiveProposal)):
        scores.append((similarity(text, f"{a.title}. {a.title}. {a.summary}"), a.archive_id))
    best_archive = max((s for s, _ in scores), default=0.0)
    best_group = 0.0
    for o in db.scalars(select(Proposal).where(Proposal.group_id != g.group_id, Proposal.outcome.in_(["Accepted"]))):
        best_group = max(best_group, similarity(text, _text(o)))
    p.similarity_pct = max(best_archive, best_group)
    db.add(p)
    db.flush()
    for s, aid in sorted(scores, reverse=True)[:3]:
        if s > 0:
            db.add(SimilarityCheck(proposal_id=p.proposal_id, archive_id=aid, similarity_pct=s, checked_on=date.today()))
    folder = os.path.join(config.UPLOAD_DIR, "proposals")
    os.makedirs(folder, exist_ok=True)
    name = f"{g.group_code}_v{p.version_no}_{uuid.uuid4().hex[:6]}.pdf"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    db.add(Submission(proposal_id=p.proposal_id, coordinator_id=_coordinator_id_any(db), file_path=f"uploads/proposals/{name}",
                      attempt_no=p.version_no, submitted_at=now()))
    db.commit()
    return _view(db, g)


def _coordinator_id_any(db: Session) -> int:
    from ..models import Coordinator
    cid = db.scalar(select(Coordinator.coordinator_id).order_by(Coordinator.coordinator_id).limit(1))
    if cid is None:
        raise HTTPException(500, "No coordinator exists")
    return cid


# ------------------------------------------------------------------ coordinator
def _row(db: Session, p: Proposal) -> schemas.ProposalRow:
    pct = float(p.similarity_pct) if p.similarity_pct is not None else None
    rejected = db.scalar(select(func.count()).select_from(Proposal).where(Proposal.group_id == p.group_id, Proposal.outcome == "Rejected")) or 0
    return schemas.ProposalRow(proposal_id=p.proposal_id, group_id=p.group_id, group_code=p.group.group_code, batch_name=p.group.batch.batch_name,
                               version_no=p.version_no, title=p.title, similarity_pct=pct, flagged=pct is not None and pct >= config.SIMILARITY_FLAG,
                               outcome=p.outcome, submitted_on=p.submitted_on.strftime("%Y-%m-%d"), attempts_rejected=rejected,
                               deferred=_deferred(db, p.group_id))


@coordinator.get("/proposals", response_model=list[schemas.ProposalRow], summary="Latest proposal of every group")
def list_proposals(pending_only: bool = False, db: Session = Depends(get_db)):
    newest: dict[int, Proposal] = {}
    for p in db.scalars(select(Proposal).order_by(Proposal.version_no)):
        newest[p.group_id] = p
    rows = sorted((_row(db, p) for p in newest.values()), key=lambda r: -r.proposal_id)
    return [r for r in rows if r.outcome is None] if pending_only else rows


@coordinator.get("/proposals/{proposal_id}", response_model=schemas.ProposalOut, summary="One proposal with its similarity matches")
def get_proposal(proposal_id: int, db: Session = Depends(get_db)):
    p = db.get(Proposal, proposal_id)
    if not p:
        raise HTTPException(404, "Proposal not found")
    return _p_out(db, p)


@coordinator.post("/proposals/{proposal_id}/decision", response_model=schemas.ProposalRow, summary="Accept, send back for revision, or reject")
def decide(proposal_id: int, data: schemas.DecisionIn, db: Session = Depends(get_db)):
    p = db.get(Proposal, proposal_id)
    if not p:
        raise HTTPException(404, "Proposal not found")
    if p.outcome is not None:
        raise HTTPException(409, "This proposal already has a decision.")
    sub = _sub(db, p.proposal_id)
    if not sub:
        raise HTTPException(409, "This proposal has no submission file.")
    reason = (data.reason or "").strip() or None
    if data.outcome != "Accepted" and not reason:
        raise HTTPException(400, "Give a reason so the group knows what to change.")
    if data.outcome == "Accepted" and p.similarity_pct is not None and float(p.similarity_pct) >= config.SIMILARITY_FLAG:
        raise HTTPException(409, f"This proposal is {float(p.similarity_pct):.0f}% similar to existing work (limit {config.SIMILARITY_FLAG:.0f}%). It cannot be accepted.")
    latest = _proposals(db, p.group_id)[-1]
    if latest.proposal_id != p.proposal_id:
        raise HTTPException(409, "Only the newest proposal of a group can be decided.")
    p.outcome = data.outcome
    sub.decision, sub.decision_reason, sub.decided_on = ("Accepted" if data.outcome == "Accepted" else "Rejected"), reason, now()
    if data.outcome == "Accepted":
        p.lock_until = date(date.today().year + config.LOCK_YEARS, date.today().month, min(date.today().day, 28))
        p.group.title = p.title
    db.flush()
    if data.outcome == "Rejected":
        rejected = db.scalar(select(func.count()).select_from(Proposal).where(Proposal.group_id == p.group_id, Proposal.outcome == "Rejected")) or 0
        if rejected >= 2 and not _deferred(db, p.group_id):
            db.add(DeferralRecord(submission_id=sub.submission_id, reason="Proposal rejected twice. The group repeats the proposal stage next semester.",
                                  deferred_on=date.today()))
    db.commit()
    return _row(db, p)


@coordinator.get("/proposals/{proposal_id}/file", summary="Download the proposal PDF")
def proposal_file(proposal_id: int, db: Session = Depends(get_db)):
    from .milestones import _file_response
    sub = _sub(db, proposal_id)
    return _file_response(sub.file_path if sub else None, os.path.basename(sub.file_path) if sub else "proposal.pdf")


def _kind(db: Session, g: FypGroup) -> str:
    return "industrial" if _industrial(db, g.group_id) else "own" if _proposals(db, g.group_id) else "none"


@coordinator.get("/documents", response_model=list[schemas.GroupDocs], summary="Turnitin checks of every group that has a project")
def documents(db: Session = Depends(get_db)):
    out = []
    for g in db.scalars(select(FypGroup).where(FypGroup.status != "Forming").order_by(FypGroup.group_code)):
        k = _kind(db, g)
        if k != "none":
            out.append(schemas.GroupDocs(group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, kind=k, checks=_checks(db, g.group_id)))
    return out


@coordinator.post("/documents", response_model=schemas.GroupDocs, status_code=201, summary="Record a Turnitin result with the checked PDF")
async def add_check(group_id: int = Form(...), document_type: str = Form(...), turnitin_pct: float = Form(..., ge=0, le=100),
                    file: UploadFile = File(...), db: Session = Depends(get_db)):
    g = db.get(FypGroup, group_id)
    if not g:
        raise HTTPException(404, "Group not found")
    if document_type not in DOC_TYPES:
        raise HTTPException(400, "Document type must be one of: " + ", ".join(DOC_TYPES))
    proj = _industrial(db, g.group_id)
    props = _proposals(db, g.group_id)
    if proj:
        if document_type == "Proposal":
            raise HTTPException(400, "Industry groups use the document type 'Project Proposal'.")
        target = dict(project_id=proj.project_id)
    elif props:
        if document_type == "Project Proposal":
            raise HTTPException(400, "Groups with their own proposal use the document type 'Proposal'.")
        sub = _sub(db, props[-1].proposal_id)
        target = dict(submission_id=sub.submission_id)
    else:
        raise HTTPException(409, "This group has no project or proposal yet.")
    if document_type in ("FYP-I Report", "Final Report") and not proj and not any(p.outcome == "Accepted" for p in props):
        raise HTTPException(409, "The group's proposal has not been accepted yet.")
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(400, "The document must be a PDF.")
    folder = os.path.join(config.UPLOAD_DIR, "docs")
    os.makedirs(folder, exist_ok=True)
    name = f"{g.group_code}_{document_type.replace(' ', '_')}_{uuid.uuid4().hex[:6]}.pdf"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    db_check = DocumentCheck(document_type=document_type, received_on=date.today(), file_path=f"uploads/docs/{name}",
                             turnitin_pct=turnitin_pct, status="Pass" if turnitin_pct <= config.TURNITIN_LIMIT else "Fail", **target)
    db.add(db_check)
    db.commit()
    return schemas.GroupDocs(group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, kind=_kind(db, g), checks=_checks(db, g.group_id))
