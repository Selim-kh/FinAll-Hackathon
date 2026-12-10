"""Full journal of a collector: every money movement, every no9ta, every parrainage and every penalty, grouped
under the score change that counted it. Read-only: built from the ledgers, nothing new is stored."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PointsLedger, Referral, SaleParticipant, User, Wallet, WalletTransaction
from app.services import scoring

# wallet type -> (label, kind, what it does to the score)
MONEY = {
    "sale_credit": ("Bi3a m2akda (flous fel wallet)", "money", "Ydakhel fel Nachat w Fiabilité (bi3a m2akda men point)."),
    "wait_bonus": ("Prime mte3 el stanna (délai 72 h)", "money", "Flous zeyda: el point khallas b ta5ir. Ma tna9sech men score."),
    "withdraw": ("Retrait cash", "money", "Normal. Ken tfaragh el wallet dima, el axe Wallet yatla3 b chwaya."),
    "bill": ("Khlas factoura", "money", "Ydakhel fel Engagements: factoura mkhalsa = sérieux."),
    "insurance": ("Assurance bel kilo", "money", "Ydakhel fel Engagements: cotisation régulière."),
    "savings_in": ("Tawfir (cha9a9a)", "money", "Ydakhel fel Wallet: ken tawfir net (ma tkassarch ba3d), y3ali."),
    "savings_out": ("Kassart cha9a9a", "money", "El tawfir net yon9os; ma famech 3o9ouba ken wsolt l hadfek."),
    "advance_in": ("Avance (sbi9a)", "money", "Dayn: y7seb fel Engagements ki trajja3ha fel wa9t."),
    "advance_repay": ("Rajja3t el avance", "money", "Ydakhel fel Engagements: rajja3t fel wa9t = +."),
    "transfer_in": ("Transfert jé", "money", "Flous dakhla. Ma tbadalch el score wa7adha."),
    "transfer_out": ("Transfert mché", "money", "Flous kharja. Ma tbadalch el score wa7adha."),
    "topup": ("Dépôt fel wallet", "money", "Ydakhel fel Wallet (flous mrakna)."),
    "recharge": ("Recharge", "money", "Ydakhel fel Wallet."),
    "deposit": ("Dépôt cash b carte", "money", "Ydakhel fel Wallet."),
    "cash_in": ("Dépôt cash", "money", "Ydakhel fel Wallet."),
    "fee": ("Frais", "money", "Frais el service."),
}

POINTS = {
    "sale": "No9at 3al bi3a",
    "welcome": "Mar7ba (bienvenue)",
    "referral": "Parrainage",
    "duo": "Duo",
    "group": "Jam3a",
    "campaign": "Campagne",
    "goal": "Hadaf twesel (cha9a9a 7a9i9iya)",
    "wait": "Stannit el khlas",
    "loyalty": "Wafa (rja3t l nafs el point)",
    "gift": "Hdiya (ma tna9sech men no9atek)",
    "point_onboard": "Inscription point",
    "report_sanction": "3o9ouba: signalement mathbout",
    "wrong_weight": "3o9ouba: wazn ghalet",
    "not_paid": "3o9ouba: déclaration ghalta",
}
POINTS_NOTE = "El no9at ma ydkhlouch fel score financier: ybadlouhom b hdeyat."

REF_TYPES = {"individual": "sa7bek", "duo_new": "duo m3a sa7bek jdid", "duo_members": "duo", "group": "jam3a",
             "point": "point de collecte"}


def _name(u: User | None) -> str:
    if not u:
        return "—"
    return (u.full_name or u.phone or "—").split()[0]


def build(db: Session, user: User, limit_groups: int = 200) -> dict:
    hist = scoring.history(db, user.id, limit=200)
    items: list[dict] = []

    w = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    if w:
        for t in db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)):
            label, _, why = MONEY.get(t.type, (t.label, "money", ""))
            items.append({"at": t.created_at, "kind": "money", "title": label, "detail": t.label,
                          "money": t.amount_millimes, "pts": None, "why": why, "penalty": False})

    refs = {r.id: r for r in db.scalars(select(Referral).where(Referral.sponsor_id == user.id))}
    mine = db.scalar(select(Referral).where(Referral.newcomer_id == user.id))  # who brought me
    by_newcomer = {r.newcomer_id: r for r in refs.values()}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(
        [r.newcomer_id for r in refs.values()] + ([mine.sponsor_id] if mine else []) or [0])))}
    for p in db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id)):
        neg = p.amount < 0 or p.status == "cancelled"
        kind = "penalty" if neg else ("referral" if p.reason in ("referral", "duo", "group") else "points")
        detail = ""
        if p.reason == "referral":
            # ref_id is the sale that unlocked the bonus: its collector is the newcomer
            cids = set(db.scalars(select(SaleParticipant.collector_id).where(
                SaleParticipant.sale_id == p.ref_id))) if p.ref_id else set()
            r = next((by_newcomer[c] for c in cids if c in by_newcomer), None)
            if not r and len(refs) == 1 and not (mine and user.id in cids):
                r = next(iter(refs.values()))
            if r:
                detail = f"Jebt {_name(users.get(r.newcomer_id))} ({REF_TYPES.get(r.type, r.type)}) — 3mal awel bi3a m2akda"
            elif mine:
                detail = f"{_name(users.get(mine.sponsor_id))} jebek l Raskl — bonus mte3 awel bi3a mte3ek"
        elif p.status in ("pending", "locked"):
            detail = "Msakra 7atta awel bi3a / vérification"
        elif p.status == "cancelled":
            detail = "Tlghet (annulée)"
        items.append({"at": p.created_at, "kind": kind, "title": POINTS.get(p.reason, p.reason), "detail": detail,
                      "money": None, "pts": p.amount, "status": p.status,
                      "why": ("Mna9sa men no9atek. " if neg else "") + POINTS_NOTE, "penalty": neg})

    # parrainages still waiting: show what will come and why not yet
    for r in refs.values():
        if r.status == "pending":
            items.append({"at": r.created_at, "kind": "referral", "title": "Parrainage en attente",
                          "detail": f"{_name(users.get(r.newcomer_id))} ({REF_TYPES.get(r.type, r.type)}) mazel ma 3mal awel bi3a m2akda",
                          "money": None, "pts": None, "status": "pending",
                          "why": "El no9at yetzadou ki y3ammel awel bi3a m2akda (anti-triche).", "penalty": False})

    items.sort(key=lambda i: i["at"])

    # attach every item to the first score snapshot at or after it: that snapshot is the one that counted it
    groups, k = [], 0
    for h in hist:
        g = {"at": h["at"], "reason": h["reason"], "delta": h["delta"], "total": h["total"], "moved": h["moved"],
             "new": h["new"], "confidence": h["confidence"], "rows": []}
        while k < len(items) and items[k]["at"] <= h["at"]:
            g["rows"].append(items[k])
            k += 1
        groups.append(g)
    rest = items[k:]
    if rest:
        groups.append({"at": rest[-1]["at"], "reason": "Mazel ma t7asbouch fel score (y7seb fel mise à jour jaya)",
                       "delta": None, "total": None, "moved": [], "new": [], "confidence": None, "rows": rest,
                       "open": True})
    for g in groups:
        g["rows"].sort(key=lambda i: i["at"], reverse=True)
        g["penalty"] = (g["delta"] or 0) < 0 or any(i["penalty"] for i in g["rows"])
        g["kinds"] = sorted({i["kind"] for i in g["rows"]} | ({"score"} if g["delta"] else set())
                            | ({"penalty"} if g["penalty"] else set()))

    money_in = sum(i["money"] for i in items if i["money"] and i["money"] > 0)
    money_out = -sum(i["money"] for i in items if i["money"] and i["money"] < 0)
    granted = [i for i in items if i["pts"] and i.get("status") == "granted"]
    totals = {
        "money_in": money_in, "money_out": money_out,
        "pts_won": sum(i["pts"] for i in granted if i["pts"] > 0),
        "pts_lost": -sum(i["pts"] for i in granted if i["pts"] < 0),
        "pts_ref": sum(i["pts"] for i in granted if i["kind"] == "referral"),
        "n_ref": sum(1 for r in refs.values() if r.status == "granted"),
        "n_ref_wait": sum(1 for r in refs.values() if r.status == "pending"),
        "score_up": sum(g["delta"] for g in groups if g["delta"] and g["delta"] > 0),
        "score_down": -sum(g["delta"] for g in groups if g["delta"] and g["delta"] < 0),
        "n_pen": sum(1 for g in groups if g["penalty"]),
    }
    groups.reverse()
    return {"groups": groups[:limit_groups], "totals": totals, "n_items": len(items), "n_groups": len(groups)}
