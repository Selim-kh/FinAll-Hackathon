"""Simulated wallet. Append-only ledger + cached balance updated in the same DB transaction."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Bill, SavingsGoal, User, Wallet, WalletTransaction
from app.services import audit
from app.services.accounts import find_by_identifier

LEVEL1_CAP = 1_500_000  # level-1 payment account cap, 1 500 DT (circulaire BCT 2026-10)
BILL_PROVIDERS = {"STEG": "Dhaw w gaz", "SONEDE": "El me", "Ooredoo": "Telifoun", "TT": "Telifoun / internet",
                  "Orange": "Telifoun"}
OPERATORS = ("Ooredoo", "Orange", "TT")


class WalletError(Exception):
    pass


def money(millimes: int) -> str:
    return f"{millimes / 1000:,.2f}".replace(",", " ")


def parse_amount(raw: str) -> int:
    """'12,5' / '12.500' / '12' DT -> millimes."""
    try:
        value = float(str(raw).replace(",", ".").replace("DT", "").strip())
    except ValueError:
        raise WalletError("El montant mouch s7i7.") from None
    if value <= 0 or value > 10_000:
        raise WalletError("El montant mouch s7i7.")
    return round(value * 1000)


def get_wallet(db: Session, user: User) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    if wallet is None:
        wallet = Wallet(user_id=user.id)
        db.add(wallet)
        db.flush()
    return wallet


def post(db: Session, wallet: Wallet, kind: str, amount: int, label: str, ref_type: str | None = None,
         ref_id: int | None = None, when: datetime | None = None) -> WalletTransaction:
    if amount < 0 and wallet.balance_millimes + amount < 0:
        raise WalletError(f"Rasidek ma ykaffich ({money(wallet.balance_millimes)} DT).")
    if amount > 0 and wallet.balance_millimes + amount > LEVEL1_CAP and kind not in ("sale_credit",):
        raise WalletError("Wallet niveau 1 mahdoud b 1 500 DT.")
    tx = WalletTransaction(wallet_id=wallet.id, type=kind, amount_millimes=amount, label=label,
                           ref_type=ref_type, ref_id=ref_id, created_at=when or datetime.now())
    db.add(tx)
    wallet.balance_millimes += amount
    return tx


def withdraw(db: Session, user: User, amount: int) -> None:
    w = get_wallet(db, user)
    post(db, w, "withdraw", -amount, "Sa7b flous (cash)")
    audit.log(db, "withdraw", actor_id=user.id, amount=amount)


def transfer(db: Session, user: User, to_identifier: str, amount: int) -> User:
    target = find_by_identifier(db, to_identifier)
    if not target or target.role != "collector":
        raise WalletError("Ma l9inech el compte hedha (noumrou walla code carte).")
    if target.id == user.id:
        raise WalletError("Ma tnajjemch tab3ath l rou7ek.")
    src, dst = get_wallet(db, user), get_wallet(db, target)
    post(db, src, "transfer_out", -amount, f"7awalt l {target.full_name}")
    post(db, dst, "transfer_in", amount, f"Flous men {user.full_name}")
    audit.log(db, "transfer", actor_id=user.id, target_type="user", target_id=target.id, amount=amount)
    return target


def pay_bill(db: Session, user: User, provider: str, ref: str, amount: int) -> None:
    if provider not in BILL_PROVIDERS:
        raise WalletError("A5tar el fournisseur.")
    if len((ref or "").strip()) < 4:
        raise WalletError("Ekteb référence el factoura.")
    w = get_wallet(db, user)
    tx = post(db, w, "bill", -amount, f"Khlas factourat {provider}")
    db.add(Bill(user_id=user.id, provider=provider, ref=ref.strip(), amount_millimes=amount, status="paid",
                paid_at=datetime.now()))
    audit.log(db, "bill_paid", actor_id=user.id, provider=provider, amount=amount, tx=tx.id)


def topup(db: Session, user: User, operator: str, phone: str, amount: int) -> None:
    if operator not in OPERATORS:
        raise WalletError("A5tar l'opérateur.")
    w = get_wallet(db, user)
    post(db, w, "topup", -amount, f"Recharge {operator} {phone or ''}".strip())
    audit.log(db, "topup", actor_id=user.id, operator=operator, amount=amount)


def save_to_goal(db: Session, user: User, goal: SavingsGoal, amount: int) -> None:
    if goal.user_id != user.id or goal.status != "active":
        raise WalletError("Hadaf mouch mawjoud.")
    amount = min(amount, goal.target_millimes - goal.saved_millimes)
    if amount <= 0:
        raise WalletError("El hadaf kmel deja!")
    w = get_wallet(db, user)
    post(db, w, "savings_in", -amount, f"Tawfir: {goal.title}")
    goal.saved_millimes += amount
    w.savings_millimes += amount
    if goal.saved_millimes >= goal.target_millimes:
        goal.status = "done"
    audit.log(db, "savings_in", actor_id=user.id, target_type="goal", target_id=goal.id, amount=amount)


def break_goal(db: Session, user: User, goal: SavingsGoal) -> None:
    """Take the savings back to the wallet."""
    if goal.user_id != user.id or goal.saved_millimes <= 0:
        raise WalletError("Ma famma chay fel hadaf.")
    w = get_wallet(db, user)
    amount = goal.saved_millimes
    post(db, w, "savings_out", amount, f"Rja3t tawfir: {goal.title}")
    w.savings_millimes = max(0, w.savings_millimes - amount)
    goal.saved_millimes = 0
    goal.status = "cancelled"
    audit.log(db, "savings_out", actor_id=user.id, target_type="goal", target_id=goal.id, amount=amount)
