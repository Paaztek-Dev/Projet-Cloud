import logging
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from prometheus_client import Counter
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import queue, storage
from app.config import get_settings
from app.db import get_db
from app.models import Inspection, InspectionStatus, Lot, Report, Role, User
from app.schemas import InspectionOut, LotIn, LotOut, LotSummary, ReportOut
from app.security import get_current_user, require_roles

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["lots"])

ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png"}
UPLOADS = Counter("pcb_uploads_total", "Photos de composants téléversées")

any_user = Depends(get_current_user)
operator_or_admin = Depends(require_roles(Role.OPERATOR, Role.ADMIN))


def _get_lot(db: Session, lot_id: int) -> Lot:
    lot = db.get(Lot, lot_id)
    if lot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lot introuvable")
    return lot


def inspection_out(i: Inspection) -> InspectionOut:
    return InspectionOut(
        id=i.id,
        lot_id=i.lot_id,
        component_ref=i.component_ref,
        status=i.status,
        has_thumbnail=i.thumbnail_key is not None,
        submitted_at=i.submitted_at,
        reviewed_at=i.reviewed_at,
        review_comment=i.review_comment,
    )


@router.get("/lots", response_model=list[LotSummary])
def list_lots(db: Session = Depends(get_db), _: User = any_user):
    def count(st):
        return func.sum(case((Inspection.status == st, 1), else_=0))

    rows = db.execute(
        select(
            Lot,
            func.count(Inspection.id),
            count(InspectionStatus.PENDING),
            count(InspectionStatus.OK),
            count(InspectionStatus.KO),
        )
        .outerjoin(Inspection)
        .group_by(Lot.id)
        .order_by(Lot.created_at.desc())
    ).all()
    return [
        LotSummary(
            **LotOut.model_validate(lot).model_dump(),
            total=total,
            pending=pending or 0,
            ok=ok or 0,
            ko=ko or 0,
        )
        for lot, total, pending, ok, ko in rows
    ]


@router.post("/lots", response_model=LotOut, status_code=201)
def create_lot(body: LotIn, db: Session = Depends(get_db), user: User = operator_or_admin):
    lot = Lot(**body.model_dump(), created_by_id=user.id)
    db.add(lot)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ordre de fabrication déjà existant") from None
    return lot


@router.get("/lots/{lot_id}", response_model=LotOut)
def get_lot(lot_id: int, db: Session = Depends(get_db), _: User = any_user):
    return _get_lot(db, lot_id)


@router.get("/lots/{lot_id}/inspections", response_model=list[InspectionOut])
def list_lot_inspections(lot_id: int, db: Session = Depends(get_db), _: User = any_user):
    return [inspection_out(i) for i in _get_lot(db, lot_id).inspections]


@router.post("/lots/{lot_id}/inspections", response_model=InspectionOut, status_code=201)
def upload_inspection(
    lot_id: int,
    component_ref: str = Form(min_length=1, max_length=64),
    image: UploadFile = File(),
    db: Session = Depends(get_db),
    user: User = operator_or_admin,
):
    """Téléverse la photo d'un composant ; la miniature est produite par le worker."""
    settings = get_settings()
    lot = _get_lot(db, lot_id)
    ext = ALLOWED_TYPES.get(image.content_type or "")
    if ext is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Formats acceptés : JPEG, PNG")
    data = image.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Image trop volumineuse")

    key = f"lots/{lot.id}/{uuid.uuid4().hex}.{ext}"
    storage.put_object(settings.s3_bucket_images, key, data, image.content_type)
    insp = Inspection(
        lot_id=lot.id,
        component_ref=component_ref.strip().upper(),
        image_key=key,
        content_type=image.content_type,
        submitted_by_id=user.id,
    )
    db.add(insp)
    db.commit()
    UPLOADS.inc()
    try:
        queue.publish("thumbnail", inspection_id=insp.id, image_key=key)
    except Exception:
        # L'inspection reste valide sans miniature : on journalise sans bloquer l'opérateur
        log.exception("publication de la tâche miniature impossible", extra={"inspection_id": insp.id})
    return inspection_out(insp)


@router.post("/lots/{lot_id}/reports", response_model=ReportOut, status_code=202)
def request_report(lot_id: int, db: Session = Depends(get_db), user: User = any_user):
    """Demande la génération asynchrone du rapport PDF de contrôle du lot."""
    lot = _get_lot(db, lot_id)
    report = Report(lot_id=lot.id, requested_by_id=user.id)
    db.add(report)
    db.commit()
    queue.publish("report", report_id=report.id, lot_id=lot.id)
    return report


@router.get("/lots/{lot_id}/reports", response_model=list[ReportOut])
def list_reports(lot_id: int, db: Session = Depends(get_db), _: User = any_user):
    _get_lot(db, lot_id)
    return db.scalars(select(Report).where(Report.lot_id == lot_id).order_by(Report.id.desc())).all()


@router.get("/reports/{report_id}/file")
def download_report(report_id: int, db: Session = Depends(get_db), _: User = any_user):
    report = db.get(Report, report_id)
    if report is None or report.file_key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport indisponible")
    body, ctype = storage.get_object(get_settings().s3_bucket_reports, report.file_key)
    return StreamingResponse(
        body.iter_chunks(),
        media_type=ctype,
        headers={"Content-Disposition": f'attachment; filename="rapport-lot-{report.lot_id}.pdf"'},
    )
