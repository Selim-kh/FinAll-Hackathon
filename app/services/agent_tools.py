"""Tools of the Raskl assistant: read the collector's real data, and prepare actions.

Read tools return plain dicts (amounts in DT). Money never moves here: `prepare_action` validates the request and
stores an AssistantAction that runs only after the user re-enters the PIN (`execute_action`).
"""
import math
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (Advance, AssistantAction, Bill, InsuranceContrib, Material, PointsLedger, Sale, SaleItem,
                        SaleParticipant, SavingsGoal, User, WalletTransaction)
from app.services import audit
from app.services import wallet as wallet_svc
from app.services.accounts import find_by_identifier

INSURANCE_MILLIMES_PER_KG = 5


def _dt(m: int | float | None) -> float:
    return round((m or 0) / 1000, 3)


def _since(period: str) -> tuple[datetime, datetime, str]:
    now = datetime.now()
    month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        return now - timedelta(days=7), now, "7 derniers jours"
    if period == "last_month":
        prev = (month - timedelta(days=1)).replace(day=1)
        return prev, month, f"mois de {prev:%m/%Y}"
    if period == "3months":
        return now - timedelta(days=90), now, "90 derniers jours"
    if period == "all":
        return datetime(2000, 1, 1), now, "depuis le début"
    return month, now, f"mois en cours ({now:%m/%Y})"


def _due_bills(db: Session, user: User) -> list[Bill]:
    return db.scalars(select(Bill).where(Bill.user_id == user.id, Bill.status == "due").order_by(Bill.id)).all()


def _active_goals(db: Session, user: User) -> list[SavingsGoal]:
    return db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user.id, SavingsGoal.status == "active")
                      .order_by(SavingsGoal.created_at)).all()


def _points_balance(db: Session, user: User) -> int:
    return db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                     .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted"))


# ------------------------------------------------------------------ read tools

def get_wallet_overview(db: Session, user: User, **_) -> dict:
    w = wallet_svc.get_wallet(db, user)
    adv = db.scalar(select(Advance).where(Advance.user_id == user.id, Advance.status == "active"))
    bills = _due_bills(db, user)
    pending = db.scalar(select(func.count()).select_from(AssistantAction)
                        .where(AssistantAction.user_id == user.id, AssistantAction.status == "pending"))
    return {"balance_dt": _dt(w.balance_millimes), "savings_dt": _dt(w.savings_millimes),
            "cap_dt": _dt(wallet_svc.LEVEL1_CAP), "room_under_cap_dt": _dt(wallet_svc.LEVEL1_CAP - w.balance_millimes),
            "active_advance_remaining_dt": _dt(adv.remaining_millimes) if adv else None,
            "due_bills_count": len(bills), "due_bills_total_dt": _dt(sum(b.amount_millimes for b in bills)),
            "actions_waiting_for_pin": pending}


def get_income(db: Session, user: User, period: str = "month", **_) -> dict:
    start, end, label = _since(period)
    rows = db.execute(
        select(Sale.id, Sale.confirmed_at, Sale.total_millimes, SaleParticipant.share_pct)
        .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
        .where(SaleParticipant.collector_id == user.id, Sale.status == "confirmed",
               Sale.confirmed_at >= start, Sale.confirmed_at < end)).all()
    total = sum(t * s // 100 for _, _, t, s in rows)
    by_mat: dict[str, float] = {}
    if rows:
        for code, g, share in db.execute(
                select(Material.code, SaleItem.weight_g, SaleParticipant.share_pct)
                .join(SaleItem, SaleItem.material_id == Material.id)
                .join(SaleParticipant, SaleParticipant.sale_id == SaleItem.sale_id)
                .where(SaleItem.sale_id.in_([r[0] for r in rows]), SaleParticipant.collector_id == user.id)):
            by_mat[code] = round(by_mat.get(code, 0) + g / 1000 * share / 100, 1)
    from app.services.scoring import collector_income
    last90 = collector_income(db, user.id, datetime.now() - timedelta(days=90))
    pending = db.scalar(select(func.count()).select_from(Sale).join(SaleParticipant)
                        .where(SaleParticipant.collector_id == user.id, Sale.status == "pending_confirmation",
                               SaleParticipant.confirmed.is_(False)))
    return {"period": label, "income_dt": _dt(total), "confirmed_sales": len(rows), "kg_by_material": by_mat,
            "average_monthly_income_last_3_months_dt": _dt(sum(a for _, a in last90) / 3) if last90 else 0,
            "sales_waiting_for_confirmation": pending,
            "note": "Revenu = part du collecteur dans les ventes confirmées (duo partagé 50/50)."}


def get_spending(db: Session, user: User, period: str = "month", **_) -> dict:
    start, end, label = _since(period)
    w = wallet_svc.get_wallet(db, user)
    rows = db.execute(select(WalletTransaction.type, func.sum(WalletTransaction.amount_millimes), func.count())
                      .where(WalletTransaction.wallet_id == w.id, WalletTransaction.amount_millimes < 0,
                             WalletTransaction.created_at >= start, WalletTransaction.created_at < end)
                      .group_by(WalletTransaction.type)).all()
    by_type = {t: {"total_dt": _dt(-s), "count": n} for t, s, n in rows}
    moved_to_savings = by_type.pop("savings_in", {"total_dt": 0})["total_dt"]
    return {"period": label, "spent_dt": round(sum(v["total_dt"] for v in by_type.values()), 3),
            "by_type": by_type, "moved_to_savings_dt": moved_to_savings,
            "types": "withdraw=retrait cash, transfer_out=envoi, bill=facture, topup=recharge, "
                     "insurance=assurance, advance_repay=remboursement avance"}


def get_transactions(db: Session, user: User, limit: int = 5, type: str | None = None, **_) -> dict:
    w = wallet_svc.get_wallet(db, user)
    q = select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)
    if type:
        q = q.where(WalletTransaction.type == type)
    txs = db.scalars(q.order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())
                     .limit(max(1, min(int(limit or 5), 20)))).all()
    return {"transactions": [{"date": f"{t.created_at:%d/%m/%Y %H:%M}", "type": t.type,
                              "amount_dt": _dt(t.amount_millimes), "label": t.label} for t in txs]}


def get_bills(db: Session, user: User, **_) -> dict:
    paid = db.scalars(select(Bill).where(Bill.user_id == user.id, Bill.status == "paid")
                      .order_by(Bill.paid_at.desc()).limit(3)).all()
    return {"due": [{"provider": b.provider, "what": wallet_svc.BILL_PROVIDERS.get(b.provider), "ref": b.ref,
                     "amount_dt": _dt(b.amount_millimes)} for b in _due_bills(db, user)],
            "recently_paid": [{"provider": b.provider, "amount_dt": _dt(b.amount_millimes),
                               "paid_at": f"{b.paid_at:%d/%m/%Y}" if b.paid_at else None} for b in paid],
            "providers": wallet_svc.BILL_PROVIDERS, "mobile_operators": list(wallet_svc.OPERATORS)}


def get_insurance(db: Session, user: User, **_) -> dict:
    month = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = db.scalar(select(func.coalesce(func.sum(InsuranceContrib.millimes), 0))
                      .where(InsuranceContrib.user_id == user.id))
    this_month = db.scalar(select(func.coalesce(func.sum(InsuranceContrib.millimes), 0))
                           .where(InsuranceContrib.user_id == user.id, InsuranceContrib.created_at >= month))
    return {"enrolled": bool(user.insurance_opt_in), "product": "Micro-assurance accident au kilo (assureur agréé, démo)",
            "price": f"{INSURANCE_MILLIMES_PER_KG} millimes par kg vendu, retenus automatiquement sur la vente",
            "example": "600 kg/mois = 3 DT/mois", "paid_this_month_dt": _dt(this_month), "paid_total_dt": _dt(total),
            "how_to_change": "prepare_action kind=insurance (activer/désactiver, PIN requis)",
            "limits": "Couverture exacte, plafonds et mois sans vente à définir avec l'assureur (prototype)."}


def get_advance(db: Session, user: User, **_) -> dict:
    from app.services.insights import advance_offer
    o = advance_offer(db, user)
    a = o["active"]
    return {"eligible_now": o["eligible"], "reason_if_not": o["why"],
            "offer_amount_dt": _dt(o["amount"]), "fee_dt": _dt(o["fee"]),
            "forecast_next_week_income_dt": _dt(o["forecast"]),
            "partner": o["partner"].name if o["partner"] else None,
            "repayment": "20 % retenus sur chaque vente jusqu'au remboursement",
            "rules": "3 mois d'historique minimum, une seule avance à la fois, max 25 % de la prévision et 25 DT",
            "active_advance": {"remaining_dt": _dt(a.remaining_millimes), "amount_dt": _dt(a.amount_millimes)}
            if a else None}


def get_savings(db: Session, user: User, **_) -> dict:
    from app.services.insights import coach
    w = wallet_svc.get_wallet(db, user)
    goals = _active_goals(db, user)
    c = coach(db, user, goals[0] if goals else None)
    return {"savings_dt": _dt(w.savings_millimes),
            "goals": [{"id": g.id, "title": g.title, "target_dt": _dt(g.target_millimes),
                       "saved_dt": _dt(g.saved_millimes), "pct": g.pct,
                       "monthly_plan_dt": _dt(g.monthly_plan_millimes) if g.monthly_plan_millimes else None}
                      for g in goals],
            "coach": {"monthly_income_dt": _dt(c["monthly"]), "monthly_bills_dt": _dt(c["bills"]),
                      "suggested_monthly_saving_dt": _dt(c["suggested"]),
                      "months_to_first_goal": c.get("months")}}


def simulate_savings(db: Session, user: User, target_dt: float, monthly_dt: float | None = None,
                     already_saved_dt: float = 0, **_) -> dict:
    from app.services.insights import coach
    c = coach(db, user, None)
    left = max(0.0, float(target_dt) - float(already_saved_dt or 0))
    monthly = float(monthly_dt) if monthly_dt else (_dt(c["suggested"]) or 20.0)
    months = math.ceil(left / monthly) if monthly > 0 else None
    income = _dt(c["monthly"])
    return {"target_dt": target_dt, "left_dt": left, "monthly_dt": monthly, "months": months,
            "monthly_income_dt": income,
            "share_of_income_pct": round(100 * monthly / income) if income else None,
            "advice": "Au-delà de ~15-20 % du revenu, l'effort devient difficile à tenir."}


def get_credit_readiness(db: Session, user: User, **_) -> dict:
    from app.services.insights import coach
    from app.services.scoring import TIERS, compute
    res = compute(db, user)
    c = coach(db, user, None)
    tier = res["tier"]
    return {"score": res["total"], "confidence": res["confidence"], "current_tier": tier,
            "active_months": res["active_months"],
            "tiers": [{"tier": n, "name": name, "condition": cond, "opens": opens} for n, name, cond, opens in TIERS],
            "next_tier": next(({"tier": n, "name": name, "condition": cond} for n, name, cond, _ in TIERS
                               if n == tier + 1), None),
            "score_breakdown": [{"dimension": d["title"], "weight": d["weight"], "pct": d.get("pct"),
                                 "known": d.get("known"), "tips": d.get("tips", [])} for d in res["breakdown"]],
            "monthly_income_dt": _dt(c["monthly"]), "affordable_monthly_installment_dt": _dt(c["installment"]),
            "key_facts": ["Raskl ne prête pas : le crédit vient d'une banque ou d'une microfinance partenaire, "
                          "la décision reste humaine.",
                          "Il n'y a PAS de somme à déposer pour obtenir un crédit : ce qui compte, c'est la "
                          "régularité des ventes confirmées, la gestion du wallet (factures, épargne), la fiabilité.",
                          "Épargner et payer ses factures via le wallet ajoute de la preuve (dimension wallet, 25 %).",
                          "Points, kilos et parrainages n'entrent jamais dans le score."]}


def get_points_and_referral(db: Session, user: User, **_) -> dict:
    return {"points_balance": _points_balance(db, user), "referral_code": user.referral_code,
            "referral_bonus": "50 points pour le parrain, 20 pour le nouveau après sa 1re vente confirmée",
            "rewards": "gants 150, sacs 250, remise 300, transport 400, charrette 2000 points"}


SCREENS = {"wallet": ("/c/wallet", "Flousi"), "sales": ("/c/sales", "3amaliyeti"), "score": ("/c/score", "Score"),
           "goals": ("/c/goals", "Ahdefi"), "points": ("/c/points", "No9ati"), "referral": ("/c/referral", "Jib sa7bek"),
           "card": ("/c/card", "El carte"), "services": ("/c/services", "Khadamet"),
           "insurance": ("/c/services#assurance", "Assurance"), "advance": ("/c/services#tasbi9a", "Tasbi9a"),
           "hotspots": ("/c/hotspots", "Win nal9a akther?"), "nearby": ("/c/nearby", "Points 9rib"),
           "home": ("/c", "Ra2isiya")}


def open_screen(db: Session, user: User, screen: str, **_) -> dict:
    href, label = SCREENS.get(screen, SCREENS["home"])
    return {"link": {"href": href, "label": label}}


def create_savings_goal(db: Session, user: User, title: str, target_dt: float, monthly_dt: float | None = None,
                        **_) -> dict:
    target = wallet_svc.parse_amount(str(target_dt))
    monthly = wallet_svc.parse_amount(str(monthly_dt)) if monthly_dt else None
    g = SavingsGoal(user_id=user.id, title=(title or "Hadaf jdid").strip()[:120], target_millimes=target,
                    monthly_plan_millimes=monthly)
    db.add(g)
    db.flush()
    audit.log(db, "goal_created", actor_id=user.id, title=g.title, via="assistant")
    return {"created": True, "goal_id": g.id, "title": g.title, "target_dt": _dt(target),
            "link": {"href": "/c/goals", "label": "Ahdefi"}}


# ------------------------------------------------------------------ actions (PIN required)

ACTION_KINDS = ("bill", "topup", "withdraw", "transfer", "save_goal", "insurance", "advance")


class ActionError(Exception):
    pass


def prepare_action(db: Session, user: User, kind: str, amount_dt: float | None = None, provider: str | None = None,
                   bill_ref: str | None = None, recipient: str | None = None, operator: str | None = None,
                   phone: str | None = None, goal_id: int | None = None, **_) -> dict:
    """Validate and store a pending action. Returns what the user must confirm with the PIN."""
    if kind not in ACTION_KINDS:
        raise ActionError(f"Action inconnue: {kind}")
    w = wallet_svc.get_wallet(db, user)
    amount = wallet_svc.parse_amount(str(amount_dt)) if amount_dt else None
    params: dict = {}
    if kind == "bill":
        prov = next((p for p in wallet_svc.BILL_PROVIDERS if p.lower() == (provider or "").lower()), None)
        due = [b for b in _due_bills(db, user) if not prov or b.provider == prov]
        if not prov and len(due) != 1:
            raise ActionError("Quel fournisseur ? (STEG, SONEDE, Ooredoo, TT, Orange)")
        bill = next((b for b in due if not bill_ref or b.ref == bill_ref), None)
        prov = prov or bill.provider
        if bill and not amount:
            amount, bill_ref = bill.amount_millimes, bill.ref
        if not amount or not bill_ref:
            raise ActionError(f"Aucune facture {prov} en attente connue : il faut la référence et le montant.")
        params = {"provider": prov, "ref": bill_ref, "amount": amount}
        summary = f"Khlas factourat {prov} ({bill_ref}) : {amount / 1000:.3f} DT mel wallet"
    elif kind == "topup":
        op = next((o for o in wallet_svc.OPERATORS if o.lower() == (operator or "").lower()), None)
        if not op:
            raise ActionError("Quel opérateur ? (Ooredoo, Orange, TT)")
        num = (phone or user.phone or "").strip()
        if not amount or not num:
            raise ActionError("Il faut le montant et le numéro à recharger.")
        params = {"operator": op, "phone": num, "amount": amount}
        summary = f"Recharge {op} {num} : {amount / 1000:.3f} DT"
    elif kind == "withdraw":
        raise ActionError("Le retrait cash ne se fait pas dans l'application : l'utilisateur va à un point de "
                          "collecte, l'agent saisit le montant et l'utilisateur tape son PIN sur l'écran du point. "
                          "Propose open_screen('nearby') pour voir les points proches.")
    elif kind == "transfer":
        target = find_by_identifier(db, recipient or "")
        if not target or target.role not in ("collector", "point") or target.status != "active"                 or target.id == user.id:
            raise ActionError("Destinataire introuvable : donne son numéro de téléphone ou son code carte (B-xxxxx).")
        if not amount:
            raise ActionError("Combien veux-tu envoyer ?")
        fee = wallet_svc.transfer_fee(amount)
        params = {"to": recipient, "amount": amount, "fee": fee, "to_name": target.full_name}
        summary = f"Ab3ath {amount / 1000:.3f} DT l {target.full_name} (frais {fee / 1000:.3f} DT)"
    elif kind == "save_goal":
        goals = _active_goals(db, user)
        goal = next((g for g in goals if g.id == goal_id), goals[0] if len(goals) == 1 else None)
        if not goal:
            raise ActionError("Quel objectif ? Utilise get_savings pour l'id." if goals else
                              "Aucun objectif actif : crée-le d'abord (create_savings_goal).")
        if not amount:
            raise ActionError("Combien mettre de côté ?")
        params = {"goal_id": goal.id, "amount": amount}
        summary = (f"7ott {amount / 1000:.3f} DT fel cha9a9a « {goal.title} » "
                   f"(msakkra 7atta tousel l {goal.target_millimes / 1000:.0f} DT)")
    elif kind == "insurance":
        params = {"enable": not user.insurance_opt_in}
        summary = ("Fa33el el assurance bel kilo (5 millimes/kg)" if params["enable"]
                   else "7abbes el assurance bel kilo")
    else:  # advance
        from app.services.insights import advance_offer
        o = advance_offer(db, user)
        if not o["eligible"]:
            raise ActionError(f"Avance impossible : {o['why']}")
        params = {"amount": o["amount"]}
        summary = f"Tasbi9a {o['amount'] / 1000:.0f} DT men {o['partner'].name} (frais {o['fee'] / 1000:.2f} DT)"
    outflow = kind in ("bill", "topup", "withdraw", "transfer", "save_goal")
    cost = params["amount"] + params.get("fee", 0) if outflow else 0
    if outflow and cost > w.balance_millimes:
        raise ActionError(f"Solde insuffisant : {w.balance_millimes / 1000:.3f} DT disponibles.")
    # several actions may wait ("khalles el dhaw w el me"); the same request twice replaces the older one
    for old in db.scalars(select(AssistantAction).where(AssistantAction.user_id == user.id,
                                                        AssistantAction.status == "pending",
                                                        AssistantAction.kind == kind)):
        if old.params == params:
            old.status = "cancelled"
    act = AssistantAction(user_id=user.id, kind=kind, params=params, summary=summary)
    db.add(act)
    db.flush()
    return {"action_id": act.id, "summary": summary, "status": "waiting_for_pin",
            "balance_after_dt": _dt(w.balance_millimes - cost) if outflow else None}


def execute_action(db: Session, user: User, act: AssistantAction) -> str:
    """Runs a pending action (the caller has already checked the PIN). Returns the success message."""
    p = act.params
    if act.kind == "bill":
        wallet_svc.pay_bill(db, user, p["provider"], p["ref"], p["amount"])
        msg = f"Factourat {p['provider']} tkhalset ({p['amount'] / 1000:.3f} DT)."
    elif act.kind == "topup":
        wallet_svc.topup(db, user, p["operator"], p["phone"], p["amount"])
        msg = f"Recharge {p['operator']} {p['amount'] / 1000:.3f} DT temmet."
    elif act.kind == "transfer":
        target = wallet_svc.transfer(db, user, p["to"], p["amount"])
        msg = f"Ba3tht {p['amount'] / 1000:.3f} DT l {target.full_name} (frais {wallet_svc.transfer_fee(p['amount']) / 1000:.3f} DT)."
    elif act.kind == "save_goal":
        goal = db.get(SavingsGoal, p["goal_id"])
        if not goal or goal.user_id != user.id:
            raise wallet_svc.WalletError("Hadaf mouch mawjoud.")
        wallet_svc.save_to_goal(db, user, goal, p["amount"])
        msg = f"Zidt {p['amount'] / 1000:.3f} DT fel cha9a9a « {goal.title} » ({goal.pct} %)."
    elif act.kind == "insurance":
        user.insurance_opt_in = bool(p["enable"])
        audit.log(db, "insurance_opt", actor_id=user.id, on=user.insurance_opt_in, via="assistant")
        msg = "Assurance bel kilo mfa3la." if user.insurance_opt_in else "Assurance bel kilo t7abset."
    elif act.kind == "advance":
        from app.services.insights import accept_advance
        try:
            adv = accept_advance(db, user)
        except ValueError as exc:
            raise wallet_svc.WalletError(str(exc)) from None
        msg = f"Tasbi9a {adv.amount_millimes / 1000:.0f} DT dakhlet lel wallet."
    else:
        raise wallet_svc.WalletError("Action inconnue.")
    act.status, act.result = "done", msg
    from app.services import scoring
    scoring.record(db, user, msg[:80])
    w = wallet_svc.get_wallet(db, user)
    return msg + f" Rasidek tawa {w.balance_millimes / 1000:.3f} DT."


# ------------------------------------------------------------------ tool schemas for Claude

def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


PERIOD = {"type": "string", "enum": ["week", "month", "last_month", "3months", "all"],
          "description": "week = 7 derniers jours, month = mois en cours (défaut), last_month, 3months, all"}

TOOLS = [
    {"name": "get_wallet_overview", "description": "Solde du wallet, épargne, plafond 1500 DT, avance en cours, "
     "factures dues, actions en attente de PIN.", "input_schema": _obj({})},
    {"name": "get_income", "description": "Revenus du collecteur (ventes confirmées) sur une période, kg par matière, "
     "moyenne mensuelle, ventes en attente.", "input_schema": _obj({"period": PERIOD})},
    {"name": "get_spending", "description": "Dépenses du wallet sur une période, par type (retrait, envoi, facture, "
     "recharge, assurance...).", "input_schema": _obj({"period": PERIOD})},
    {"name": "get_transactions", "description": "Dernières opérations du wallet (optionnellement filtrées par type).",
     "input_schema": _obj({"limit": {"type": "integer", "description": "1-20, défaut 5"},
                           "type": {"type": "string", "description": "sale_credit, withdraw, transfer_in, "
                                    "transfer_out, bill, topup, savings_in, insurance, advance_in, advance_repay"}})},
    {"name": "get_bills", "description": "Factures dues (avec référence et montant), factures payées récemment, "
     "fournisseurs et opérateurs disponibles.", "input_schema": _obj({})},
    {"name": "get_insurance", "description": "Micro-assurance accident au kilo : inscrit ou non, montants payés, "
     "prix, conditions.", "input_schema": _obj({})},
    {"name": "get_advance", "description": "Avance sur collecte (Tasbi9a) : éligibilité, montant proposé, frais, "
     "avance en cours.", "input_schema": _obj({})},
    {"name": "get_savings", "description": "Épargne, objectifs (avec id et progression), recommandation du coach.",
     "input_schema": _obj({})},
    {"name": "simulate_savings", "description": "Calcule en combien de mois on atteint un montant, ou l'effort "
     "mensuel, par rapport au revenu du collecteur.",
     "input_schema": _obj({"target_dt": {"type": "number"}, "monthly_dt": {"type": "number"},
                           "already_saved_dt": {"type": "number"}}, ["target_dt"])},
    {"name": "get_credit_readiness", "description": "Score /100 expliqué, palier d'inclusion actuel et suivant, ce "
     "qui manque pour accéder au crédit, mensualité supportable. À utiliser pour toute question crédit/prêt/score.",
     "input_schema": _obj({})},
    {"name": "get_points_and_referral", "description": "Points, code de parrainage, bonus, cadeaux.",
     "input_schema": _obj({})},
    {"name": "create_savings_goal", "description": "Crée un objectif d'épargne (pas d'argent déplacé, pas de PIN). "
     "Seulement si l'utilisateur le demande.",
     "input_schema": _obj({"title": {"type": "string"}, "target_dt": {"type": "number"},
                           "monthly_dt": {"type": "number"}}, ["title", "target_dt"])},
    {"name": "prepare_action", "description": "Prépare une opération d'argent demandée par l'utilisateur (payer une "
     "facture, recharger un téléphone, envoyer (frais 1 %), épargner dans une cha9a9a, activer/désactiver l'assurance, "
     "accepter l'avance). Rien n'est exécuté : l'opération attend que l'utilisateur tape son PIN sur la carte de "
     "confirmation affichée. Si une info manque, l'outil renvoie une erreur qui dit quoi demander.",
     "input_schema": _obj({"kind": {"type": "string", "enum": list(ACTION_KINDS)},
                           "amount_dt": {"type": "number", "description": "montant en DT (bill: laisser vide pour "
                                         "payer une facture due connue)"},
                           "provider": {"type": "string", "description": "bill: STEG (électricité/gaz, « dhaw »), "
                                        "SONEDE (eau, « el me »), Ooredoo, TT, Orange"},
                           "bill_ref": {"type": "string"},
                           "recipient": {"type": "string", "description": "transfer: téléphone ou code carte B-xxxxx"},
                           "operator": {"type": "string", "description": "topup: Ooredoo, Orange, TT"},
                           "phone": {"type": "string", "description": "topup: numéro (défaut: le sien)"},
                           "goal_id": {"type": "integer"}}, ["kind"])},
    {"name": "open_screen", "description": "Donne un lien vers un écran de l'app quand c'est utile (carte des coins, "
     "carte Raskl, parrainage...).",
     "input_schema": _obj({"screen": {"type": "string", "enum": list(SCREENS)}}, ["screen"])},
]

HANDLERS = {"get_wallet_overview": get_wallet_overview, "get_income": get_income, "get_spending": get_spending,
            "get_transactions": get_transactions, "get_bills": get_bills, "get_insurance": get_insurance,
            "get_advance": get_advance, "get_savings": get_savings, "simulate_savings": simulate_savings,
            "get_credit_readiness": get_credit_readiness, "get_points_and_referral": get_points_and_referral,
            "create_savings_goal": create_savings_goal, "prepare_action": prepare_action, "open_screen": open_screen}
