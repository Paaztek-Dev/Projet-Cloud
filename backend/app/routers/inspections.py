from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from prometheus_client import Counter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storage
from app.config import get_settings
from app.db import get_db
from app.logging_conf import security_event
from app.models import Inspection, InspectionStatus, Role, User, utcnow
from app.routers.lots import inspection_out
from app.schemas import InspectionOut, ReviewIn
from app.security import get_current_user, require_roles

router = APIRouter(prefix="/api/inspections", tags=["inspections"])

DECISIONS = Counter("pcb_review_decisions_total", "Décisions d'expertise", ["decision"])
for _decision in ("ok", "ko"):
    DECISIONS.labels(_decision)  # séries initialisées à 0


def _get(db: Session, inspection_id: int) -> Inspection:
    insp = db.get(Inspection, inspection_id)
    if insp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inspection introuvable")
    return insp


@router.get("", response_model=list[InspectionOut])
def list_inspections(
    status_: InspectionStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """File d'attente de l'expert : ``?status=pending`` (les plus anciennes d'abord)."""
    q = select(Inspection).order_by(Inspection.submitted_at).limit(limit)
    if status_ is not None:
        q = q.where(Inspection.status == status_)
    return [inspection_out(i) for i in db.scalars(q)]


@router.post("/{inspection_id}/review", response_model=InspectionOut)
def review(
    inspection_id: int,
    body: ReviewIn,
    db: Session = Depends(get_db),
    expert: User = Depends(require_roles(Role.EXPERT)),
):
    insp = _get(db, inspection_id)
    if insp.status != InspectionStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Inspection déjà validée")
    if body.decision == "ko" and not body.comment:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Un commentaire est requis pour un KO")
    insp.status = InspectionStatus(body.decision)
    insp.review_comment = body.comment
    insp.reviewed_by_id = expert.id
    insp.reviewed_at = utcnow()
    db.commit()
    DECISIONS.labels(body.decision).inc()
    # Traçabilité de la décision qualité (qui a validé quoi et quand)
    security_event("review_decision", user_id=expert.id, inspection_id=insp.id, decision=body.decision)
    return inspection_out(insp)


def _stream(key: str) -> StreamingResponse:
    body, ctype = storage.get_object(get_settings().s3_bucket_images, key)
    return StreamingResponse(body.iter_chunks(), media_type=ctype, headers={"Cache-Control": "private, max-age=300"})


@router.get("/{inspection_id}/image")
def image(inspection_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _stream(_get(db, inspection_id).image_key)


@router.get("/{inspection_id}/thumbnail")
def thumbnail(inspection_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    insp = _get(db, inspection_id)
    if insp.thumbnail_key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Miniature en cours de génération")
    return _stream(insp.thumbnail_key)
