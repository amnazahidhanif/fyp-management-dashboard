from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..database import get_db
from ..models import Batch

router = APIRouter(prefix="/public", tags=["Public"])


@router.get("/batches", response_model=list[schemas.BatchOut], summary="Batches a student can sign up to")
def open_batches(db: Session = Depends(get_db)):
    rows = db.scalars(select(Batch).where(Batch.status.in_(["Active", "Upcoming"])).order_by(Batch.batch_id))
    return [schemas.BatchOut(batch_id=b.batch_id, batch_name=b.batch_name, status=b.status) for b in rows]
