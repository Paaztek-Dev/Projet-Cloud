import io
import json

from PIL import Image
from sqlalchemy import create_engine, text

from worker import main, tasks


def _png(w=1200, h=900) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), (30, 120, 60)).save(out, "PNG")
    return out.getvalue()


def _engine():
    engine = create_engine("sqlite://")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE lots (id INTEGER, order_number TEXT, board_reference TEXT, production_line TEXT)"))
        c.execute(
            text(
                "CREATE TABLE inspections (id INTEGER, lot_id INTEGER, component_ref TEXT, status TEXT, "
                "submitted_at TEXT, review_comment TEXT, thumbnail_key TEXT)"
            )
        )
        c.execute(text("CREATE TABLE reports (id INTEGER, status TEXT, file_key TEXT, completed_at TEXT)"))
        c.execute(text("INSERT INTO lots VALUES (1, 'OF-1', 'CARTE-A', 'CMS-1')"))
        c.execute(text("INSERT INTO inspections VALUES (1, 1, 'U1', 'ok', '2026-11-26 10:00', NULL, NULL)"))
        c.execute(text("INSERT INTO inspections VALUES (2, 1, 'C3', 'ko', '2026-11-26 10:05', 'Pont', NULL)"))
        c.execute(text("INSERT INTO reports VALUES (7, 'queued', NULL, NULL)"))
    return engine


def test_miniature_reduite_en_jpeg():
    thumb = tasks.make_thumbnail(_png())
    with Image.open(io.BytesIO(thumb)) as img:
        assert img.format == "JPEG"
        assert max(img.size) <= 320


def test_tache_miniature_met_a_jour_la_base(monkeypatch):
    store = {("pcb-images", "lots/1/a.png"): _png()}
    monkeypatch.setattr(tasks.common, "get", lambda b, k: store[(b, k)])
    monkeypatch.setattr(tasks.common, "put", lambda b, k, d, ct: store.__setitem__((b, k), d))
    engine = _engine()
    tasks.thumbnail(engine, 1, "lots/1/a.png")
    assert ("pcb-images", "lots/1/a.thumb.jpg") in store
    with engine.connect() as c:
        assert c.execute(text("SELECT thumbnail_key FROM inspections WHERE id=1")).scalar() == "lots/1/a.thumb.jpg"


def test_rapport_pdf(monkeypatch):
    store = {}
    monkeypatch.setattr(tasks.common, "put", lambda b, k, d, ct: store.__setitem__((b, k), d))
    engine = _engine()
    tasks.report(engine, 7, 1)
    pdf = store[("pcb-reports", "lots/1/rapport-7.pdf")]
    assert pdf.startswith(b"%PDF")
    with engine.connect() as c:
        assert c.execute(text("SELECT status FROM reports WHERE id=7")).scalar() == "done"


class FakeChannel:
    def __init__(self):
        self.acks, self.nacks = [], []

    def basic_ack(self, tag):
        self.acks.append(tag)

    def basic_nack(self, tag, requeue):
        self.nacks.append((tag, requeue))


class Method:
    delivery_tag = 1


def test_message_invalide_rejete_sans_remise_en_file():
    ch = FakeChannel()
    main.handle(None, ch, Method(), b"pas du json")
    assert ch.nacks == [(1, False)]


def test_message_valide_acquitte(monkeypatch):
    ch = FakeChannel()
    monkeypatch.setitem(main.HANDLERS, "thumbnail", lambda engine, m: None)
    main.handle(None, ch, Method(), json.dumps({"task": "thumbnail"}).encode())
    assert ch.acks == [1]
