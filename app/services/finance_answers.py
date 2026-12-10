"""Answers of the assistant about the collector's own money, computed from the database.

Each builder returns (reply, action | None). Replies are short darija sentences with real figures:
no money moves here, they only read.
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Advance, Bill, InsuranceContrib, SavingsGoal, User, WalletTransaction
from app.services.wallet import LEVEL1_CAP, get_wallet

TX_LABEL = {"sale_credit": "bi3a", "withdraw": "sa7b", "transfer_in": "flous jetek", "transfer_out": "7awalt",
            "bill": "factoura", "topup": "recharge", "savings_in": "tawfir", "savings_out": "5raj mel tawfir",
            "insurance": "assurance", "advance_in": "tasbi9a", "advance_repay": "khlas tasbi9a"}
SPEND_LABEL = {"withdraw": "sa7b cash", "transfer_out": "7awalt", "bill": "factouret", "topup": "recharge",
               "insurance": "assurance", "advance_repay": "khlas tasbi9a"}


def dt(millimes: int) -> str:
    """12500 -> '12.5 DT', 12000 -> '12 DT'."""
    v = millimes / 1000
    return f"{v:.0f} DT" if abs(v - round(v)) < 0.005 else f"{v:.2f} DT".replace(".00", "")


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def balance(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    w = get_wallet(db, user)
    reply = f"3andek {dt(w.balance_millimes)} fel wallet"
    reply += f", w {dt(w.savings_millimes)} fel tawfir." if w.savings_millimes else "."
    adv = db.scalar(select(Advance).where(Advance.user_id == user.id, Advance.status == "active"))
    if adv:
        reply += f" Tasbi9a b9a fiha {dt(adv.remaining_millimes)} bech tetkhlass."
    return reply, {"href": "/c/wallet", "label": "Chouf flousi"}


def income(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    from app.services.scoring import collector_income
    now = datetime.now()
    month = collector_income(db, user.id, _month_start(now))
    week = [a for d, a in month if d >= now - timedelta(days=7)]
    last90 = collector_income(db, user.id, now - timedelta(days=90))
    if not last90:
        return ("Mazel ma 3andek 7atta bi3a m2akda. Awel bi3a fi point de collecte tbadda dakhlek.",
                {"href": "/c/hotspots", "label": "Win nbi3?"})
    reply = f"Had chhar rbe7t {dt(sum(a for _, a in month))} men {len(month)} bi3a"
    reply += f", menhom {dt(sum(week))} fel 7 iyem lekhrin." if week else "."
    reply += f" Moyenne mte3ek ~{dt(round(sum(a for _, a in last90) / 3, -3))} fel chhar."
    return reply, {"href": "/c/sales", "label": "Chouf el ventes"}


def spending(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    w = get_wallet(db, user)
    rows = db.execute(select(WalletTransaction.type, func.sum(WalletTransaction.amount_millimes))
                      .where(WalletTransaction.wallet_id == w.id, WalletTransaction.amount_millimes < 0,
                             WalletTransaction.created_at >= _month_start(datetime.now()))
                      .group_by(WalletTransaction.type)).all()
    parts = sorted(((SPEND_LABEL.get(t, t), -s) for t, s in rows if t != "savings_in"), key=lambda p: -p[1])
    saved = -sum(s for t, s in rows if t == "savings_in")
    if not parts:
        reply = "Had chhar ma srafet chay mel wallet."
    else:
        reply = f"Had chhar srafet {dt(sum(p[1] for p in parts))} mel wallet: " + ", ".join(
            f"{lbl} {dt(v)}" for lbl, v in parts[:4]) + "."
    if saved:
        reply += f" W 7attit {dt(saved)} fel tawfir — bravo."
    return reply, {"href": "/c/wallet", "label": "Chouf el tafsil"}


def history(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    w = get_wallet(db, user)
    txs = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)
                     .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc()).limit(3)).all()
    if not txs:
        return "Mazel ma famma 7atta 3amaliya fel wallet mte3ek.", {"href": "/c/wallet", "label": "Flousi"}
    items = [f"{t.created_at:%d/%m} {TX_LABEL.get(t.type, t.type)} {'+' if t.amount_millimes > 0 else '-'}"
             f"{dt(abs(t.amount_millimes))}" for t in txs]
    return "E5er 3amaliyet: " + " ; ".join(items) + ".", {"href": "/c/wallet", "label": "Historique kamel"}


def bills_due(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    q = select(Bill).where(Bill.user_id == user.id, Bill.status == "due")
    if ent.get("provider"):
        q = q.where(Bill.provider == ent["provider"])
    bills = db.scalars(q.order_by(Bill.id)).all()
    if not bills:
        who = f" {ent['provider']}" if ent.get("provider") else ""
        return f"Ma 3andek 7atta factoura{who} ma khallasthech. Kol chay mkhalles.", {"href": "/c/wallet?tab=bill",
                                                                                      "label": "Factouret"}
    total = sum(b.amount_millimes for b in bills)
    lst = ", ".join(f"{b.provider} {dt(b.amount_millimes)}" for b in bills[:4])
    first = bills[0]
    reply = f"3andek {len(bills)} factoura testanna: {lst} (el majmou3 {dt(total)})."
    w = get_wallet(db, user)
    if w.balance_millimes < total:
        reply += f" Rasidek {dt(w.balance_millimes)} ma ykaffich lkol."
    return reply, {"href": f"/c/wallet?tab=bill&provider={first.provider}&amount={first.amount_millimes / 1000:g}",
                   "label": f"Khalles {first.provider}"}


def insurance(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    act = {"href": "/c/services#assurance", "label": "Assurance mte3i"}
    total = db.scalar(select(func.coalesce(func.sum(InsuranceContrib.millimes), 0))
                      .where(InsuranceContrib.user_id == user.id))
    month = db.scalar(select(func.coalesce(func.sum(InsuranceContrib.millimes), 0))
                      .where(InsuranceContrib.user_id == user.id,
                             InsuranceContrib.created_at >= _month_start(datetime.now())))
    if not user.insurance_opt_in:
        reply = ("Mazelt mouch m2amen. Assurance accident bel kilo: 5 millimes 3la kol kilo tbi3ou, "
                 "tet5sem wa7adha mel bi3a (600 kg = 3 DT fel chhar), bla prime kbira. Tnajjem tfa33elha bel PIN.")
        if total:
            reply += f" 9bal dfa3t {dt(total)} f majmou3."
        return reply, {**act, "label": "Fa33el el assurance"}
    reply = "Enti m2amen contre les accidents. "
    if total:
        reply += f"Had chhar dfa3t {dt(month)}, w f majmou3 {dt(total)}. "
    else:
        reply += "Mazel ma t5sem chay: tebda m3a el bi3a el jeya. "
    reply += "Tdfa3 5 millimes 3la kol kilo, w el montant yban 3al ticket."
    return reply, act


def advance(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    from app.services.insights import advance_offer
    o = advance_offer(db, user)
    act = {"href": "/c/services#tasbi9a", "label": "Tasbi9a"}
    if o["active"]:
        a = o["active"]
        return (f"3andek tasbi9a en cours: b9a {dt(a.remaining_millimes)}. Tetkhlass wa7adha: "
                f"{a.retain_pct} % men kol bi3a.", act)
    if o["eligible"]:
        p = o["partner"].name if o["partner"] else "el partenaire"
        return (f"Tnajjem te5ou tasbi9a b {dt(o['amount'])} men {p} (frais {dt(o['fee'])}). "
                f"Dakhlek el jem3a jeya ~{dt(o['forecast'])}; tetkhlass b 20 % men kol bi3a.", act)
    return f"Tawa ma tnajjemch te5ou tasbi9a: {o['why']}", act


def savings(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    from app.services.insights import coach
    w = get_wallet(db, user)
    goal = db.scalar(select(SavingsGoal).where(SavingsGoal.user_id == user.id, SavingsGoal.status == "active")
                     .order_by(SavingsGoal.created_at.desc()))
    act = {"href": "/c/goals", "label": "Ahdefi"}
    if not goal:
        c = coach(db, user, None)
        reply = f"Fel tawfir 3andek {dt(w.savings_millimes)}. "
        reply += (c["text"].split(" Ken t7eb")[0] if c["monthly"] else
                  "A5tar hadaf (kima charrette) w nwarrik 9addech twaffer kol chhar.")
        return reply, act
    c = coach(db, user, goal)
    reply = (f"Waffart {dt(goal.saved_millimes)} men {dt(goal.target_millimes)} l « {goal.title} » ({goal.pct} %). "
             f"B9alek {dt(c['left'])}")
    reply += f": b {dt(c['plan'])} fel chhar, twesel ba3d {c['months']} chhour." if c.get("months") else "."
    return reply, act


def limit(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    w = get_wallet(db, user)
    room = max(0, LEVEL1_CAP - w.balance_millimes)
    return (f"Wallet niveau 1 mahdoud b {dt(LEVEL1_CAP)}. Tawa fih {dt(w.balance_millimes)}, "
            f"ya3ni tnajjem tzid {dt(room)}.", {"href": "/c/wallet", "label": "Flousi"})


def credit(db: Session, user: User, ent: dict) -> tuple[str, dict]:
    from app.services.scoring import TIERS, compute
    res = compute(db, user)
    tier = res["tier"]
    act = {"href": "/c/score", "label": "Score w paliers"}
    base = "Raskl ma ysallefch flous: el crédit ykoun m3a banque walla microfinance, w el décision 3and insen. "
    if tier >= 3:
        return base + (f"Score mte3ek {res['total']}/100 w enti f palier {tier}: tnajjem t3adda dossier "
                       "microcrédit. A3ti consentement lel partenaire men « Services »."), \
            {"href": "/c/services", "label": "Services"}
    nxt = TIERS[min(tier, 2)]
    return base + (f"Tawa enti f palier {tier} (score {res['total']}/100). Bech tousel l « {nxt[1]} » lezmek: "
                   f"{nxt[2]}."), act


BUILDERS = {"balance": balance, "income": income, "spending": spending, "history": history,
            "bills_due": bills_due, "insurance": insurance, "advance": advance, "savings": savings,
            "limit": limit, "credit": credit}
