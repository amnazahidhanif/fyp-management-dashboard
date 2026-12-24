"""Step 7: batches, marking schemes, components and rubrics (coordinator only)."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..deps import require_role
from ..models import (Batch, Coordinator, Rubric, RubricComponent, Scheme, SchemeComponent, User)

router = APIRouter(prefix="/coordinator", tags=["Coordinator: marking setup"],
                   dependencies=[Depends(require_role("coordinator"))])

PHASES = ("FYP-I", "FYP-II")
HUNDRED = Decimal("100")


# ------------------------------------------------------------------ helpers
def _lock_reason(db: Session, scheme_id: int) -> str | None:
    """A scheme is read-only once a batch that uses it has results."""
    rows = db.execute(text(
        "SELECT DISTINCT b.batch_name FROM Batch b "
        "JOIN Student s ON s.batch_id = b.batch_id JOIN Final_result fr ON fr.student_id = s.student_id "
        "WHERE b.scheme_id = :sid ORDER BY b.batch_name"), {"sid": scheme_id}).scalars().all()
    if rows:
        return f"Results already exist for batch {', '.join(rows)}. Create a new version to change the marking rules."
    return None


def _batches_using(db: Session, scheme_id: int) -> list[str]:
    return list(db.scalars(select(Batch.batch_name).where(Batch.scheme_id == scheme_id).order_by(Batch.batch_id)))


def _batch_has_results(db: Session, batch_id: int) -> bool:
    return db.execute(text(
        "SELECT 1 FROM Student s JOIN Final_result fr ON fr.student_id = s.student_id "
        "WHERE s.batch_id = :b LIMIT 1"), {"b": batch_id}).first() is not None


def _total_weight(s: Scheme) -> Decimal:
    return sum((c.weight for c in s.components), Decimal("0"))


def _problems(s: Scheme) -> list[str]:
    out = []
    tw = _total_weight(s)
    if tw != HUNDRED:
        out.append(f"Component weights add up to {tw:g}, they must add up to 100.")
    for ph in PHASES:
        if not any(c.phase == ph for c in s.components):
            out.append(f"There is no {ph} component.")
    for c in s.components:
        for r in c.rubrics:
            if r.total_marks != c.raw_max:
                out.append(f"'{c.component_name}': rubric total {r.total_marks:g} does not match max marks {c.raw_max:g}.")
    return out


def _get_scheme(db: Session, scheme_id: int) -> Scheme:
    s = db.get(Scheme, scheme_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scheme not found")
    return s


def _editable_scheme(db: Session, scheme_id: int) -> Scheme:
    s = _get_scheme(db, scheme_id)
    reason = _lock_reason(db, scheme_id)
    if reason:
        raise HTTPException(status.HTTP_409_CONFLICT, "This scheme is read-only. " + reason)
    return s


def _get_component(db: Session, cid: int) -> SchemeComponent:
    c = db.get(SchemeComponent, cid)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Component not found")
    return c


def _detail(db: Session, s: Scheme) -> schemas.SchemeDetail:
    reason = _lock_reason(db, s.scheme_id)
    problems = _problems(s)
    comps = []
    for c in s.components:
        r = c.rubrics[0] if c.rubrics else None
        rub = None
        if r:
            rub = schemas.RubricOut(
                rubric_id=r.rubric_id, rubric_name=r.rubric_name, total_marks=float(r.total_marks),
                criteria=[schemas.CriterionOut(rubric_component_id=k.rubric_component_id, criterion_name=k.criterion_name,
                                               max_marks=float(k.max_marks), band_descriptors=k.band_descriptors)
                          for k in r.criteria])
        comps.append(schemas.ComponentOut(component_id=c.component_id, component_name=c.component_name, phase=c.phase,
                                          raw_max=float(c.raw_max), weight=float(c.weight), rubric=rub))
    return schemas.SchemeDetail(
        scheme_id=s.scheme_id, scheme_name=s.scheme_name, version_no=s.version_no, created_on=s.created_on.isoformat(),
        locked=reason is not None, locked_reason=reason, batches=_batches_using(db, s.scheme_id),
        total_weight=float(_total_weight(s)),
        phase_weights={ph: float(sum((c.weight for c in s.components if c.phase == ph), Decimal("0"))) for ph in PHASES},
        complete=not problems, problems=problems, components=comps)


def _coordinator_id(db: Session, user: User) -> int:
    cid = db.scalar(select(Coordinator.coordinator_id).where(Coordinator.user_id == user.user_id))
    if cid is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No coordinator profile for this account")
    return cid


# ------------------------------------------------------------------ batches
_BATCH_SQL = text("""
SELECT b.batch_id, b.batch_name, b.status, b.scheme_id,
       CASE WHEN sc.scheme_id IS NULL THEN NULL ELSE CONCAT(sc.scheme_name, ' v', sc.version_no) END AS scheme_label,
       (SELECT COUNT(*) FROM Student s WHERE s.batch_id = b.batch_id) AS students,
       (SELECT COUNT(*) FROM fyp_group g WHERE g.batch_id = b.batch_id) AS group_count,
       EXISTS (SELECT 1 FROM Student s JOIN Final_result fr ON fr.student_id = s.student_id
               WHERE s.batch_id = b.batch_id) AS has_results
FROM Batch b LEFT JOIN Scheme sc ON sc.scheme_id = b.scheme_id
{where} ORDER BY b.batch_id""")


def _batch_rows(db: Session, batch_id: int | None = None) -> list[schemas.BatchRow]:
    q = text(_BATCH_SQL.text.format(where="WHERE b.batch_id = :id" if batch_id else ""))
    rows = db.execute(q, {"id": batch_id} if batch_id else {}).mappings().all()
    return [schemas.BatchRow(batch_id=r["batch_id"], batch_name=r["batch_name"], status=r["status"],
                             scheme_id=r["scheme_id"], scheme_label=r["scheme_label"], students=r["students"],
                             groups=r["group_count"], has_results=bool(r["has_results"])) for r in rows]


def _check_assignable(db: Session, scheme_id: int):
    s = _get_scheme(db, scheme_id)
    problems = _problems(s)
    if problems:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "This scheme is not complete yet, so it cannot be used by a batch. " + " ".join(problems))


@router.get("/batches", response_model=list[schemas.BatchRow])
def list_batches(db: Session = Depends(get_db)):
    return _batch_rows(db)


@router.post("/batches", response_model=schemas.BatchRow, status_code=201)
def create_batch(data: schemas.BatchCreate, db: Session = Depends(get_db)):
    name = data.batch_name.strip()
    if db.scalar(select(Batch.batch_id).where(Batch.batch_name == name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A batch with this name already exists")
    if data.scheme_id is not None:
        _check_assignable(db, data.scheme_id)
    b = Batch(batch_name=name, status=data.status, scheme_id=data.scheme_id)
    db.add(b)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A batch with this name already exists")
    return _batch_rows(db, b.batch_id)[0]


@router.patch("/batches/{batch_id}", response_model=schemas.BatchRow)
def update_batch(batch_id: int, data: schemas.BatchUpdate, db: Session = Depends(get_db)):
    b = db.get(Batch, batch_id)
    if not b:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
    sent = data.model_fields_set
    if "batch_name" in sent and data.batch_name is not None:
        name = data.batch_name.strip()
        other = db.scalar(select(Batch.batch_id).where(Batch.batch_name == name, Batch.batch_id != batch_id))
        if other:
            raise HTTPException(status.HTTP_409_CONFLICT, "A batch with this name already exists")
        b.batch_name = name
    if "status" in sent and data.status is not None:
        b.status = data.status
    if "scheme_id" in sent and data.scheme_id != b.scheme_id:
        if _batch_has_results(db, batch_id):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "This batch already has results, so its marking scheme can no longer be changed.")
        if data.scheme_id is not None:
            _check_assignable(db, data.scheme_id)
        b.scheme_id = data.scheme_id
    db.commit()
    return _batch_rows(db, batch_id)[0]


# ------------------------------------------------------------------ schemes
@router.get("/schemes", response_model=list[schemas.SchemeRow])
def list_schemes(db: Session = Depends(get_db)):
    out = []
    for s in db.scalars(select(Scheme).order_by(Scheme.scheme_name, Scheme.version_no)):
        locked = _lock_reason(db, s.scheme_id) is not None
        state = "Locked" if locked else ("Ready" if not _problems(s) else "Draft")
        out.append(schemas.SchemeRow(scheme_id=s.scheme_id, scheme_name=s.scheme_name, version_no=s.version_no,
                                     created_on=s.created_on.isoformat(), batches=_batches_using(db, s.scheme_id),
                                     total_weight=float(_total_weight(s)), state=state))
    return out


@router.get("/schemes/{scheme_id}", response_model=schemas.SchemeDetail)
def scheme_detail(scheme_id: int, db: Session = Depends(get_db)):
    return _detail(db, _get_scheme(db, scheme_id))


@router.post("/schemes", response_model=schemas.SchemeDetail, status_code=201,
             summary="New scheme, or a new version when the name exists or copy_from_id is given")
def create_scheme(data: schemas.SchemeCreate, user: User = Depends(require_role("coordinator")),
                  db: Session = Depends(get_db)):
    src = _get_scheme(db, data.copy_from_id) if data.copy_from_id is not None else None
    name = (data.scheme_name or (src.scheme_name if src else "")).strip()
    if len(name) < 2:
        raise HTTPException(422, "Give the scheme a name")
    latest = db.scalar(select(Scheme.version_no).where(Scheme.scheme_name == name)
                       .order_by(Scheme.version_no.desc()).limit(1)) or 0
    s = Scheme(coordinator_id=_coordinator_id(db, user), scheme_name=name, version_no=latest + 1,
               created_on=date.today())
    if src:
        for c in src.components:
            nc = SchemeComponent(component_name=c.component_name, phase=c.phase, raw_max=c.raw_max, weight=c.weight)
            for r in c.rubrics:
                nr = Rubric(rubric_name=r.rubric_name, version_no=r.version_no, total_marks=r.total_marks)
                nr.criteria = [RubricComponent(criterion_name=k.criterion_name, max_marks=k.max_marks,
                                               band_descriptors=k.band_descriptors) for k in r.criteria]
                nc.rubrics.append(nr)
            s.components.append(nc)
    db.add(s)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This scheme name and version already exist")
    return _detail(db, s)


@router.delete("/schemes/{scheme_id}", response_model=schemas.MessageOut,
               summary="Delete an unused scheme (not used by any batch)")
def delete_scheme(scheme_id: int, db: Session = Depends(get_db)):
    s = _editable_scheme(db, scheme_id)
    used = _batches_using(db, scheme_id)
    if used:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Used by batch {', '.join(used)}. Remove it from the batch first.")
    db.delete(s)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This scheme is referenced by other data and cannot be deleted")
    return {"message": "Scheme deleted."}


# ------------------------------------------------------------------ components
def _check_weight_room(s: Scheme, new_weight: Decimal, ignore_id: int | None = None):
    others = sum((c.weight for c in s.components if c.component_id != ignore_id), Decimal("0"))
    if others + new_weight > HUNDRED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Weights cannot go above 100. The other components already use {others:g}, "
                            f"so this one can be at most {HUNDRED - others:g}.")


@router.post("/schemes/{scheme_id}/components", response_model=schemas.SchemeDetail, status_code=201)
def add_component(scheme_id: int, data: schemas.ComponentIn, db: Session = Depends(get_db)):
    s = _editable_scheme(db, scheme_id)
    _check_weight_room(s, data.weight)
    s.components.append(SchemeComponent(component_name=data.component_name.strip(), phase=data.phase,
                                        raw_max=data.raw_max, weight=data.weight))
    db.commit()
    return _detail(db, s)


@router.put("/components/{component_id}", response_model=schemas.SchemeDetail)
def update_component(component_id: int, data: schemas.ComponentIn, db: Session = Depends(get_db)):
    c = _get_component(db, component_id)
    s = _editable_scheme(db, c.scheme_id)
    _check_weight_room(s, data.weight, ignore_id=component_id)
    c.component_name, c.phase, c.raw_max, c.weight = data.component_name.strip(), data.phase, data.raw_max, data.weight
    db.commit()
    db.refresh(s)
    return _detail(db, s)


@router.delete("/components/{component_id}", response_model=schemas.SchemeDetail)
def delete_component(component_id: int, db: Session = Depends(get_db)):
    c = _get_component(db, component_id)
    s = _editable_scheme(db, c.scheme_id)
    s.components.remove(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This component is already used by marks and cannot be removed")
    return _detail(db, s)


# ------------------------------------------------------------------ rubrics
@router.put("/components/{component_id}/rubric", response_model=schemas.SchemeDetail,
            summary="Create or replace the rubric of a component")
def save_rubric(component_id: int, data: schemas.RubricIn, db: Session = Depends(get_db)):
    c = _get_component(db, component_id)
    s = _editable_scheme(db, c.scheme_id)
    total = sum((k.max_marks for k in data.criteria), Decimal("0"))
    if total != c.raw_max:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"The criteria add up to {total:g} but this component is out of {c.raw_max:g}. They must match.")
    c.rubrics.clear()
    db.flush()
    r = Rubric(rubric_name=data.rubric_name.strip(), version_no=1, total_marks=total)
    r.criteria = [RubricComponent(criterion_name=k.criterion_name.strip(), max_marks=k.max_marks,
                                  band_descriptors=(k.band_descriptors or "").strip() or None) for k in data.criteria]
    c.rubrics.append(r)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This rubric is already used by marks and cannot be replaced")
    db.refresh(s)
    return _detail(db, s)


@router.delete("/components/{component_id}/rubric", response_model=schemas.SchemeDetail)
def delete_rubric(component_id: int, db: Session = Depends(get_db)):
    c = _get_component(db, component_id)
    s = _editable_scheme(db, c.scheme_id)
    c.rubrics.clear()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This rubric is already used by marks and cannot be removed")
    db.refresh(s)
    return _detail(db, s)
