"""Simulated wallet. Append-only ledger + cached balance updated in the same DB transaction."""
import math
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
    if not math.isfinite(value) or value <= 0 or value > 10_000 or round(value * 1000) < 1:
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
         ref_id: int | None = None, when: datetime | None = None, cap: bool = True) -> WalletTransaction:
    """cap=False for a collection point's business wallet (the 1 500 DT level-1 cap is for people)."""
    if amount < 0 and wallet.balance_millimes + amount < 0:
        raise WalletError(f"Rasidek ma ykaffich ({money(wallet.balance_millimes)} DT).")
    if cap and amount > 0 and wallet.balance_millimes + amount > LEVEL1_CAP and kind not in ("sale_credit",):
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


def transfer_fee(amount: int) -> int:
    """1 %, min 0.100 DT, max 1 DT. Shown before the PIN."""
    return max(100, min(1000, round(amount * 0.01)))


def transfer(db: Session, user: User, to_identifier: str, amount: int) -> User:
    target = find_by_identifier(db, to_identifier)
    if not target or target.role not in ("collector", "point") or target.status != "active":
        raise WalletError("Ma l9inech el compte hedha (noumrou walla code carte).")
    if target.id == user.id:
        raise WalletError("Ma tnajjemch tab3ath l rou7ek.")
    fee = transfer_fee(amount)
    src, dst = get_wallet(db, user), get_wallet(db, target)
    if src.balance_millimes < amount + fee:
        raise WalletError(f"Rasidek ma ykaffich: {money(amount)} + frais {money(fee)} DT.")
    post(db, src, "transfer_out", -amount, f"7awalt l {target.full_name}")
    post(db, src, "fee", -fee, "Frais de transfert (1 %)")
    post(db, dst, "transfer_in", amount, f"Flous men {user.full_name}", cap=target.role != "point")
    audit.log(db, "transfer", actor_id=user.id, target_type="user", target_id=target.id, amount=amount, fee=fee)
    return target


# ------------------------------------------------------------------ collection point = cash-in / cash-out agent

def point_recharge(db: Session, agent: User, amount: int) -> None:
    """Simulated: the point puts money in its business wallet (bank transfer / agent deposit)."""
    post(db, get_wallet(db, agent), "recharge", amount, "Recharge wallet point (virement simulé)", cap=False)
    audit.log(db, "point_recharge", actor_id=agent.id, amount=amount)


def cash_in(db: Session, agent: User, collector: User, amount: int) -> None:
    """Collector gives cash to the point -> his wallet +amount, point wallet -amount. Never counts as income."""
    pw, cw = get_wallet(db, agent), get_wallet(db, collector)
    if pw.balance_millimes < amount:
        raise WalletError(f"Rasid el point ma ykaffich ({money(pw.balance_millimes)} DT). Recharge el wallet.")
    post(db, cw, "deposit", amount, "Dépôt cash au point")
    post(db, pw, "cash_in", -amount, f"Dépôt cash: {collector.full_name}", cap=False)
    audit.log(db, "cash_in", actor_id=agent.id, target_type="user", target_id=collector.id, amount=amount)


def cash_out(db: Session, agent: User, collector: User, amount: int) -> None:
    """Collector takes cash at the point -> his wallet -amount, point wallet +amount."""
    pw, cw = get_wallet(db, agent), get_wallet(db, collector)
    post(db, cw, "withdraw", -amount, "Sa7b cash au point")
    post(db, pw, "cash_out", amount, f"Retrait cash: {collector.full_name}", cap=False)
    audit.log(db, "cash_out", actor_id=agent.id, target_type="user", target_id=collector.id, amount=amount)


def pay_bill(db: Session, user: User, provider: str, ref: str, amount: int) -> None:
    if provider not in BILL_PROVIDERS:
        raise WalletError("A5tar el fournisseur.")
    if len((ref or "").strip()) < 4:
        raise WalletError("Ekteb référence el factoura.")
    w = get_wallet(db, user)
    if w.balance_millimes < amount:
        raise WalletError(f"Rasidek ma ykaffich ({money(w.balance_millimes)} DT).")
    bill = Bill(user_id=user.id, provider=provider, ref=ref.strip(), amount_millimes=amount, status="paid",
                paid_at=datetime.now())
    db.add(bill)
    db.flush()
    tx = post(db, w, "bill", -amount, f"Khlas factourat {provider} ({ref.strip()})", "bill", bill.id)
    audit.log(db, "bill_paid", actor_id=user.id, provider=provider, amount=amount, tx=tx.id)


def topup(db: Session, user: User, operator: str, phone: str, amount: int) -> None:
    if operator not in OPERATORS:
        raise WalletError("A5tar l'opérateur.")
    w = get_wallet(db, user)
    post(db, w, "topup", -amount, f"Recharge {operator} {phone or ''}".strip())
    audit.log(db, "topup", actor_id=user.id, operator=operator, amount=amount)


JAR_KINDS = {  # cha9a9a types: (label, icon)
    "moto": ("Moto", "zap"), "cart": ("Charrette / 3arba", "store"), "phone": ("Telifoun", "phone"),
    "family": ("L 3ayelti", "users"), "house": ("Dar", "home"), "health": ("Sa77a", "shield"), "other": ("Okhra", "piggy"),
}


GOAL_POINTS = 20  # loyalty points when a real cha9a9a reaches its goal (never in the financial score)


def save_to_goal(db: Session, user: User, goal: SavingsGoal, amount: int) -> int:
    """Put money in the cha9a9a: it leaves the spendable balance and stays locked until the goal is reached."""
    if goal.user_id != user.id or goal.status != "active":
        raise WalletError("El cha9a9a hedhi mouch mawjouda walla kemlet.")
    amount = min(amount, goal.target_millimes - goal.saved_millimes)
    if amount <= 0:
        raise WalletError("El cha9a9a kemlet deja!")
    w = get_wallet(db, user)
    post(db, w, "savings_in", -amount, f"Cha9a9a: {goal.title}", "goal", goal.id)
    goal.saved_millimes += amount
    w.savings_millimes += amount
    if goal.saved_millimes >= goal.target_millimes:
        goal.status = "done"
        # loyalty points only for a real goal (>= 20 DT, kept >= 30 days): tiny jars filled in a day earn nothing
        from app.models import PointsLedger
        from app.services.scoring import is_real_goal
        if is_real_goal(goal, datetime.now()):
            db.add(PointsLedger(user_id=user.id, amount=GOAL_POINTS, reason="goal", ref_id=goal.id))
    audit.log(db, "savings_in", actor_id=user.id, target_type="goal", target_id=goal.id, amount=amount)
    return amount


def break_goal(db: Session, user: User, goal: SavingsGoal) -> int:
    """Break the cha9a9a — ONLY once the goal is reached (that is the whole point: you cannot touch it before)."""
    if goal.user_id != user.id or goal.saved_millimes <= 0:
        raise WalletError("El cha9a9a fergha.")
    if goal.saved_millimes < goal.target_millimes:
        raise WalletError(f"El cha9a9a msakkra 7atta tousel l {money(goal.target_millimes)} DT "
                          f"(baqi {money(goal.target_millimes - goal.saved_millimes)} DT). Sabber chwaya!")
    w = get_wallet(db, user)
    amount = goal.saved_millimes
    post(db, w, "savings_out", amount, f"Kassart el cha9a9a: {goal.title}", "goal", goal.id, cap=False)
    w.savings_millimes = max(0, w.savings_millimes - amount)
    goal.saved_millimes = 0
    goal.status = "opened"
    audit.log(db, "savings_out", actor_id=user.id, target_type="goal", target_id=goal.id, amount=amount)
    return amount
