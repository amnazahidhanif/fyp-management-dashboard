"""Step 9a: credit-hour eligibility. Student submits hours + transcript, coordinator verifies."""
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import require_role
from ..models import Batch, GroupMembership, Registration, ResultRecord, Student, User
from ..security import now

student = APIRouter(prefix="/student", tags=["Student: eligibility"], dependencies=[Depends(require_role("student"))])
coordinator = APIRouter(prefix="/coordinator", tags=["Coordinator: eligibility"],
                        dependencies=[Depends(require_role("coordinator"))])


def credit_status(earned: int) -> str:
    return "Pass" if earned >= config.MIN_CREDITS else "Fail"


def student_of(db: Session, user: User) -> Student:
    s = db.scalar(select(Student).where(Student.user_id == user.user_id))
    if not s:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No student profile for this account")
    return s


def latest_record(db: Session, student_id: int):
    """(Result_record, newest Registration) or None."""
    rr = db.scalar(select(ResultRecord).where(ResultRecord.student_id == student_id).order_by(ResultRecord.result_id.desc()).limit(1))
    if not rr:
        return None
    reg = db.scalar(select(Registration).where(Registration.result_id == rr.result_id).order_by(Registration.registration_id.desc()).limit(1))
    return (rr, reg) if reg else None


def is_approved(reg: Registration | None) -> bool:
    return bool(reg and reg.status == "Approved" and reg.eligibility_status == "Eligible")


def has_active_group(db: Session, student_id: int) -> bool:
    return db.scalar(
        select(GroupMembership.membership_id).join(Registration, Registration.registration_id == GroupMembership.registration_id)
        .join(ResultRecord, ResultRecord.result_id == Registration.result_id)
        .where(ResultRecord.student_id == student_id, GroupMembership.status == "Active").limit(1)) is not None


def _state(rr: ResultRecord | None, reg: Registration | None) -> tuple[str, str]:
    if rr is None:
        return "not_submitted", f"Enter your credit hours and upload your transcript. You need at least {config.MIN_CREDITS} earned credit hours."
    if rr.verified != "Yes":
        return "waiting_verification", "Submitted. Waiting for the coordinator to verify your transcript."
    if is_approved(reg):
        return "approved", "You are eligible. You can now create or join a group."
    return "not_eligible", (f"You have {rr.credit_hours_earned} earned credit hours but {config.MIN_CREDITS} are needed. "
                            "If the numbers are wrong, correct them and submit again.")


def _view(db: Session, s: Student) -> schemas.EligibilityOut:
    rec = latest_record(db, s.student_id)
    rr, reg = rec if rec else (None, None)
    state, msg = _state(rr, reg)
    locked = state == "approved"
    return schemas.EligibilityOut(
        state=state, message=msg, min_credits=config.MIN_CREDITS,
        total_credit_hours=rr.total_credit_hours if rr else None, credit_hours_earned=rr.credit_hours_earned if rr else None,
        credit_check_status=rr.credit_check_status if rr else None, verified=rr.verified if rr else None,
        transcript_uploaded=bool(rr and rr.transcript_file.startswith("uploads/")),
        can_submit=not locked)


@student.get("/eligibility", response_model=schemas.EligibilityOut)
def my_eligibility(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    return _view(db, student_of(db, user))


@student.post("/eligibility", response_model=schemas.EligibilityOut, summary="Submit credit hours and a transcript PDF")
async def submit_eligibility(total_credit_hours: int = Form(..., ge=1, le=400), credit_hours_earned: int = Form(..., ge=0, le=400),
                             transcript: UploadFile | None = File(default=None),
                             user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    s = student_of(db, user)
    if credit_hours_earned > total_credit_hours:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Earned credit hours cannot be more than the total credit hours.")
    rec = latest_record(db, s.student_id)
    if rec and (is_approved(rec[1]) or has_active_group(db, s.student_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Your eligibility is already approved, so it cannot be changed.")

    path = None
    if transcript is not None and transcript.filename:
        data = await transcript.read(config.MAX_UPLOAD_BYTES + 1)
        if len(data) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(413, "The file is larger than 5 MB.")
        if not data.startswith(b"%PDF-"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The transcript must be a PDF file.")
        os.makedirs(os.path.join(config.UPLOAD_DIR, "transcripts"), exist_ok=True)
        name = f"{s.student_id}_{uuid.uuid4().hex[:10]}.pdf"
        with open(os.path.join(config.UPLOAD_DIR, "transcripts", name), "wb") as f:
            f.write(data)
        path = f"uploads/transcripts/{name}"
    elif rec is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please upload your transcript as a PDF.")

    stat = credit_status(credit_hours_earned)
    elig = "Eligible" if stat == "Pass" else "Not eligible"
    if rec is None:
        rr = ResultRecord(student_id=s.student_id, transcript_file=path, total_credit_hours=total_credit_hours,
                          credit_hours_earned=credit_hours_earned, credit_check_status=stat, verified="No")
        db.add(rr)
        db.flush()
        db.add(Registration(result_id=rr.result_id, deferral_id=None, semester=6, eligibility_status=elig,
                            status="Draft", registered_on=now()))
    else:
        rr, reg = rec
        if path:
            rr.transcript_file = path
        rr.total_credit_hours, rr.credit_hours_earned = total_credit_hours, credit_hours_earned
        rr.credit_check_status, rr.verified = stat, "No"
        reg.eligibility_status, reg.status, reg.registered_on = elig, "Draft", now()
    db.commit()
    return _view(db, s)


# ------------------------------------------------------------------ coordinator
def _row(db: Session, rr: ResultRecord, reg: Registration) -> schemas.EligibilityRow:
    st = rr.student
    return schemas.EligibilityRow(
        result_id=rr.result_id, student_name=st.user.full_name, email=st.user.email, reg_no=st.reg_no,
        batch_name=st.batch.batch_name, total_credit_hours=rr.total_credit_hours, credit_hours_earned=rr.credit_hours_earned,
        credit_check_status=rr.credit_check_status, verified=rr.verified, registration_status=reg.status,
        eligibility_status=reg.eligibility_status, has_file=_file_path(rr) is not None,
        in_group=has_active_group(db, st.student_id))


def _file_path(rr: ResultRecord) -> str | None:
    if not rr.transcript_file.startswith("uploads/"):
        return None
    full = os.path.join(os.path.dirname(config.UPLOAD_DIR), rr.transcript_file)
    base = os.path.realpath(config.UPLOAD_DIR)
    full = os.path.realpath(full)
    return full if full.startswith(base + os.sep) and os.path.isfile(full) else None


@coordinator.get("/eligibility", response_model=list[schemas.EligibilityRow])
def list_eligibility(filter: str = "pending", db: Session = Depends(get_db)):
    if filter not in ("pending", "all"):
        raise HTTPException(422, "filter must be pending or all")
    out = []
    for st in db.scalars(select(Student).order_by(Student.student_id)):
        rec = latest_record(db, st.student_id)
        if not rec:
            continue
        rr, reg = rec
        if filter == "pending" and rr.verified == "Yes":
            continue
        out.append(_row(db, rr, reg))
    return out


def _record(db: Session, result_id: int):
    rr = db.get(ResultRecord, result_id)
    if not rr:
        raise HTTPException(404, "Record not found")
    reg = db.scalar(select(Registration).where(Registration.result_id == result_id).order_by(Registration.registration_id.desc()).limit(1))
    return rr, reg


@coordinator.post("/eligibility/{result_id}/verify", response_model=schemas.EligibilityRow,
                  summary="Verify the transcript (optionally correcting the credit hours)")
def verify(result_id: int, data: schemas.VerifyIn | None = None, db: Session = Depends(get_db)):
    rr, reg = _record(db, result_id)
    if has_active_group(db, rr.student_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "This student is already in a group, so the record is locked.")
    if data and data.total_credit_hours is not None:
        rr.total_credit_hours = data.total_credit_hours
    if data and data.credit_hours_earned is not None:
        rr.credit_hours_earned = data.credit_hours_earned
    if rr.credit_hours_earned > rr.total_credit_hours:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Earned credit hours cannot be more than the total credit hours.")
    rr.credit_check_status = credit_status(rr.credit_hours_earned)
    rr.verified = "Yes"
    reg.eligibility_status = "Eligible" if rr.credit_check_status == "Pass" else "Not eligible"
    reg.status = "Approved" if rr.credit_check_status == "Pass" else "Draft"
    db.commit()
    return _row(db, rr, reg)


@coordinator.get("/eligibility/{result_id}/transcript", summary="Download the uploaded transcript")
def transcript(result_id: int, db: Session = Depends(get_db)):
    rr, _ = _record(db, result_id)
    path = _file_path(rr)
    if not path:
        raise HTTPException(404, "No uploaded file for this record (demo data has none).")
    return FileResponse(path, media_type="application/pdf", filename=f"transcript_{result_id}.pdf")
