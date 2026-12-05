# ♻️ Raskl — Finance for All (FINALL Hackathon)

**Raskl** turns every sale of a Tunisian *barbech* (informal waste collector) into **proof of income**.
That proof unlocks a wallet, savings, micro-insurance and credit through partners — all in **Tunisian darija** (Latin letters: 3, 7, 9…), with voice and a PIN keypad so it works even for people who don't read well or don't own a smartphone.

> Prototype built for the FINALL hackathon. Money, people and partners are **simulated (demo data)**.

---

## ✨ What's inside

| Space | Main features |
|---|---|
| **Barbech** (`/c`) | Dashboard (balance, score /100, savings goal, points, eco impact), wallet (withdraw, send, pay STEG/SONEDE bills, mobile top-up), sales history + confirming or contesting a sale with PIN, explainable score, savings goals + coach, rewards & levels, referral (link + QR), Raskl card with QR, services (micro-insurance per kg, wage advance, partner consent), collection hotspots map, **darija voice assistant** |
| **Collection point** (`/p`) | POS: scan the QR or search a card/phone → weigh 4 materials (+ photo) → solo or duo sale (50/50) → wallet or cash → **confirmation by the collector's PIN** → printable receipt with QR. Assisted sign-up for collectors with no phone (CIN, 18+), card printing / lost-card replacement, prices, history + CSV export, point score |
| **Admin** (`/admin`) | KPIs and charts, **TrustAI** queue (explained fraud alerts, validate / reject, disputes), KYB verification of points, users (block / unlock PIN), governorate challenge, sponsored campaigns, audit log |
| **Partner** (`/partner`) | Only profiles that gave **consent**: score, confidence, tier, verified monthly income, score explanation, human decision (study / approve / reasoned refusal), printable **Attestation d'activité**, portfolio |

### Key business rules
- **Explainable score /100**: activity 35 · wallet 25 · reliability 25 · commitments 15. Missing data = "unknown" (its weight is redistributed), never a penalty. Points, kg and referrals are **never** inputs.
- **TrustAI**: explainable rules (>300 kg, ×4 the median, price off by more than 30%, new account…) + an anomaly score → risk low / medium / high; high = blocked until an admin reviews it.
- **Wallet**: append-only ledger, amounts in millimes, 1,500 DT cap, PIN re-entry for every sensitive action.
- **Advance**: 25% of the forecast (EWMA), capped at 25 DT, automatically repaid from 20% of each sale, requires 3 months of history.
- **Governorate ranking**: 60% eco points per active collector + 25% diversity (Shannon) + 15% progress.
- **Security**: bcrypt, signed session, CSRF, lock after 5 wrong PINs (15 min), audit of every action.

---

## 🧱 Stack

FastAPI · SQLAlchemy 2 + SQLite · Jinja2 · HTMX 2 · Alpine.js · Tailwind (CDN) · Chart.js · Leaflet · html5-qrcode · scikit-learn (darija intent classifier, TF-IDF + LogisticRegression) · rapidfuzz · Web Speech API.

```
app/
  main.py            # FastAPI app, middlewares, routers
  models/            # SQLAlchemy tables
  routers/           # public, auth, collector, point, admin, partner
  services/          # accounts, wallet, sales, fraud, scoring, insights, voice, cards, audit
  ml/                # darija dataset generator + intent training
  templates/         # Jinja pages (darija UI)
  static/            # css, js, svg illustrations
scripts/seed.py      # demo data
tests/               # pytest (auth + end-to-end flows)
```

---

## 🚀 Run locally

Requires **Python 3.11+** (developed with 3.12).

```bash
git clone https://github.com/Selim-kh/FinAll-Hackathon.git
cd FinAll-Hackathon
python -m venv .venv
# Windows (Git Bash):  source .venv/Scripts/activate   |  PowerShell: .venv\Scripts\Activate.ps1
# Linux / macOS:       source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then set a real SECRET_KEY
python -m scripts.seed          # creates raskl.db with the demo data
python -m uvicorn app.main:app --reload --reload-dir app --timeout-graceful-shutdown 2 --port 8000
```

Open **http://localhost:8000**.

> ⚠️ After any model change, re-run `python -m scripts.seed` (no migrations: the database is recreated).

### Demo accounts

| Role | On the login page | Identifier | Secret |
|---|---|---|---|
| Barbech (Ahmed, card only) | *Ana barbech* | `B-10452` | PIN `1234` |
| Barbecha with a phone | *Ana barbech* | `22000001` … `22000006` | PIN `1234` |
| Collection point (verified) | *Ana point de collecte* | `71000001` | PIN `4321` |
| Collection point (pending) | *Ana point de collecte* | `72000004` | PIN `4321` |
| Admin | *Partenaire / Admin* | `admin@raskl.tn` | `Admin2026!` |
| Partner (MicroTawfir) | *Partenaire / Admin* | `partner@raskl.tn` | `Partner2026!` |

### Suggested demo
1. **Point** `71000001`: *Bi3a jdida* → `B-10452` → 12 kg plastic → Wallet → *Confirmation PIN* → PIN `1234` → receipt.
2. **Barbech** `B-10452`: the balance has gone up, the sale shows in *Ventes*, the score is explained.
3. **Admin**: TrustAI → validate the disputed sale; Points → verify *Bizerte Green Point*.
4. **Partner**: open Ahmed's profile → attestation → record a decision → Portfolio.

---

## 🧪 Tests

```bash
python -m pytest -q
```

Covers: sign-in / sign-up, PIN lockout, CSRF, a new collector with zero values on the dashboard, every page for every role, a full POS sale (wallet credit minus insurance), assisted sign-up, a point waiting for verification, admin review, and partner consent.

Optional: retrain the voice model → `python -m app.ml.train_intent` (otherwise it trains on its own on first use).

---

## 🔒 Principles
- Raskl **does not lend money**: it provides proof of income; the decision stays human, with the partner.
- Minimal data, consent that can be withdrawn at any time, every partner view of a profile is audited.
- QR codes contain only an identifier (`RASKL:B-xxxxx`), never personal data.
