"""Step 12: panel evaluations (rubric scores), supervisor marks, results, grades and marksheets. No schema change.

How a result is built (same arithmetic as the demo data):
  phase_total = (panel/100 * Wp + supervisor/40 * Ws) / (Wp + Ws) * 100      Wp, Ws = the batch scheme's weights for that phase
  final_total = FYP-I total * (W1 / 100) + FYP-II total * (W2 / 100)         W1, W2 = sum of that phase's weights
  grade scale: A 85, A- 80, B+ 75, B 70, B- 65, C+ 60, C 55, D 50, otherwise F. Pass at 50 or more.
"""
import os
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..deps import current_user, require_role
from ..models import (Batch, Evaluation, EvaluationPermission, EvaluationScore, FinalResult, FYP1Evaluation, FYPEnrollmentII, FypGroup,
                      GroupPanel, MarksheetRecord, PanelAssignment, PanelMember, PhaseResult, RubricComponent, Rubric, SchemeComponent,
                      Student, SupervisorMark, Supervisor, User)
from ..security import now
from .groups import _memberships, _my_active
from .milestones import local_now
from .proposals import passing_report

panel = APIRouter(prefix="/panel", tags=["Panel: evaluations"])
supervisor = APIRouter(prefix="/supervisor", tags=["Supervisor: marks"], dependencies=[Depends(require_role("supervisor"))])
coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: results"], dependencies=[Depends(require_role("coordinator"))])
student = APIRouter(prefix="/student", tags=["Student: results"], dependencies=[Depends(require_role("student"))])

PHASE = {1: "FYP-I", 2: "FYP-II"}
D = lambda v: Decimal(str(round(float(v), 2)))


def grade_for(total) -> str:
    t = float(total)
    for cut, g in [(85, "A"), (80, "A-"), (75, "B+"), (70, "B"), (65, "B-"), (60, "C+"), (55, "C"), (50, "D")]:
        if t >= cut:
            return g
    return "F"


# ------------------------------------------------------------------ scheme and members
def _components(db: Session, g: FypGroup, phase: int):
    """(panel component, supervisor component) of the batch's scheme for this phase."""
    sid = g.batch.scheme_id
    if not sid:
        raise HTTPException(409, "This group's batch has no marking scheme yet.")
    rows = list(db.scalars(select(SchemeComponent).where(SchemeComponent.scheme_id == sid, SchemeComponent.phase == PHASE[phase])))
    p = next((c for c in rows if "Panel" in c.component_name), None)
    s = next((c for c in rows if "Supervisor" in c.component_name), None)
    if not p or not s:
        raise HTTPException(409, "The marking scheme has no panel and supervisor components for this phase.")
    return p, s


def _criteria(db: Session, comp: SchemeComponent) -> list[RubricComponent]:
    r = db.scalar(select(Rubric).where(Rubric.component_id == comp.component_id).order_by(Rubric.version_no.desc()).limit(1))
    if not r:
        raise HTTPException(409, "The panel component has no rubric.")
    return list(db.scalars(select(RubricComponent).where(RubricComponent.rubric_id == r.rubric_id).order_by(RubricComponent.rubric_component_id)))


def _students(db: Session, group_id: int):
    return [(s, u) for _, s, u in _memberships(db, group_id, "Active")]


def _phase_weights(db: Session, g: FypGroup, phase: int) -> tuple[float, float]:
    p, s = _components(db, g, phase)
    return float(p.weight), float(s.weight)


def _final(db: Session, student_id: int) -> FinalResult:
    fr = db.scalar(select(FinalResult).where(FinalResult.student_id == student_id))
    if not fr:
        fr = FinalResult(student_id=student_id)
        db.add(fr)
        db.flush()
    return fr


def _pr(db: Session, student_id: int, phase: int) -> PhaseResult:
    fr = _final(db, student_id)
    pr = db.scalar(select(PhaseResult).where(PhaseResult.final_result_id == fr.final_result_id, PhaseResult.phase == PHASE[phase]))
    if not pr:
        pr = PhaseResult(final_result_id=fr.final_result_id, phase=PHASE[phase])
        db.add(pr)
        db.flush()
    return pr


def _eval_for(db: Session, group_id: int, phase: int) -> Evaluation | None:
    return db.scalar(select(Evaluation).join(GroupPanel, GroupPanel.group_panel_id == Evaluation.group_panel_id)
                     .where(GroupPanel.group_id == group_id, Evaluation.phase == phase))


def _enrollment(db: Session, group_id: int) -> FYPEnrollmentII | None:
    return db.scalar(select(FYPEnrollmentII).where(FYPEnrollmentII.group_id == group_id).order_by(FYPEnrollmentII.enrollment_id.desc()).limit(1))


def _recompute(db: Session, g: FypGroup, phase: int, only_when_scored: bool = True):
    """Refresh Phase_result totals of every member from stored scores and the supervisor mark."""
    wp, ws = _phase_weights(db, g, phase)
    ev = _eval_for(db, g.group_id, phase)
    panel_totals = []
    for s, _ in _students(db, g.group_id):
        pr = _pr(db, s.student_id, phase)
        scored = ev is not None and ev.state in ("Submitted", "Locked")
        e100 = db.scalar(select(func.sum(EvaluationScore.marks_obtained)).where(EvaluationScore.phase_result_id == pr.phase_result_id))
        sm = db.scalar(select(SupervisorMark.marks_obtained).where(SupervisorMark.student_id == s.student_id, SupervisorMark.phase == PHASE[phase]))
        pr.evaluation_total_100 = D(e100) if e100 is not None else None
        pr.supervisor_mark_40 = sm
        pr.phase_total = D((float(e100) / 100 * wp + float(sm) / 40 * ws) / (wp + ws) * 100) if (scored and e100 is not None and sm is not None) else None
        if scored and e100 is not None:
            panel_totals.append(float(e100))
    if ev is not None and panel_totals:
        ev.total_marks = D(sum(panel_totals) / len(panel_totals))
        f1 = db.scalar(select(FYP1Evaluation).where(FYP1Evaluation.evaluation_id == ev.evaluation_id))
        if f1 and phase == 1:
            f1.evaluation_score_100 = ev.total_marks


# ------------------------------------------------------------------ panel chair
def _my_member(db: Session, user: User) -> PanelMember:
    pm = db.scalar(select(PanelMember).where(PanelMember.user_id == user.user_id))
    if not pm:
        raise HTTPException(403, "You are not a panel member")
    return pm


def _is_chair(db: Session, pm: PanelMember, panel_id: int) -> bool:
    first = db.scalar(select(PanelAssignment.panel_member_id).where(PanelAssignment.panel_id == panel_id).order_by(PanelAssignment.assignment_id).limit(1))
    return first == pm.panel_member_id


def _permission(db: Session, pm: PanelMember) -> EvaluationPermission | None:
    return db.scalar(select(EvaluationPermission).where(EvaluationPermission.panel_member_id == pm.panel_member_id,
                                                        EvaluationPermission.status == "Active").order_by(EvaluationPermission.permission_id.desc()).limit(1))


def _gp(db: Session, group_panel_id: int, pm: PanelMember) -> GroupPanel:
    gp = db.get(GroupPanel, group_panel_id)
    if not gp or not db.scalar(select(PanelAssignment.assignment_id).where(PanelAssignment.panel_id == gp.panel_id,
                                                                           PanelAssignment.panel_member_id == pm.panel_member_id)):
        raise HTTPException(404, "That group is not on one of your panels.")
    return gp


def _gate(db: Session, g: FypGroup, phase: int) -> tuple[str | None, int | None]:
    """(message why marks cannot be entered yet, doc_check_id for phase 1)."""
    if g.supervisor_id is None or g.status not in ("Active",):
        return "The group has no active supervisor yet.", None
    if phase == 1:
        dc = passing_report(db, g.group_id, "FYP-I Report")
        return (None, dc) if dc else ("The FYP-I report has not passed the Turnitin check (17% or less).", None)
    f1 = _eval_for(db, g.group_id, 1)
    enr = _enrollment(db, g.group_id)
    if not f1 or f1.state != "Locked" or not enr:
        return "The group has not been enrolled in FYP-II (FYP-I evaluation must be locked with a pass).", None
    if enr.status != "Ongoing":
        return "FYP-II is already completed for this group.", None
    return None, None


def _form(db: Session, gp: GroupPanel, phase: int, pm: PanelMember) -> dict:
    g = gp.group
    pcomp, _ = _components(db, g, phase)
    crit = _criteria(db, pcomp)
    ev = _eval_for(db, g.group_id, phase)
    studs = _students(db, g.group_id)
    scores: dict = {}
    sup: dict = {}
    for s, _ in studs:
        pr = db.scalar(select(PhaseResult).join(FinalResult, FinalResult.final_result_id == PhaseResult.final_result_id)
                       .where(FinalResult.student_id == s.student_id, PhaseResult.phase == PHASE[phase]))
        scores[str(s.student_id)] = {}
        if pr and ev:
            for sc in db.scalars(select(EvaluationScore).where(EvaluationScore.phase_result_id == pr.phase_result_id)):
                scores[str(s.student_id)][str(sc.rubric_component_id)] = {"marks": float(sc.marks_obtained), "comment": sc.comment}
        sm = db.scalar(select(SupervisorMark.marks_obtained).where(SupervisorMark.student_id == s.student_id, SupervisorMark.phase == PHASE[phase]))
        sup[str(s.student_id)] = float(sm) if sm is not None else None
    msg, _ = _gate(db, g, phase)
    chair = _is_chair(db, pm, gp.panel_id)
    perm = _permission(db, pm)
    state = ev.state if ev else None
    editable = chair and perm is not None and msg is None and state in (None, "Draft")
    return dict(group_panel_id=gp.group_panel_id, group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, phase=phase,
                panel_name=gp.panel.panel_name, state=state, is_chair=chair, has_permission=perm is not None, editable=editable,
                blocked=msg, comments=ev.comments if ev else None,
                members=[{"student_id": s.student_id, "name": u.full_name, "reg_no": s.reg_no} for s, u in studs],
                criteria=[{"rubric_component_id": c.rubric_component_id, "name": c.criterion_name, "max_marks": float(c.max_marks)} for c in crit],
                scores=scores, supervisor_marks=sup, panel_total=float(ev.total_marks) if ev and ev.total_marks is not None else None)


@panel.get("/evaluations", summary="Groups on my panels and where their evaluations stand")
def my_evaluations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    pm = _my_member(db, user)
    perm = _permission(db, pm)
    rows = []
    for a in db.scalars(select(PanelAssignment).where(PanelAssignment.panel_member_id == pm.panel_member_id)):
        for gp in db.scalars(select(GroupPanel).where(GroupPanel.panel_id == a.panel_id).order_by(GroupPanel.group_panel_id)):
            e1, e2 = _eval_for(db, gp.group_id, 1), _eval_for(db, gp.group_id, 2)
            rows.append(dict(group_panel_id=gp.group_panel_id, panel_name=gp.panel.panel_name, group_code=gp.group.group_code,
                             batch_name=gp.group.batch.batch_name, is_chair=_is_chair(db, pm, gp.panel_id),
                             phase1=e1.state if e1 else None, phase2=e2.state if e2 else None,
                             phase1_blocked=_gate(db, gp.group, 1)[0], phase2_blocked=_gate(db, gp.group, 2)[0]))
    return dict(permission="Active" if perm else "None", groups=rows)


@panel.get("/evaluations/{group_panel_id}/{phase}", summary="The marking form for one group and phase")
def get_form(group_panel_id: int, phase: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if phase not in (1, 2):
        raise HTTPException(404, "Phase must be 1 or 2")
    pm = _my_member(db, user)
    return _form(db, _gp(db, group_panel_id, pm), phase, pm)


class ScoreIn(BaseModel):
    student_id: int
    rubric_component_id: int
    marks_obtained: float = Field(ge=0)
    comment: str | None = Field(default=None, max_length=255)


class EvalIn(BaseModel):
    comments: str | None = Field(default=None, max_length=2000)
    scores: list[ScoreIn]


def _authorise(db: Session, user: User, group_panel_id: int, phase: int):
    if phase not in (1, 2):
        raise HTTPException(404, "Phase must be 1 or 2")
    pm = _my_member(db, user)
    gp = _gp(db, group_panel_id, pm)
    if not _is_chair(db, pm, gp.panel_id):
        raise HTTPException(403, "Only the panel chair (first member of the panel) enters the panel's marks.")
    perm = _permission(db, pm)
    if not perm:
        raise HTTPException(403, "You have no active evaluation permission. Ask the coordinator.")
    msg, dc = _gate(db, gp.group, phase)
    if msg:
        raise HTTPException(409, msg)
    return pm, gp, perm, dc


def _ensure_eval(db: Session, gp: GroupPanel, phase: int, perm: EvaluationPermission, dc: int | None) -> Evaluation:
    ev = _eval_for(db, gp.group_id, phase)
    if ev:
        if ev.group_panel_id != gp.group_panel_id:
            raise HTTPException(409, "This group is evaluated through another of its panels.")
        if ev.state not in ("Draft",):
            raise HTTPException(409, f"This evaluation is {ev.state.lower()} and can no longer be changed.")
        ev.permission_id = perm.permission_id
        return ev
    ev = Evaluation(group_panel_id=gp.group_panel_id, permission_id=perm.permission_id, doc_check_id=dc if phase == 1 else None, phase=phase,
                    eval_date=gp.panel.eval_date or date.today(), state="Draft")
    db.add(ev)
    db.flush()
    if phase == 1:
        db.add(FYP1Evaluation(evaluation_id=ev.evaluation_id))
    else:
        enr = _enrollment(db, gp.group_id)
        enr.evaluation_id = ev.evaluation_id
    db.flush()
    return ev


def _save(db: Session, gp: GroupPanel, phase: int, ev: Evaluation, data: EvalIn):
    g = gp.group
    pcomp, _ = _components(db, g, phase)
    crit = {c.rubric_component_id: c for c in _criteria(db, pcomp)}
    members = {s.student_id for s, _ in _students(db, g.group_id)}
    f1 = db.scalar(select(FYP1Evaluation).where(FYP1Evaluation.evaluation_id == ev.evaluation_id)) if phase == 1 else None
    enr = _enrollment(db, g.group_id) if phase == 2 else None
    for sc in data.scores:
        if sc.student_id not in members:
            raise HTTPException(400, "A score is for a student who is not an active member of this group.")
        c = crit.get(sc.rubric_component_id)
        if not c:
            raise HTTPException(400, "A score is for a criterion that is not in this phase's rubric.")
        if sc.marks_obtained > float(c.max_marks):
            raise HTTPException(400, f"'{c.criterion_name}' is out of {float(c.max_marks):g}; {sc.marks_obtained:g} is too high.")
        pr = _pr(db, sc.student_id, phase)
        row = db.scalar(select(EvaluationScore).where(EvaluationScore.phase_result_id == pr.phase_result_id,
                                                      EvaluationScore.rubric_component_id == sc.rubric_component_id))
        if row:
            row.marks_obtained, row.comment = D(sc.marks_obtained), sc.comment
        else:
            db.add(EvaluationScore(rubric_component_id=sc.rubric_component_id, fyp1_eval_id=f1.fyp1_eval_id if f1 else None,
                                   enrollment_id=enr.enrollment_id if enr else None, phase_result_id=pr.phase_result_id,
                                   marks_obtained=D(sc.marks_obtained), comment=sc.comment))
    ev.comments = (data.comments or "").strip() or None
    db.flush()


@panel.put("/evaluations/{group_panel_id}/{phase}", summary="Save the marks as a draft")
def save_draft(group_panel_id: int, phase: int, data: EvalIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pm, gp, perm, dc = _authorise(db, user, group_panel_id, phase)
    ev = _ensure_eval(db, gp, phase, perm, dc)
    _save(db, gp, phase, ev, data)
    db.commit()
    return _form(db, gp, phase, pm)


@panel.post("/evaluations/{group_panel_id}/{phase}/submit", summary="Submit the marks to the coordinator")
def submit_eval(group_panel_id: int, phase: int, data: EvalIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pm, gp, perm, dc = _authorise(db, user, group_panel_id, phase)
    ev = _ensure_eval(db, gp, phase, perm, dc)
    if data:
        _save(db, gp, phase, ev, data)
    form = _form(db, gp, phase, pm)
    missing = [m["name"] for m in form["members"] for c in form["criteria"] if str(c["rubric_component_id"]) not in form["scores"][str(m["student_id"])]]
    if missing:
        raise HTTPException(400, f"Every student needs a mark for every criterion. Missing for: {', '.join(sorted(set(missing)))}.")
    ev.state = "Submitted"
    ev.eval_date = gp.panel.eval_date or date.today()
    db.flush()
    _recompute(db, gp.group, phase)
    db.commit()
    return _form(db, gp, phase, pm)


# ------------------------------------------------------------------ supervisor marks (out of 40, per student)
class SupMarkIn(BaseModel):
    student_id: int
    marks_obtained: float = Field(ge=0, le=40)
    remarks: str | None = Field(default=None, max_length=500)


class SupMarksIn(BaseModel):
    marks: list[SupMarkIn]


def _sup_group(db: Session, user: User, group_id: int) -> tuple[Supervisor, FypGroup]:
    sp = db.scalar(select(Supervisor).where(Supervisor.user_id == user.user_id))
    g = db.get(FypGroup, group_id)
    if not sp or not g or g.supervisor_id != sp.supervisor_id:
        raise HTTPException(404, "Group not found among your groups")
    return sp, g


def _sup_view(db: Session, g: FypGroup, phase: int) -> dict:
    ev = _eval_for(db, g.group_id, phase)
    rows = []
    for s, u in _students(db, g.group_id):
        m = db.scalar(select(SupervisorMark).where(SupervisorMark.student_id == s.student_id, SupervisorMark.phase == PHASE[phase]))
        rows.append(dict(student_id=s.student_id, name=u.full_name, reg_no=s.reg_no, marks_obtained=float(m.marks_obtained) if m else None,
                         remarks=m.remarks if m else None))
    msg = None
    if phase == 2 and not _enrollment(db, g.group_id):
        msg = "The group is not enrolled in FYP-II yet."
    return dict(group_id=g.group_id, group_code=g.group_code, phase=phase, rows=rows, blocked=msg,
                locked=bool(ev and ev.state == "Locked"))


@supervisor.get("/groups/{group_id}/marks/{phase}", summary="My marks (out of 40) for each student of a group")
def get_sup_marks(group_id: int, phase: int, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    if phase not in (1, 2):
        raise HTTPException(404, "Phase must be 1 or 2")
    _, g = _sup_group(db, user, group_id)
    return _sup_view(db, g, phase)


@supervisor.put("/groups/{group_id}/marks/{phase}", summary="Enter or change my marks")
def put_sup_marks(group_id: int, phase: int, data: SupMarksIn, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    if phase not in (1, 2):
        raise HTTPException(404, "Phase must be 1 or 2")
    sp, g = _sup_group(db, user, group_id)
    view = _sup_view(db, g, phase)
    if g.status != "Active":
        raise HTTPException(409, "Marks can only be entered for active groups.")
    if view["blocked"]:
        raise HTTPException(409, view["blocked"])
    if view["locked"]:
        raise HTTPException(409, "The evaluation is locked, so supervisor marks can no longer change.")
    members = {r["student_id"] for r in view["rows"]}
    for m in data.marks:
        if m.student_id not in members:
            raise HTTPException(400, "A mark is for a student who is not an active member of this group.")
        row = db.scalar(select(SupervisorMark).where(SupervisorMark.student_id == m.student_id, SupervisorMark.phase == PHASE[phase]))
        if row:
            row.marks_obtained, row.remarks, row.entered_on, row.supervisor_id = D(m.marks_obtained), (m.remarks or "").strip() or None, now(), sp.supervisor_id
        else:
            db.add(SupervisorMark(supervisor_id=sp.supervisor_id, student_id=m.student_id, phase=PHASE[phase], marks_obtained=D(m.marks_obtained),
                                  remarks=(m.remarks or "").strip() or None, entered_on=now()))
    db.flush()
    _recompute(db, g, phase)
    db.commit()
    return _sup_view(db, g, phase)


# ------------------------------------------------------------------ coordinator: lock, results, marksheets
def _eval_row(db: Session, ev: Evaluation) -> dict:
    g = ev.group_panel.group
    members = _students(db, g.group_id)
    prs = []
    for s, _ in members:
        prs.append(db.scalar(select(PhaseResult).join(FinalResult, FinalResult.final_result_id == PhaseResult.final_result_id)
                             .where(FinalResult.student_id == s.student_id, PhaseResult.phase == PHASE[ev.phase])))
    totals = [p.phase_total for p in prs if p and p.phase_total is not None]
    return dict(evaluation_id=ev.evaluation_id, group_id=g.group_id, group_code=g.group_code, batch_name=g.batch.batch_name, phase=ev.phase,
                panel_name=ev.group_panel.panel.panel_name, state=ev.state, panel_total=float(ev.total_marks) if ev.total_marks is not None else None,
                members=len(members), supervisor_marks_in=sum(1 for p in prs if p and p.supervisor_mark_40 is not None),
                ready=ev.state == "Submitted" and len(totals) == len(members) and len(members) > 0,
                average=round(sum(float(t) for t in totals) / len(totals), 2) if totals else None)


@coordinator.get("/evaluations", summary="All evaluations and their state")
def list_evaluations(db: Session = Depends(get_db)):
    return [_eval_row(db, e) for e in db.scalars(select(Evaluation).order_by(Evaluation.evaluation_id.desc()))]


@coordinator.post("/evaluations/{evaluation_id}/return", summary="Send a submitted evaluation back to the panel chair")
def return_eval(evaluation_id: int, db: Session = Depends(get_db)):
    ev = db.get(Evaluation, evaluation_id)
    if not ev:
        raise HTTPException(404, "Evaluation not found")
    if ev.state != "Submitted":
        raise HTTPException(409, "Only a submitted evaluation can be sent back.")
    ev.state = "Draft"
    db.flush()
    _recompute(db, ev.group_panel.group, ev.phase)
    db.commit()
    return _eval_row(db, ev)


@coordinator.post("/evaluations/{evaluation_id}/lock", summary="Lock an evaluation and publish its result")
def lock_eval(evaluation_id: int, db: Session = Depends(get_db)):
    ev = db.get(Evaluation, evaluation_id)
    if not ev:
        raise HTTPException(404, "Evaluation not found")
    if ev.state != "Submitted":
        raise HTTPException(409, "Only a submitted evaluation can be locked.")
    g = ev.group_panel.group
    _recompute(db, g, ev.phase)
    row = _eval_row(db, ev)
    if not row["ready"]:
        raise HTTPException(409, f"The supervisor has marked {row['supervisor_marks_in']} of {row['members']} students. All supervisor marks are needed before locking.")
    ev.state = "Locked"
    members = _students(db, g.group_id)
    if ev.phase == 1:
        totals = []
        for s, _ in members:
            pr = _pr(db, s.student_id, 1)
            totals.append(float(pr.phase_total))
            _final(db, s.student_id).fyp1_total = pr.phase_total
        progresses = sum(totals) / len(totals) >= 50
        f1 = db.scalar(select(FYP1Evaluation).where(FYP1Evaluation.evaluation_id == ev.evaluation_id))
        f1.progress_decision = "Progresses to FYP-II" if progresses else "Does not progress"
        f1.remarks = "Group meets the FYP-I requirements." if progresses else "Group did not reach the FYP-I pass mark; must repeat."
        if progresses:
            db.add(FYPEnrollmentII(group_id=g.group_id, evaluation_id=None, fyp1_eval_id=f1.fyp1_eval_id, enrolled_on=date.today(), status="Ongoing"))
        else:
            for s, _ in members:
                fr = _final(db, s.student_id)
                fr.grade, fr.result_status = "F", "Fail"
    else:
        w1 = sum(_phase_weights(db, g, 1))
        w2 = sum(_phase_weights(db, g, 2))
        for s, _ in members:
            fr = _final(db, s.student_id)
            p2 = _pr(db, s.student_id, 2)
            fr.fyp2_total = p2.phase_total
            fr.final_total = D(float(fr.fyp1_total) * w1 / 100 + float(p2.phase_total) * w2 / 100)
            fr.grade = grade_for(fr.final_total)
            fr.result_status = "Pass" if float(fr.final_total) >= 50 else "Fail"
        enr = _enrollment(db, g.group_id)
        enr.status = "Completed"
        g.status = "Completed"
    db.commit()
    return _eval_row(db, ev)


def _result_row(db: Session, s: Student, u: User, g: FypGroup | None) -> dict:
    fr = db.scalar(select(FinalResult).where(FinalResult.student_id == s.student_id))
    ms = db.scalar(select(MarksheetRecord).where(MarksheetRecord.student_id == s.student_id).order_by(MarksheetRecord.marksheet_id.desc()).limit(1))
    done = bool(fr and fr.result_status)
    return dict(student_id=s.student_id, name=u.full_name, reg_no=s.reg_no, group_code=g.group_code if g else None, batch_name=s.batch.batch_name,
                fyp1_total=float(fr.fyp1_total) if fr and fr.fyp1_total is not None else None,
                fyp2_total=float(fr.fyp2_total) if fr and fr.fyp2_total is not None else None,
                final_total=float(fr.final_total) if fr and fr.final_total is not None else None,
                grade=fr.grade if fr else None, result_status=fr.result_status if fr else None,
                can_issue=done, marksheet_issued=str(ms.issued_on) if ms else None)


@coordinator.get("/results", summary="Final results of students")
def list_results(batch_id: int | None = None, db: Session = Depends(get_db)):
    q = select(FinalResult, Student, User).join(Student, Student.student_id == FinalResult.student_id).join(User, User.user_id == Student.user_id)
    if batch_id:
        q = q.where(Student.batch_id == batch_id)
    out = []
    for fr, s, u in db.execute(q.order_by(Student.batch_id, Student.reg_no)).all():
        gm = _student_group(db, s.student_id)
        out.append(_result_row(db, s, u, gm))
    return out


def _student_group(db: Session, student_id: int) -> FypGroup | None:
    row = _my_active(db, student_id)
    return row[1] if row else None


def _pdf(lines: list[tuple[str, int]]) -> bytes:
    """A one-page PDF using the built-in Helvetica font (no library needed)."""
    esc = lambda t: t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode("latin-1")
    y, ops = 790, []
    for text, size in lines:
        ops.append(f"BT /F1 {size} Tf 56 {y} Td ({esc(text)}) Tj ET")
        y -= size + 10
    stream = "\n".join(ops).encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


@coordinator.post("/results/{student_id}/marksheet", summary="Issue the marksheet of a student whose result is final")
def issue_marksheet(student_id: int, db: Session = Depends(get_db)):
    s = db.get(Student, student_id)
    fr = db.scalar(select(FinalResult).where(FinalResult.student_id == student_id))
    if not s or not fr:
        raise HTTPException(404, "No result for this student")
    if not fr.result_status:
        raise HTTPException(409, "The result is not final yet. FYP-II must be evaluated and locked first.")
    u = db.get(User, s.user_id)
    g = _student_group(db, student_id) or db.scalar(select(FypGroup).where(FypGroup.status == "Completed").limit(0))
    lines = [("FYP Management System", 20), ("Final Year Project Marksheet", 14), ("", 10), (f"Name: {u.full_name}", 12), (f"Registration no: {s.reg_no}", 12),
             (f"Batch: {s.batch.batch_name}", 12), (f"Group: {g.group_code if g else '-'}", 12), (f"Project: {(g.title if g else None) or '-'}", 12), ("", 10),
             (f"FYP-I total: {float(fr.fyp1_total):.2f}" if fr.fyp1_total is not None else "FYP-I total: -", 12),
             (f"FYP-II total: {float(fr.fyp2_total):.2f}" if fr.fyp2_total is not None else "FYP-II total: -", 12),
             (f"Final total: {float(fr.final_total):.2f}" if fr.final_total is not None else "Final total: -", 12),
             (f"Grade: {fr.grade}", 14), (f"Result: {fr.result_status}", 14), ("", 10), (f"Issued on {date.today()}", 10)]
    folder = os.path.join(config.UPLOAD_DIR, "marksheets")
    os.makedirs(folder, exist_ok=True)
    name = f"{s.reg_no.replace('/', '-')}_{uuid.uuid4().hex[:6]}.pdf"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(_pdf(lines))
    db.add(MarksheetRecord(student_id=student_id, final_result_id=fr.final_result_id, issued_on=date.today(), file_path=f"uploads/marksheets/{name}"))
    db.commit()
    return _result_row(db, s, u, g)


def _marksheet_file(db: Session, student_id: int):
    ms = db.scalar(select(MarksheetRecord).where(MarksheetRecord.student_id == student_id).order_by(MarksheetRecord.marksheet_id.desc()).limit(1))
    path = os.path.join(os.path.dirname(config.UPLOAD_DIR), ms.file_path) if ms else None
    if not ms or not os.path.isfile(path):
        raise HTTPException(404, "No marksheet file (demo data has none).")
    return FileResponse(path, media_type="application/pdf", filename="marksheet.pdf")


@coordinator.get("/results/{student_id}/marksheet", summary="Download a student's marksheet")
def get_marksheet(student_id: int, db: Session = Depends(get_db)):
    return _marksheet_file(db, student_id)


# ------------------------------------------------------------------ student
def _me(db: Session, user: User) -> Student:
    s = db.scalar(select(Student).where(Student.user_id == user.user_id))
    if not s:
        raise HTTPException(403, "No student profile for this account")
    return s


@student.get("/results", summary="My marks. Phases show only after the coordinator has locked them.")
def my_results(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = _me(db, user)
    fr = db.scalar(select(FinalResult).where(FinalResult.student_id == s.student_id))
    g = _student_group(db, s.student_id)
    ms = db.scalar(select(MarksheetRecord).where(MarksheetRecord.student_id == s.student_id).limit(1))
    phases = []
    for ph in (1, 2):
        pr = db.scalar(select(PhaseResult).join(FinalResult, FinalResult.final_result_id == PhaseResult.final_result_id)
                       .where(FinalResult.student_id == s.student_id, PhaseResult.phase == PHASE[ph])) if fr else None
        ev = _eval_for(db, g.group_id, ph) if g else None
        if pr and ev and ev.state == "Locked":
            phases.append(dict(phase=PHASE[ph], panel_100=float(pr.evaluation_total_100), supervisor_40=float(pr.supervisor_mark_40), total=float(pr.phase_total)))
        else:
            phases.append(dict(phase=PHASE[ph], panel_100=None, supervisor_40=None, total=None,
                               note="Marks entered, waiting for the coordinator to publish." if ev and ev.state in ("Submitted", "Draft") else "Not evaluated yet."))
    done = bool(fr and fr.result_status)
    return dict(group_code=g.group_code if g else None, phases=phases, final_total=float(fr.final_total) if done and fr.final_total is not None else None,
                grade=fr.grade if done else None, result_status=fr.result_status if done else None, marksheet=ms is not None)


@student.get("/marksheet", summary="Download my marksheet")
def my_marksheet(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    return _marksheet_file(db, _me(db, user).student_id)
