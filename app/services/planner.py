"""Savings planner ("AI plan") for a goal / cha9a9a.

Model: Monte Carlo bootstrap on the collector's OWN weekly income (last 26 weeks, confirmed sales only).
We replay 1,000 possible futures by drawing past weeks at random (good weeks, empty weeks, everything that
really happened), save a share of each week, and count how many weeks it takes to fill the jar.
Result per plan: median duration, the duration reached in 80 % of futures, and the chance to finish within
12 months. Small, local, explainable: no black box, no external API.
"""
import math
import random
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import SavingsGoal, User
from app.services.scoring import collector_income, compute

SIMULATIONS = 1000
HORIZON_WEEKS = 156  # 3 years: beyond that we say "too far"
# share of income it is reasonable to put aside, by what collecting means for the person
RATES = {
    "main": (0.08, 0.12, 0.18),        # it feeds the family: keep most of it for daily life
    "extra": (0.12, 0.20, 0.30),       # second income: more room to save
    "occasional": (0.15, 0.25, 0.35),  # pocket money / student / retiree
}
PLAN_NAMES = ("Khfif", "Mnasa7", "Sri3")
CREDIT_COST = 0.15  # illustrative total cost of a microcredit (to validate with the partner)


def weekly_income(db: Session, user: User, weeks: int = 26) -> list[int]:
    now = datetime.now()
    inc = collector_income(db, user.id, now - timedelta(weeks=weeks), now)
    if not inc:
        return []
    first = min(w for w, _ in inc)
    span = min(weeks, max(1, (now - first).days // 7 + 1))  # do not count weeks before he started
    s = [0] * span
    for w, a in inc:
        i = (now - w).days // 7
        if 0 <= i < span:
            s[i] += a
    return s


def simulate(series: list[int], left: int, rate: float, seed: int) -> dict:
    """Weeks needed to save `left` millimes when putting `rate` of each (re-sampled) week aside."""
    rng = random.Random(seed)
    res = []
    for _ in range(SIMULATIONS):
        acc, wk = 0, 0
        while acc < left and wk < HORIZON_WEEKS:
            acc += rng.choice(series) * rate
            wk += 1
        res.append(wk if acc >= left else None)
    done = sorted(w for w in res if w is not None)
    if len(done) < SIMULATIONS * 0.5:
        return {"median": None, "p80": None, "p12": len([w for w in done if w <= 52]) / SIMULATIONS}
    p80 = done[int(SIMULATIONS * 0.8) - 1] if len(done) >= SIMULATIONS * 0.8 else None
    return {"median": done[len(done) // 2], "p80": p80, "p12": len([w for w in done if w <= 52]) / SIMULATIONS}


def _months(weeks: int | None) -> int | None:
    return None if weeks is None else max(1, math.ceil(weeks / 4.345))


def plan(db: Session, user: User, goal: SavingsGoal | None = None, target: int | None = None) -> dict:
    """Plans for a goal (or a target amount not created yet), with consequences and the credit option."""
    series = weekly_income(db, user)
    left = (goal.target_millimes - goal.saved_millimes) if goal else (target or 0)
    profile = user.collector_profile if user.collector_profile in RATES else "main"
    out = {"left": left, "profile": profile, "weeks_of_data": len(series), "plans": [], "best": None,
           "credit": None, "consequences": [], "method": __doc__.split("\n\n")[1].replace("\n", " ")}
    if left <= 0:
        return out
    monthly_income = sum(series) / len(series) * 4.345 if series else 0
    out["monthly_income"] = monthly_income
    if len(series) < 4 or not monthly_income:
        out["consequences"].append("Mazel ma 3andnech 4 jem3at bi3 m2akda: bi3 chwaya w nwarrik plan s7i7 "
                                   "(el modèle yesta3mel dakhlek el 7a9i9i bark).")
        return out
    seed = user.id * 1000 + (goal.id if goal else 0)
    for name, rate in zip(PLAN_NAMES, RATES[profile]):
        sim = simulate(series, left, rate, seed)
        out["plans"].append({"name": name, "rate": rate, "monthly": round(monthly_income * rate, -3),
                             "months": _months(sim["median"]), "months80": _months(sim["p80"]),
                             "p12": sim["p12"]})
    if goal and goal.monthly_plan_millimes:  # the plan the collector chose himself
        rate = goal.monthly_plan_millimes / monthly_income
        sim = simulate(series, left, rate, seed)
        out["mine"] = {"name": "Plan mte3ek", "rate": rate, "monthly": goal.monthly_plan_millimes,
                       "months": _months(sim["median"]), "months80": _months(sim["p80"]), "p12": sim["p12"],
                       "heavy": rate > RATES[profile][2]}
    # recommended = the lightest plan that ends within a year in 80 % of the futures
    ok = [p for p in out["plans"] if p["months80"] and p["months80"] <= 12]
    out["best"] = ok[0] if ok else out["plans"][-1]
    b = out["best"]
    when = (datetime.now() + timedelta(days=30.4 * (b["months80"] or b["months"] or 36))).strftime("%m/%Y")
    c = out["consequences"]
    if b["months80"]:
        c.append(f"Ken t7ott {b['monthly'] / 1000:.0f} DT fel chhar ({b['rate']:.0%} men dakhlek), twesel "
                 f"9bal {when} f 80 % mel 7alat ({b['months80']} chhour).")
    else:
        c.append("El hadaf kbir 3al dakhel tawa: 9assmou 3la marhalat (cha9a9a sghira l awel), walla chouf el crédit.")
    c.append("Kol chhar tfawtou = ~chhar zeyed. Kol 5 DT zeyda fel jem3a t9arreb el wa9t.")
    c.append("El flous fel cha9a9a msakrin: ma tnajjemch tesrefhom 9bal el hadaf — hedha elli y7mik.")
    c.append("Tawfir 10 % men dakhlek = axe Wallet fel score yetla3 (preuve mta3 discipline).")
    if out.get("mine", {}).get("heavy"):
        c.append(f"Plan mte3ek ({out['mine']['rate']:.0%} men dakhlek) te9il 3la profil « {profile} »: "
                 "khater t7ell el cha9a9a w tfara8ha.")
    # can a partner lend it instead? (decision stays human: this is only an indication)
    sc = compute(db, user)
    capacity = max(0, round(monthly_income * 0.3, -3))
    need = round(left * (1 + CREDIT_COST))
    months_credit = math.ceil(need / capacity) if capacity else None
    why = []
    if sc["tier"] < 3:
        why.append(f"Lezem 6 chhour nachat + wallet m3arref (3andek {sc['active_months']} chhar)")
    if sc["total"] < 60:
        why.append(f"Score lezem ≥ 60 (3andek {sc['total']})")
    if not months_credit or months_credit > 24:
        why.append("El mensualité tfout 30 % men dakhlek 3la 24 chhar")
    out["credit"] = {"possible": not why, "why": why, "monthly": capacity, "months": months_credit,
                     "extra_cost": need - left}
    if not why:
        c.append(f"Crédit possible (bel accord mta3 el partenaire): tekhou el hadaf tawa w tkhalles ~{capacity / 1000:.0f} DT "
                 f"× {months_credit} chhour, ama tkallfek ~{(need - left) / 1000:.0f} DT akther mel tawfir.")
    return out
