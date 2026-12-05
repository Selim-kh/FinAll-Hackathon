"""QR codes: they contain ONLY the identifier (RASKL:B-10452 or a receipt id)."""
import base64
import io

import qrcode
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Card, User
from app.services import audit
from app.services.accounts import new_card_code


def qr_png(data: str, box: int = 10) -> bytes:
    img = qrcode.make(data, box_size=box, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def qr_data_uri(data: str, box: int = 8) -> str:
    return "data:image/png;base64," + base64.b64encode(qr_png(data, box)).decode()


def card_payload(code: str) -> str:
    return f"RASKL:{code}"


def replace_card(db: Session, card: Card, point_id: int | None, actor: User) -> Card:
    """Lost card: block the old one, issue a new one. History follows the user."""
    new = Card(code=new_card_code(db), user_id=card.user_id, issued_by_point_id=point_id)
    db.add(new)
    db.flush()
    card.active = False
    card.replaced_by_card_id = new.id
    audit.log(db, "card_replaced", actor_id=actor.id, target_type="card", target_id=card.id, new=new.code)
    return new


def active_card(db: Session, user_id: int) -> Card | None:
    return db.scalar(select(Card).where(Card.user_id == user_id, Card.active.is_(True)))
