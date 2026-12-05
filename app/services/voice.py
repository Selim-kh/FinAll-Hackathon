"""Voice -> transaction in darija: normalize -> intent classifier -> entities -> reply + action.

Never executes money movements itself: it returns a confirmation card, and the PIN is asked again.
"""
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from app.models import User, VoiceLog

ART = Path(__file__).resolve().parent.parent / "ml" / "artifacts" / "intent.joblib"

AR2LAT = {"ا": "a", "أ": "a", "إ": "i", "آ": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "7", "خ": "kh",
          "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "ch", "ص": "s", "ض": "dh", "ط": "t", "ظ": "dh",
          "ع": "3", "غ": "gh", "ف": "f", "ق": "9", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "ou",
          "ي": "i", "ى": "a", "ة": "a", "ء": "2", "ئ": "2", "ؤ": "2", "ڨ": "g"}
NUM_WORDS = {"wa7ed": 1, "zouz": 2, "thletha": 3, "arb3a": 4, "khamsa": 5, "setta": 6, "sab3a": 7, "thmenya": 8,
             "tes3a": 9, "3achra": 10, "3ashra": 10, "achra": 10, "3echrin": 20, "3ochrin": 20, "thlethin": 30,
             "arb3in": 40, "khamsin": 50, "mya": 100, "miya": 100, "mitin": 200,
             "عشرة": 10, "خمسة": 5, "عشرين": 20, "خمسين": 50, "مية": 100, "ثلاثة": 3, "اثنين": 2, "زوز": 2,
             "dix": 10, "vingt": 20, "cinquante": 50, "cent": 100, "cinq": 5}
MATERIALS = {"plastic": ["plastique", "plastik", "blastik", "bouteille", "9ar3a", "بلاستيك", "plastic"],
             "cardboard": ["karton", "carton", "cartoun", "kartoun", "كرطون", "papier", "kaghet"],
             "metal": ["canette", "kanet", "7did", "metal", "métal", "حديد", "كانات", "alu"],
             "glass": ["bellar", "verre", "zjej", "زجاج", "بلار"]}
MAT_LABEL = {"plastic": "plastique", "cardboard": "karton", "metal": "canettes", "glass": "bellar"}
PROVIDERS = {"STEG": ["steg", "الستاغ", "ستاغ", "dhaw", "dhou", "électricité", "electricite", "الضو"],
             "SONEDE": ["sonede", "الصوناد", "صوناد", "el me", "elma", "eau", "الماء"],
             "Ooredoo": ["ooredoo", "أوريدو"], "Orange": ["orange"], "TT": ["tt", "telecom"]}


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").lower().strip()
    for w, n in NUM_WORDS.items():
        if not w.isascii():
            t = t.replace(w, f" {n} ")
    t = "".join(AR2LAT.get(ch, ch) for ch in t)
    t = re.sub(r"[ًٌٍَُِّْـ]", "", t)
    words = []
    for w in t.split():
        words.append(str(NUM_WORDS[w]) if w in NUM_WORDS else w)
    return re.sub(r"\s+", " ", " ".join(words)).strip()


@lru_cache(maxsize=1)
def _model():
    import joblib
    if ART.exists():
        return joblib.load(ART)
    from app.ml.train_intent import train  # first run: train and save (a few seconds)
    train(report=False)
    return joblib.load(ART)


def classify(text: str) -> tuple[str, float]:
    bundle = _model()
    model = bundle["model"]
    proba = model.predict_proba([text])[0]
    i = proba.argmax()
    return model.classes_[i], float(proba[i])


def _find(text: str, table: dict[str, list[str]]) -> str | None:
    for key, words in table.items():
        if any(re.search(rf"(^|\W){re.escape(w)}", text) for w in words):
            return key
    flat = {w: k for k, ws in table.items() for w in ws if w.isascii() and len(w) > 3}
    for tok in text.split():
        if len(tok) > 3:
            hit = process.extractOne(tok, list(flat), scorer=fuzz.ratio, score_cutoff=80)
            if hit:
                return flat[hit[0]]
    return None


def entities(text: str) -> dict:
    nums = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text)]
    ent = {"number": nums[0] if nums else None, "material": _find(text, MATERIALS),
           "provider": _find(text, PROVIDERS)}
    if re.search(r"\b(kg|kilo|كيلو)", text):
        ent["unit"] = "kg"
    return ent


def parse(db: Session, user: User, raw: str, prices: dict[str, int] | None = None) -> dict:
    """Returns {intent, confidence, entities, reply, action?}."""
    text = normalize(raw)
    if not text:
        return {"intent": "other", "confidence": 0, "entities": {}, "reply": "Ma sma3tech, 3awed?"}
    intent, conf = classify(text)
    ent = entities(text)
    res = {"intent": intent, "confidence": round(conf, 2), "entities": ent, "normalized": text}
    n = ent["number"]
    if conf < 0.45:
        res.update(intent="other", reply="Ma fhemtekch mli7, 3awed b kelmet okhrin? Mathalan: « 9addech 3andi fel compte »")
    elif intent == "sell":
        mat = ent["material"] or "plastic"
        price = (prices or {}).get(mat)
        if n and price:
            res["reply"] = (f"Bi3t {n:g} kg {MAT_LABEL[mat]}: ta9riban {n * price / 1000:.2f} DT. "
                            "Warri el code mte3ek lel point bech y2akked el wazn.")
        else:
            res["reply"] = f"Behi! Emchi l point de collecte bel {MAT_LABEL[mat]}. El point ywazen w enti takked bel PIN."
        res["action"] = {"href": "/c/hotspots", "label": "Win nbi3?"}
    elif intent == "balance":
        w = user.wallet
        res["reply"] = f"3andek {w.balance_millimes / 1000:.2f} DT fel wallet" + (
            f", w {w.savings_millimes / 1000:.0f} DT mwaffra." if w and w.savings_millimes else ".") if w else "Ma 3andekch wallet."
        res["action"] = {"href": "/c/wallet", "label": "Chouf flousi"}
    elif intent == "pay_bill":
        prov = ent["provider"] or "STEG"
        res["reply"] = f"Behi, nkhallsou factourat {prov}" + (f" b {n:g} DT" if n else "") + ". Akked bel PIN."
        res["action"] = {"href": f"/c/wallet?tab=bill&provider={prov}" + (f"&amount={n:g}" if n else ""),
                         "label": f"Khalles {prov}"}
    elif intent == "withdraw":
        res["reply"] = ("Os7ob cash 3and ay point de collecte: el agent ykteb el montant w enti tekteb el PIN."
                        + (f" ({n:g} DT)" if n else ""))
        res["action"] = {"href": "/c/nearby", "label": "Points 9rib"}
    elif intent == "send_money":
        res["reply"] = (f"T7eb tab3ath {n:g} DT. L chkoun?" if n else "9addech w l chkoun t7eb tab3ath?")
        res["action"] = {"href": "/c/wallet?tab=send" + (f"&amount={n:g}" if n else ""), "label": "Ab3ath"}
    elif intent == "save_goal":
        res["reply"] = "Behi! Nchoufou hadfek w el coach y9ollek 9addech twaffer kol chhar."
        res["action"] = {"href": "/c/goals", "label": "Ahdefi"}
    elif intent == "score":
        from app.services.scoring import latest
        s = latest(db, user.id)
        res["reply"] = f"Score mte3ek {s.total} 3la 100." if s else "Score mte3ek yban ba3d awel bi3a m2akda."
        res["action"] = {"href": "/c/score", "label": "Chouf el tafsil"}
    elif intent == "points":
        res["reply"] = "Hedhom no9atek w el hdeyeya elli tnajjem te5ou-hom."
        res["action"] = {"href": "/c/points", "label": "No9ati"}
    elif intent == "insurance":
        res["reply"] = "Assurance bel kilo: 5 millimes 3la kol kilo, accident m2amen."
        res["action"] = {"href": "/c/services#assurance", "label": "Assurance mte3i"}
    elif intent == "advance":
        res["reply"] = "Nchoufou ken famma Tasbi9a m3a el partenaire, 3la 7seb ventes mte3ek."
        res["action"] = {"href": "/c/services#tasbi9a", "label": "Tasbi9a"}
    elif intent == "hotspots":
        res["reply"] = "Hedhi el kharita mta3 el blayes elli fihom akther, 3la 7seb el wa9t."
        res["action"] = {"href": "/c/hotspots", "label": "Win nal9a akther?"}
    elif intent == "referral":
        res["reply"] = f"Code mte3ek {user.referral_code}. Ab3ath-ou l sa7bek: enti 50 no9ta w houwa 20."
        res["action"] = {"href": "/c/referral", "label": "Jib sa7bek"}
    else:
        res["reply"] = "Najjem n3awnek: rasidek, factoura, sa7b, tawfir, score, no9at, assurance, tasbi9a."
    db.add(VoiceLog(user_id=user.id, transcript=raw[:500], lang_detected=None, intent=res["intent"],
                    entities=ent, confidence=res["confidence"], ok=res["intent"] != "other"))
    return res
