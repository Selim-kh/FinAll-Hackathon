"""Generate ~3 000 synthetic darija / Arabic / French phrases for the intent classifier.

python -m app.ml.gen_darija_dataset   -> app/ml/data/darija_intents.csv
"""
import csv
import random
from pathlib import Path

OUT = Path(__file__).parent / "data" / "darija_intents.csv"

MATS = ["plastique", "plastik", "blastik", "bouteille", "karton", "carton", "cartoun", "canette", "kanet", "7did",
        "bellar", "verre", "zjej"]
MATS_AR = ["بلاستيك", "كرطون", "حديد", "زجاج", "كانات"]
MATS_FR = ["plastique", "carton", "canettes", "verre", "métal"]
PROV = ["STEG", "SONEDE", "steg", "sonede", "ooredoo", "orange", "TT", "telifoun", "dhaw", "el me"]
PROV_AR = ["الستاغ", "الصوناد", "الضو", "الماء"]
NUMS = ["10", "20", "5", "3achra", "khamsa", "3echrin", "50", "100", "300", "12", "عشرة", "خمسين"]

T = {
    "sell": ["bi3t {n} kilo {m}", "ba3t {n} kg {m}", "n7eb nbi3 {n} kilo {m}", "3andi {n} kilo {m} n7eb nbi3hom",
             "bi3a jdida {m}", "jebt {n} kg {m}", "nbi3 {m}", "بعت {n} كيلو {ma}", "نحب نبيع {ma}",
             "j'ai vendu {n} kg de {mf}", "je veux vendre du {mf}", "chkoun yechri {m}", "win nbi3 el {m}"],
    "balance": ["9addech 3andi fel compte", "9addech 3andi", "chnowa rasidi", "rasidi", "flousi 9addech",
                "9addech fel wallet", "قداش عندي", "قداش في الكونت", "شنوة رصيدي", "combien j'ai",
                "mon solde", "quel est mon solde", "9adech flous 3andi", "chouf flousi"],
    "pay_bill": ["n7eb nkhalles factourat el {p}", "khalles {p}", "nkhalles factoura {p}", "factourat {p}",
                 "n7eb nkhalles el dhaw", "khlas el {p}", "نخلص فاتورة {pa}", "نحب نخلص {pa}",
                 "payer la facture {p}", "payer ma facture d'électricité", "facture {p}"],
    "withdraw": ["n7eb nlem {n} dinar", "n7eb nos7eb {n}", "os7ob {n} dinar", "n7eb na5ou flousi cash",
                 "sa7b {n}", "nos7ob flousi", "نحب نسحب {n}", "نسحب {n} دينار", "retirer {n} dinars",
                 "je veux retirer de l'argent", "n7eb nlem flousi"],
    "send_money": ["ab3ath {n} dinar l sa7bi", "7awel {n} l khouya", "n7eb nab3ath flous", "ab3ath flous l ommi",
                   "7awel flous", "نحب نبعث {n} دينار", "حول فلوس", "envoyer {n} dinars", "transférer de l'argent"],
    "save_goal": ["n7eb nwaffer", "n7eb nechri charrette", "hadfi", "tawfir", "n7eb nlem flous l 3arba",
                  "waffer {n} dinar", "objectif mte3i", "نحب نوفر", "هدفي", "je veux épargner", "mon objectif"],
    "score": ["score mte3i", "9addech score mte3i", "chnowa el score", "note mte3i", "سكور متاعي",
              "mon score", "quel est mon score", "n7eb na3ref score"],
    "points": ["no9ati", "9addech 3andi no9ta", "chnowa no9ati", "cadeaux", "hdeyeyya", "نقاطي",
               "mes points", "combien de points"],
    "insurance": ["assurance mte3i", "n7eb assurance", "ta2min", "تأمين", "mon assurance", "assurance"],
    "advance": ["tasbi9a", "n7eb tasbi9a", "n7eb avance", "sallefni", "n7eb crédit sghir", "تسبقة",
                "avance sur collecte", "je veux une avance", "sellfa"],
    "hotspots": ["win nal9a akther", "win nal9a plastique", "win nlem", "win fama karton", "وين نلقى أكثر",
                 "où trouver du plastique", "carte des coins", "win nemchi elyoum"],
    "referral": ["jib sa7bek", "code mte3i", "parrainage", "n7eb njib sa7bi", "code parrainage",
                 "جيب صاحبك", "parrainer un ami"],
    "help": ["3aweni", "help", "ma fhemtech", "kifech", "chnowa najjem na3mel", "عاوني", "aide", "aidez-moi"],
}


def noise(s: str) -> str:
    swaps = [("9", "q"), ("3", "a"), ("7", "h"), ("ch", "sh"), ("ou", "u"), ("e", "")]
    if random.random() < 0.35:
        a, b = random.choice(swaps)
        s = s.replace(a, b, 1)
    if random.random() < 0.15 and len(s) > 6:
        i = random.randrange(len(s))
        s = s[:i] + s[i + 1:]
    return s


def generate(n_per_template: int = 18, seed: int = 7) -> list[tuple[str, str]]:
    random.seed(seed)
    rows = []
    for intent, temps in T.items():
        for tpl in temps:
            for _ in range(n_per_template):
                s = tpl.format(n=random.choice(NUMS), m=random.choice(MATS), ma=random.choice(MATS_AR),
                               mf=random.choice(MATS_FR), p=random.choice(PROV), pa=random.choice(PROV_AR))
                rows.append((noise(s.lower()), intent))
    return rows


def main() -> None:
    rows = generate()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["text", "intent"])
        w.writerows(rows)
    print(f"{len(rows)} phrases -> {OUT}")


if __name__ == "__main__":
    main()
