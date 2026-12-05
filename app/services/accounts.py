"""Sign in / sign up logic (no HTTP, no templates here)."""
import random
import re
import string
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Card, CollectionPoint, Material, PointPrice, PointsLedger, Referral, User, Wallet
from app.security import hash_secret, verify_secret

CARD_RE = re.compile(r"^[BP]-?\d{5}$", re.I)  # B = collector, P = point agent

GOVERNORATES = [
    "Tunis", "Ariana", "Ben Arous", "Manouba", "Nabeul", "Zaghouan", "Bizerte", "Béja",
    "Jendouba", "Le Kef", "Siliana", "Sousse", "Monastir", "Mahdia", "Sfax", "Kairouan",
    "Kasserine", "Sidi Bouzid", "Gabès", "Médenine", "Tataouine", "Gafsa", "Tozeur", "Kébili",
]

DEFAULT_PRICES = {"plastic": 600, "metal": 2000, "cardboard": 150, "glass": 100}  # millimes / kg


class AuthError(Exception):
    def __init__(self, key: str, **kw):
        super().__init__(key)
        self.key = key
        self.kw = kw


@dataclass
class LoginResult:
    user: User


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("216") and len(digits) == 11:
        digits = digits[3:]
    return digits


def normalize_card(raw: str) -> str:
    raw = (raw or "").strip().upper().replace(" ", "")
    if raw.startswith("RASKL:"):
        raw = raw[6:]
    digits = re.sub(r"\D", "", raw)
    prefix = "P" if raw.startswith("P") else "B"
    return f"{prefix}-{digits}"


def find_by_identifier(db: Session, identifier: str) -> User | None:
    ident = (identifier or "").strip()
    if CARD_RE.match(ident.replace(" ", "")) or ident.upper().startswith("RASKL:"):
        card = db.scalar(select(Card).where(Card.code == normalize_card(ident), Card.active.is_(True)))
        return card.user if card else None
    phone = normalize_phone(ident)
    return db.scalar(select(User).where(User.phone == phone)) if phone else None


def _check_lock(user: User) -> None:
    if user.locked_until and user.locked_until > datetime.now():
        minutes = int((user.locked_until - datetime.now()).total_seconds() // 60) + 1
        raise AuthError("err_locked", minutes=minutes)


def _register_failure(db: Session, user: User) -> None:
    user.failed_pin += 1
    if user.failed_pin >= settings.pin_max_failures:
        user.locked_until = datetime.now() + timedelta(minutes=settings.pin_lock_minutes)
        user.failed_pin = 0
    db.commit()


def check_pin(db: Session, user: User, pin: str) -> None:
    """PIN again for a sensitive action (payment, withdrawal, sale confirmation, consent)."""
    if user.status != "active":
        raise AuthError("err_blocked")
    _check_lock(user)
    if not verify_secret(pin or "", user.pin_hash):
        _register_failure(db, user)
        raise AuthError("err_pin_wrong")
    if user.failed_pin:
        user.failed_pin = 0


def login_with_pin(db: Session, identifier: str, pin: str, roles: tuple[str, ...]) -> User:
    user = find_by_identifier(db, identifier)
    if not user or user.role not in roles:
        raise AuthError("err_bad_credentials")
    if user.status != "active":
        raise AuthError("err_blocked")
    _check_lock(user)
    if not verify_secret(pin, user.pin_hash):
        _register_failure(db, user)
        raise AuthError("err_bad_credentials")
    user.failed_pin = 0
    user.locked_until = None
    return user


def login_with_password(db: Session, email: str, password: str, roles: tuple[str, ...]) -> User:
    user = db.scalar(select(User).where(User.email == (email or "").strip().lower()))
    if not user or user.role not in roles:
        raise AuthError("err_bad_credentials")
    if user.status != "active":
        raise AuthError("err_blocked")
    _check_lock(user)
    if not verify_secret(password, user.password_hash):
        _register_failure(db, user)
        raise AuthError("err_bad_credentials")
    user.failed_pin = 0
    user.locked_until = None
    return user


def is_adult(birth: date, today: date | None = None) -> bool:
    today = today or date.today()
    age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    return age >= 18


def new_referral_code(db: Session) -> str:
    while True:
        code = "BR" + "".join(random.choices(string.digits, k=4))
        if not db.scalar(select(User.id).where(User.referral_code == code)):
            return code


WELCOME_POINTS = 100  # shown at sign-up, locked until the first confirmed sale (anti fake accounts)


def new_card_code(db: Session, prefix: str = "B") -> str:
    """Unique card number: B-xxxxx for collectors, P-xxxxx for point agents (DB unique index too)."""
    while True:
        code = f"{prefix}-{random.randint(10000, 99999)}"
        if not db.scalar(select(Card.id).where(Card.code == code)):
            return code


HEARD_FROM = {
    "point": "Point de collecte",
    "barbech": "Barbech ekher (sa7bi / jari)",
    "association": "Association walla municipalité",
    "social": "Facebook / TikTok",
    "radio": "Radio walla TV",
    "other": "7aja okhra",
}
PROFILES = {  # what collecting means for this person -> we adapt tips, goals and services
    "main": ("Hedhi khedmti el asliya", "N3ayech biha 3ayelti"),
    "extra": ("Dakhel zeyed", "3andi khedma okhra w hedhi t3awenni"),
    "occasional": ("Ki nal9a wa9t", "Étudiant, retraité walla mara mara"),
}
GOALS = {  # main goal -> suggested savings goal + the service we push first
    "family": ("Masrouf el 3ayla", "Waffer lel 3ayla w lel ghfelet", 200_000, "/c/goals", "piggy"),
    "equipment": ("Charrette / 3arba jdida", "Nechri 3arba walla charrette bech nejma3 akther", 300_000,
                  "/c/goals", "cart"),
    "health": ("Sa77a w assurance", "Assurance sa77a lia w l 3ayelti", 60_000, "/c/services", "shield"),
    "debts": ("N5alles dyouni", "N5alles el dyoun chwaya b chwaya", 150_000, "/c/wallet", "bill"),
    "project": ("Machrou3 sghir", "N7el machrou3 (point de collecte, 7anout...)", 1_000_000, "/c/score", "store"),
    "house": ("Dar w kre", "Nwaffer lel kre walla nsalla7 dari", 400_000, "/c/goals", "home"),
}


def validate_collector_signup(db: Session, data: dict) -> dict:
    """Returns cleaned data, raises AuthError otherwise."""
    name = (data.get("full_name") or "").strip()
    if len(name) < 3:
        raise AuthError("err_name")
    phone = normalize_phone(data.get("phone", ""))
    if len(phone) != 8:
        raise AuthError("err_phone")
    if db.scalar(select(User.id).where(User.phone == phone)):
        raise AuthError("err_phone_taken")
    try:
        birth = date.fromisoformat(data.get("birth_date") or "")
    except ValueError:
        raise AuthError("err_birth") from None
    if not is_adult(birth):
        raise AuthError("err_minor")
    gov = data.get("governorate")
    if gov not in GOVERNORATES:
        raise AuthError("err_governorate")
    ref = (data.get("referral_code") or "").strip().upper()
    if ref and not db.scalar(select(User.id).where(User.referral_code == ref)):
        raise AuthError("err_referral")
    heard = data.get("heard_from")
    if heard not in HEARD_FROM:
        raise AuthError("err_heard")
    profile = data.get("collector_profile")
    if profile not in PROFILES:
        raise AuthError("err_profile")
    goal = data.get("main_goal")
    if goal not in GOALS:
        raise AuthError("err_goal")
    return {"role": "collector", "full_name": name, "phone": phone, "birth_date": birth.isoformat(),
            "governorate": gov, "referral_code": ref, "heard_from": heard, "collector_profile": profile,
            "main_goal": goal}


def validate_point_signup(db: Session, data: dict) -> dict:
    cleaned = {}
    business = (data.get("business_name") or "").strip()
    if len(business) < 3:
        raise AuthError("err_business")
    name = (data.get("full_name") or "").strip()
    if len(name) < 3:
        raise AuthError("err_name")
    phone = normalize_phone(data.get("phone", ""))
    if len(phone) != 8:
        raise AuthError("err_phone")
    if db.scalar(select(User.id).where(User.phone == phone)):
        raise AuthError("err_phone_taken")
    gov = data.get("governorate")
    if gov not in GOVERNORATES:
        raise AuthError("err_governorate")
    # the point sets its own price per kg from day one (it can change it later in « Tarifet »)
    prices = {}
    for code in DEFAULT_PRICES:
        raw = str(data.get(f"price_{code}") or "").replace(",", ".").strip()
        try:
            val = round(float(raw) * 1000)
        except ValueError:
            raise AuthError("err_prices") from None
        if not 0 < val <= 20_000:
            raise AuthError("err_prices")
        prices[code] = val
    cleaned.update(role="point", business_name=business, full_name=name, phone=phone, governorate=gov,
                   address=(data.get("address") or "").strip(), prices=prices)
    return cleaned


def create_account(db: Session, pending: dict, pin: str) -> User:
    """Creates the user (+ wallet, card, referral link or collection point). One transaction."""
    role = pending["role"]
    user = User(
        role=role,
        full_name=pending["full_name"],
        phone=pending["phone"],
        pin_hash=hash_secret(pin),
        governorate=pending["governorate"],
        birth_date=date.fromisoformat(pending["birth_date"]) if pending.get("birth_date") else None,
        referral_code=new_referral_code(db),
        heard_from=pending.get("heard_from"),
        collector_profile=pending.get("collector_profile"),
        main_goal=pending.get("main_goal"),
    )
    db.add(user)
    db.flush()
    # every user: wallet at 0 DT, a unique card, 100 welcome points locked until the first confirmed sale
    db.add(Wallet(user_id=user.id))
    db.add(Card(code=new_card_code(db, "B" if role == "collector" else "P"), user_id=user.id))
    db.add(PointsLedger(user_id=user.id, amount=WELCOME_POINTS, reason="welcome", status="locked"))
    if role == "collector":
        if pending.get("referral_code"):
            sponsor = db.scalar(select(User).where(User.referral_code == pending["referral_code"]))
            if sponsor:
                user.referred_by_id = sponsor.id
                # bonus is granted only after the newcomer's first confirmed sale
                db.add(Referral(sponsor_id=sponsor.id, newcomer_id=user.id, type="individual"))
    elif role == "point":
        point = CollectionPoint(owner_user_id=user.id, name=pending["business_name"],
                                governorate=pending["governorate"], address=pending.get("address"),
                                verified=False)
        db.add(point)
        db.flush()
        for mat in db.scalars(select(Material)):
            db.add(PointPrice(point_id=point.id, material_id=mat.id,
                              price_millimes_per_kg=(pending.get("prices") or {}).get(
                                  mat.code, DEFAULT_PRICES.get(mat.code, 500))))
    return user
