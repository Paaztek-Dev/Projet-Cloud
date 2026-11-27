"""Tâches de fond : miniature d'une photo et rapport PDF de contrôle d'un lot."""

import io
from datetime import UTC, datetime

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import Engine, text

from worker import common

THUMB_SIZE = (320, 320)


def make_thumbnail(image_bytes: bytes) -> bytes:
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = img.convert("RGB")
        img.thumbnail(THUMB_SIZE)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=80, optimize=True)
        return out.getvalue()


def thumbnail(engine: Engine, inspection_id: int, image_key: str) -> None:
    bucket = common.env("S3_BUCKET_IMAGES", "pcb-images")
    thumb = make_thumbnail(common.get(bucket, image_key))
    thumb_key = image_key.rsplit(".", 1)[0] + ".thumb.jpg"
    common.put(bucket, thumb_key, thumb, "image/jpeg")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE inspections SET thumbnail_key = :k WHERE id = :id"), {"k": thumb_key, "id": inspection_id}
        )


def build_report_pdf(lot: dict, inspections: list[dict]) -> bytes:
    styles = getSampleStyleSheet()
    total = len(inspections)
    counts = {s: sum(1 for i in inspections if i["status"] == s) for s in ("ok", "ko", "pending")}
    reviewed = counts["ok"] + counts["ko"]
    ko_rate = f"{100 * counts['ko'] / reviewed:.1f} %" if reviewed else "n/a"

    story = [
        Paragraph(f"Rapport de contrôle visuel — lot {lot['order_number']}", styles["Title"]),
        Paragraph(
            f"Carte : <b>{lot['board_reference']}</b> · Ligne : <b>{lot['production_line']}</b> · "
            f"Généré le {datetime.now(UTC):%d/%m/%Y %H:%M} UTC",
            styles["Normal"],
        ),
        Spacer(1, 12),
        Paragraph(
            f"Composants inspectés : {total} · OK : {counts['ok']} · KO : {counts['ko']} · "
            f"En attente : {counts['pending']} · Taux de KO : {ko_rate}",
            styles["Heading3"],
        ),
        Spacer(1, 8),
    ]
    rows = [["#", "Repère", "Statut", "Soumis le", "Commentaire expert"]]
    for i in inspections:
        rows.append(
            [
                str(i["id"]),
                i["component_ref"],
                i["status"].upper(),
                str(i["submitted_at"])[:16],
                Paragraph(i["review_comment"] or "", styles["BodyText"]),
            ]
        )
    table = Table(rows, colWidths=[30, 60, 55, 95, 250], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3b5c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    for row, i in enumerate(inspections, start=1):
        if i["status"] == "ko":
            style.append(("BACKGROUND", (2, row), (2, row), colors.HexColor("#f6c6c6")))
        elif i["status"] == "ok":
            style.append(("BACKGROUND", (2, row), (2, row), colors.HexColor("#c9ecc9")))
    table.setStyle(TableStyle(style))
    story.append(table)

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, title=f"Rapport lot {lot['order_number']}").build(story)
    return out.getvalue()


def report(engine: Engine, report_id: int, lot_id: int) -> None:
    with engine.connect() as conn:
        lot = conn.execute(text("SELECT * FROM lots WHERE id = :id"), {"id": lot_id}).mappings().one()
        inspections = (
            conn.execute(text("SELECT * FROM inspections WHERE lot_id = :id ORDER BY id"), {"id": lot_id})
            .mappings()
            .all()
        )
    try:
        pdf = build_report_pdf(dict(lot), [dict(i) for i in inspections])
        key = f"lots/{lot_id}/rapport-{report_id}.pdf"
        common.put(common.env("S3_BUCKET_REPORTS", "pcb-reports"), key, pdf, "application/pdf")
    except Exception:
        with engine.begin() as conn:
            conn.execute(text("UPDATE reports SET status = 'failed' WHERE id = :id"), {"id": report_id})
        raise
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE reports SET status = 'done', file_key = :k, completed_at = :t WHERE id = :id"),
            {"k": key, "t": datetime.now(UTC), "id": report_id},
        )
