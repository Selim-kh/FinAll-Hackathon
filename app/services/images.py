"""Photos of sales: safe storage + perceptual hash to catch reused / recycled pictures.

A perceptual hash (pHash) stays almost the same when a photo is resized, re-compressed, slightly cropped
or recoloured, so the same picture sent twice (by the same collector or another one) is detected.
"""
import io
from pathlib import Path
from uuid import uuid4

import imagehash
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Sale, SaleItem

UPLOADS = Path(__file__).resolve().parent.parent / "static" / "uploads"
MAX_BYTES = 8_000_000
REUSE_DISTANCE = 6  # hamming distance on a 64-bit pHash: <= 6 means "same picture"


class PhotoError(ValueError):
    pass


async def save_upload(upload) -> tuple[str, str] | None:
    """Store an uploaded image (re-encoded as JPEG, EXIF orientation applied). Returns (url, phash) or None."""
    if upload is None or not getattr(upload, "filename", ""):
        return None
    data = await upload.read()
    if not data:
        return None
    if len(data) > MAX_BYTES:
        raise PhotoError("Taswira kbira barcha (max 8 Mo).")
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise PhotoError("El fichier hedha mouch taswira.") from None
    img.thumbnail((1600, 1600))
    UPLOADS.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.jpg"
    img.save(UPLOADS / name, "JPEG", quality=85)
    return f"/static/uploads/{name}", str(imagehash.phash(img))


def find_reuse(db: Session, phash: str | None, exclude_sale_id: int | None = None) -> int | None:
    """Id of another sale that already used (almost) the same picture, else None."""
    if not phash:
        return None
    target = imagehash.hex_to_hash(phash)
    rows = db.execute(
        select(SaleItem.sale_id, SaleItem.photo_hash).where(SaleItem.photo_hash.is_not(None))).all()
    for sale_id, h in rows:
        if sale_id == exclude_sale_id:
            continue
        if target - imagehash.hex_to_hash(h) <= REUSE_DISTANCE:
            return sale_id
    return None



def _open(url: str | None) -> Image.Image | None:
    if not url or not url.startswith("/static/uploads/"):
        return None
    f = UPLOADS / Path(url).name
    return Image.open(f) if f.exists() else None


def tag_item(item) -> None:
    """AI ①: write what the model sees in the item photo (material + confidence)."""
    from app.services import material_ai
    img = _open(item.photo_path)
    res = material_ai.predict(img) if img else None
    if res:
        item.ai_material, item.ai_conf = res["code"], res["conf"]
