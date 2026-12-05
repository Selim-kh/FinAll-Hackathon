# Raskl — Build Plan (FastAPI · SQLite · HTMX)

> *Raskl — chaque collecte construit un avenir.* · *khedmtek 3andha 9ima*

This is the complete plan from an empty folder to the 3‑minute demo: architecture, database, pages, AI models (with training), back office, and the step-by-step build order.

---

## 0. What we are building (summary of the dossier)

Raskl turns every sale a **barbécha** (waste collector) makes into **proof of income**. That proof unlocks a wallet, savings, micro-insurance and, later, credit through licensed partners. It works with or without a smartphone, using a QR card and code such as `B-10452`.

**4 roles, 1 account per person**

| Role | Space | Device | Side |
|---|---|---|---|
| Collector (barbécha) | `/c/...` | Phone (mobile-first), or card only at the point | Front office |
| Collection point | `/p/...` | Desktop (point-of-sale screen) | Front office |
| Financial partner | `/partner/...` | Desktop | Back office |
| Raskl admin | `/admin/...` | Desktop | Back office |

Plus the **public site** (`/`, home, services, sign in, sign up), which is front office.

**Real in the MVP:** login, card + QR, sale, ticket, PIN, points, score, fraud alert, voice → transaction.
**Simulated:** money, bills, partners, past history (seeded, and announced as seeded).

---

## 1. Architecture

### 1.1 My opinion on the stack

FastAPI + SQLite + HTMX is a **very good choice for a hackathon** (better than the React + PostgreSQL in the dossier):

- **One language, one process, one file DB.** No build step, no separate frontend, no CORS. `uvicorn` starts everything, and the demo laptop needs only Python.
- **HTMX fits this app well.** Most screens are forms and lists that refresh (sale lines, ticket total, wallet, fraud queue), and the server returns HTML fragments. A few interactive pieces (QR scan, microphone, map) are small vanilla JS islands.
- **SQLite is enough** for a demo and a pilot. Turn on **WAL mode** so the point screen and the collector phone can read and write at the same time. Because SQLAlchemy is used, moving to PostgreSQL later only changes the connection URL.
- **The AI runs locally** (scikit-learn models stored as `.joblib` files), so the demo still works without internet. An external LLM is optional, only as a fallback.

Watch out for:
- SQLite has a single writer. That is fine for a demo; just keep transactions short.
- HTMX + Jinja can get messy: keep **one partial per component** (`templates/partials/`).
- Browser speech recognition needs **Chrome and HTTPS or localhost**. For the demo, run on `localhost` or use `ngrok` for the phone.

### 1.2 Layers

```
┌──────────────────────────── Browser ────────────────────────────┐
│  Jinja2 HTML + HTMX (hx-get/hx-post/hx-swap) + Alpine.js (tiny) │
│  Tailwind (CDN) · html5-qrcode (scan) · Web Speech API (voice)  │
│  Leaflet (map) · Chart.js (charts) · Service Worker (offline)   │
└───────────────▲─────────────────────────────────────────────────┘
                │ HTML pages / HTML fragments (HX-Request) / JSON for JS islands
┌───────────────┴────────────── FastAPI ──────────────────────────┐
│ routers/  public · auth · collector · point · partner · admin · api │
│ deps.py   current_user, require_role(...), require_pin           │
│ services/ (business logic — NO HTML here, testable)              │
│   sales · wallet · points · referral · scoring · eco · fraud     │
│   voice_nlu · coach · forecast · insurance · advance · hotspots │
│   cards(QR) · audit · sync                                       │
│ ml/  trained models (.joblib) + training scripts                 │
└───────────────▲─────────────────────────────────────────────────┘
                │ SQLAlchemy 2.0 ORM
        ┌───────┴────────┐
        │ SQLite (WAL)   │  raskl.db
        └────────────────┘
```

**Rule:** routers = HTTP + templates; services = logic; models = tables. A service never imports `Request` or templates. This keeps the logic testable and lets you add a JSON API later.

### 1.3 Front office / back office split

| | Front office | Back office |
|---|---|---|
| Who | Visitors, collectors, collection points | Admin, partners |
| Base template | `base_public.html`, `base_app.html` (sidebar like the inspiration) | `base_admin.html` (denser, tables) |
| Prefix | `/`, `/auth`, `/c`, `/p` | `/admin`, `/partner` |
| Guard | `require_role("collector")` / `("point")` | `require_role("admin")` / `("partner")` |

### 1.4 Folder structure

```
Raskl/
├─ app/
│  ├─ main.py                 # create FastAPI, mount static, include routers, middleware
│  ├─ config.py               # pydantic-settings (.env)
│  ├─ database.py             # engine (WAL), SessionLocal, Base, get_db
│  ├─ deps.py                 # auth deps, role guards, htmx helper
│  ├─ security.py             # bcrypt PIN/password, OTP (simulated), CSRF token
│  ├─ i18n.py                 # t("key") → darija / fr / ar
│  ├─ models/                 # one file per domain
│  │  ├─ user.py  card.py  point.py  sale.py  wallet.py
│  │  ├─ points.py  referral.py  fraud.py  consent.py  audit.py  finance.py
│  ├─ schemas/                # pydantic models for forms / JSON
│  ├─ services/               # business logic (see 1.2)
│  ├─ routers/
│  │  ├─ public.py  auth.py  collector.py  point.py  partner.py  admin.py
│  │  └─ api.py               # JSON: /api/voice/parse, /api/sync, /api/hotspots
│  ├─ ml/
│  │  ├─ data/                # generated synthetic datasets (csv)
│  │  ├─ artifacts/           # intent.joblib, fraud.joblib, forecast.joblib
│  │  ├─ gen_darija_dataset.py
│  │  ├─ gen_transactions.py
│  │  ├─ train_intent.py
│  │  ├─ train_fraud.py
│  │  └─ train_forecast.py
│  ├─ templates/
│  │  ├─ base_public.html  base_app.html  base_admin.html
│  │  ├─ public/   home.html  services.html  about.html
│  │  ├─ auth/     login.html  register.html  pin.html  otp.html
│  │  ├─ collector/ dashboard.html  wallet.html  sales.html  points.html
│  │  │            goals.html  referral.html  score.html  card.html  voice.html
│  │  ├─ point/    dashboard.html  new_sale.html  register_collector.html
│  │  │            prices.html  history.html  print_card.html  receipt.html
│  │  ├─ admin/    dashboard.html  points_verify.html  fraud.html  users.html
│  │  │            governorates.html  campaigns.html  audit.html
│  │  ├─ partner/  dashboard.html  profiles.html  profile_detail.html
│  │  └─ partials/ sale_line.html  ticket_total.html  wallet_card.html
│  │               score_ring.html  tx_list.html  fraud_row.html  toast.html ...
│  ├─ static/
│  │  ├─ css/app.css          # brand colors on top of Tailwind
│  │  ├─ js/voice.js  qr.js  offline.js  sw.js  map.js
│  │  └─ img/ (hero, icons, logo, illustrations)
│  └─ locales/ darija.json  fr.json  ar.json
├─ scripts/
│  ├─ init_db.py              # create tables
│  └─ seed.py                 # Ahmed, Sami, 3 points, 6 months of history, partners
├─ tests/                     # pytest: services first
├─ .env.example
├─ requirements.txt
└─ run.ps1                    # one command to start
```

### 1.5 Key technical decisions

| Topic | Decision |
|---|---|
| Sessions | Starlette `SessionMiddleware` (signed cookie) storing `user_id` and `role`. Simple and fine for HTMX. |
| Login | Phone + **PIN (4–6 digits)**, or **card code + PIN** for people without a phone. OTP is simulated (code shown in a toast or console). Admin and partner use email + password. |
| Hashing | `bcrypt` for PIN and password. Lock the account for 15 min after 5 wrong PINs. |
| Sensitive actions | Payment, withdrawal and sale confirmation **ask for the PIN again** (`require_pin` dependency plus a PIN modal partial). |
| CSRF | Token in the session plus a hidden input / `hx-headers` on `<body>`. |
| Idempotency | Every sale has a **client UUID** (`sales.client_uuid UNIQUE`), so offline sync and double submits never count twice. |
| Money | Store **millimes as INTEGER** (1 DT = 1000). Never use float for money. |
| Ledger | The wallet balance is derived from `wallet_transactions` (append-only), with a cached `balance` updated in the same DB transaction. |
| Audit | `audit_log` gets a row for every login, PIN failure, sale, payment, card block, consent and admin decision. |
| i18n | Darija in Latin letters by default (`Bi3a jdida`, `Flousi`...), plus fr / ar. `t()` is a Jinja global. A language switch sits in the top bar. |
| Accessibility | Large icons, a 🎤 button on every screen, `speechSynthesis` reads important text aloud. |
| QR | Generated server-side with `qrcode`. It contains **only the code** (`RASKL:B-10452`). Scanned in the browser with `html5-qrcode`. |
| Printing | The card and the receipt are print pages (`@media print`, card size 85.6×54 mm), so no PDF library is needed. |

---

## 2. Database (SQLite, SQLAlchemy 2.0)

```
users(id, role[collector|point|partner|admin], full_name, phone UNIQUE NULL,
      email UNIQUE NULL, pin_hash, password_hash NULL, birth_date, id_doc_number,
      id_verified BOOL, governorate, photo_path, lang, referral_code UNIQUE,
      referred_by_id FK users NULL, level[green|silver|gold], status[active|blocked],
      failed_pin INT, locked_until, created_at)

cards(id, code UNIQUE "B-10452", user_id FK, active BOOL, issued_by_point_id,
      replaced_by_card_id NULL, created_at)              -- history follows the user, not the card

collection_points(id, owner_user_id FK, name, governorate, address, lat, lng,
      verified BOOL, verified_by_admin_id, documents_ok BOOL, created_at)

materials(id, code[plastic|metal|cardboard|glass], name_darija, name_fr,
      eco_points_per_kg)                                  -- 10 / 8 / 5 / 4
point_prices(id, point_id FK, material_id FK, price_millimes_per_kg, updated_at)

sales(id, client_uuid UNIQUE, point_id FK, created_by_user_id, channel[point|phone|offline|paper],
      status[draft|pending_confirmation|confirmed|flagged|rejected],
      total_millimes, payment_method[cash|wallet], paid BOOL,
      risk_score FLOAT, risk_level[low|medium|high], created_at, confirmed_at)
sale_items(id, sale_id FK, material_id FK, weight_g INT, price_per_kg_millimes,
      amount_millimes, photo_path NULL)
sale_participants(id, sale_id FK, collector_id FK, share_pct INT,  -- duo = 50/50
      confirmed BOOL, confirmed_at, confirm_method[pin|phone])

wallets(id, user_id FK UNIQUE, balance_millimes, savings_millimes)
wallet_transactions(id, wallet_id FK, type[sale_credit|withdraw|transfer_in|transfer_out|
      bill|topup|savings_in|savings_out|insurance|advance_in|advance_repay],
      amount_millimes (+/-), ref_type, ref_id, label, created_at)
bills(id, user_id, provider[STEG|SONEDE|Ooredoo|TT|Orange], ref, amount, status, paid_at)  -- simulated
savings_goals(id, user_id, title, target_millimes, saved_millimes, monthly_plan, deadline, status)

points_ledger(id, user_id, amount INT, reason[sale|referral|duo|group|point_onboard|campaign],
      status[pending|granted|cancelled], ref_id, created_at)   -- never used in the financial score
eco_ledger(id, user_id, governorate, material_id, kg, eco_points, month, sale_id)

referrals(id, sponsor_id, newcomer_id, type[individual|duo_new|duo_members|group|point],
      status[pending|granted], granted_at)
groups(id, name, goal_type[collect|save], goal_value, ...) + group_members(group_id, user_id)

fraud_alerts(id, sale_id FK, risk_score, risk_level, reasons JSON, model_version,
      status[open|validated|rejected|contested], reviewed_by, reviewed_at, note)

consents(id, collector_id, partner_id, scope[score|history|attestation], granted_at, revoked_at)
partners(id, user_id FK, name, kind[bank|microfinance|insurer|payment])
advances(id, user_id, partner_id, forecast_millimes, amount_millimes, fee_millimes,
      retain_pct=20, remaining_millimes, status[offered|active|repaid|late])   -- simulated
insurance_contribs(id, user_id, sale_id, millimes)        -- e.g. 5 millimes / kg
score_snapshots(id, user_id, total, confidence, breakdown JSON, created_at)
voice_logs(id, user_id, transcript, lang_detected, intent, entities JSON, confidence, ok BOOL)
audit_log(id, actor_id, action, target_type, target_id, ip, data JSON, created_at)
campaigns(id, sponsor_name, governorate, title, bonus_points, start, end)
```

At startup: `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;` (in an engine `connect` event).

---

## 3. Pages and routes

### 3.1 Public site (front office)

| Route | Page |
|---|---|
| `GET /` | Home (see section 4) |
| `GET /services` | Services detail: wallet, savings, insurance per kg, advance, card, eco challenge |
| `GET /tartib` | Public governorate ranking (*Tartib el wileyet*) |
| `GET /auth/login` | Choose **Ana barbech / Ana point de collecte / Partenaire**, then a form |
| `POST /auth/login` | phone or card code + PIN, or email + password |
| `GET/POST /auth/register` | Collector (phone + OTP + PIN, optional referral code) or point (business + documents, so `verified=false` until an admin approves) |
| `POST /auth/otp/verify` | Simulated OTP |
| `POST /auth/logout` | |

### 3.2 Collector space `/c` (mobile-first, sidebar like the inspiration on desktop)

| Route | Content |
|---|---|
| `/c` | Dashboard = the inspiration image: balance card, quick actions, score ring, recent transactions, goal, referral, eco card, voice assistant |
| `/c/wallet` | *Flousi*: balance, send, withdraw, top up, pay a bill (*Nkhalles factoura*) — PIN required |
| `/c/sales` | History and pending sales to confirm (confirm with PIN) |
| `/c/score` | Score /100 with explanation per dimension, confidence and tips |
| `/c/goals` | Savings goals + coach ("charrette 400 DT → 50 DT/month → 8 months") |
| `/c/points` | *No9ati*: points, level Green/Silver/Gold, rewards |
| `/c/referral` | *Jib sa7bek*: code, share, list |
| `/c/card` | Digital card + QR |
| `/c/insurance` · `/c/advance` · `/c/hotspots` | *Assurance mte3i*, *Tasbi9a*, *Win nal9a akther?* |
| `/c/voice` | Full-screen voice assistant |

### 3.3 Collection point space `/p` (desktop point of sale)

| Route | Content |
|---|---|
| `/p` | Dashboard: today's kg/DT, active collectors, alerts, point score |
| `/p/collectors/new` | Register a collector without a phone: name, ID number, birth date (18+), the collector types a PIN, the card is printed |
| `/p/sale/new` | **POS flow**: identify (scan QR / code / phone), add participants (duo), add lines per material (weight, photo), live total (HTMX), confirm (PIN of each participant), pay (cash/wallet), receipt with QR |
| `/p/prices` | Price per kg per material |
| `/p/history` | Sales, export CSV |
| `/p/cards/{code}/replace` | Lost card: block the old card, issue a new one, history kept |

### 3.4 Back office

| Route | Content |
|---|---|
| `/admin` | KPIs: users, kg by material, open alerts, sales per day (Chart.js) |
| `/admin/points` | Verify collection points (documents) |
| `/admin/fraud` | Queue of red sales: reasons, history, actions *validate / reject / ask for a check* |
| `/admin/users` | Search, block, cards |
| `/admin/governorates` | Monthly ranking, compute and publish |
| `/admin/campaigns` | Sponsored campaigns |
| `/admin/audit` | Audit log |
| `/partner` | Collectors who **consented**: score, confidence, tier, attestation of activity (printable) |
| `/partner/profiles/{id}` | Score detail, history of income, advance requests |

### 3.5 HTMX patterns to reuse

```html
<!-- add a sale line, the total refreshes too (OOB swap) -->
<form hx-post="/p/sale/{{ sale.id }}/items" hx-target="#lines" hx-swap="beforeend">
<!-- server returns: <tr>…line…</tr> + <div id="ticket-total" hx-swap-oob="true">12,000 DT</div> -->

<!-- collector lookup while typing -->
<input name="q" hx-get="/p/collectors/search" hx-trigger="keyup changed delay:300ms" hx-target="#results">

<!-- fraud queue auto-refresh -->
<tbody hx-get="/admin/fraud/rows" hx-trigger="every 5s">

<!-- PIN modal for any sensitive action -->
<button hx-get="/pin/modal?next=/c/wallet/withdraw" hx-target="#modal">Ns7eb</button>

<!-- collector's phone waits for the sale to confirm -->
<div hx-get="/c/sales/pending" hx-trigger="every 3s">
```

Helper: `deps.is_htmx(request)` returns a partial for HTMX requests and the full page otherwise. Use the `HX-Redirect` header after login and `HX-Trigger: toast` for notifications.

---

## 4. Home page (style)

> ⚠️ I don't know "Lyceena Academy" with certainty. Send me the link or a screenshot and I'll match it exactly. Below is a **modern academy-style landing page** (big hero, service cards, steps, stats, testimonials, CTA), using the **colors and card style of your dashboard image**.

**Design tokens (taken from the inspiration image)**

| Token | Value |
|---|---|
| Primary green | `#0F6B3A` (sidebar, buttons) |
| Green 600 / 100 / 50 | `#16884A` / `#DDF2E4` / `#F2FAF4` |
| Lime accent | `#8CC63F` |
| Gold (badges, Bravo) | `#F2B705` |
| Red (expenses, alerts) | `#E5484D` |
| Text | `#13261B`, muted `#5B6B60` |
| Cards | white, `rounded-2xl`, `shadow-[0_6px_24px_rgba(15,107,58,.08)]`, 1px border `#E6F0E9` |
| Font | **Poppins** (Latin) + **Cairo** (Arabic), from Google Fonts |
| Imagery | Tunisian medina, barbécha with green vest, recycling icons |

**Sections, top to bottom**

1. **Top bar** (thin, green): `📞 +216 … · Aslema!` · language switch `Darija | FR | ع`
2. **Navbar** (white, sticky): logo ♻ Raskl · Accueil · Services · Kifech yekhdem · Tartib el wileyet · Partenaires · [Odkhol] (outline) · [Sajjel tawa] (filled green)
3. **Hero** (2 columns, light green background with shapes):
   left: chip "♻ Raskala = Avenir", H1 **"Kol bi3a tebni mosta9bel"**, sub "Raskl y7awel kol bi3a l preuve de revenu: wallet, tawfir, assurance w crédit.", buttons **[Ana barbech]** **[Ana point de collecte]**, avatars "+25 000 barbécha".
   right: barbécha photo in a rounded frame, with **floating cards**: "152.50 DT – Rasidi", "Score 78/100", "+125 kg plastique".
4. **Logos strip:** partners (fictional: microfinance, insurer, Utica, municipality)
5. **Services** (*Chnowa n9addmoulek*), 3×2 grid of cards (icon in a green circle, title, 2 lines, "Ekther →"):
   Wallet Flousi · Preuve de revenu · Tawfir w objectifs · Assurance bel kilo · Tasbi9a (advance) · Carte QR bla telifoun
6. **How it works** (*Kifech yekhdem*): 4 numbered steps with a dashed line: Sajjel → Bi3 w wazen → Akked bel PIN → Flousek w score yetla3
7. **Roles:** 2 large cards, "Ana barbech" and "Ana point de collecte", with benefits and a CTA
8. **Stats band** (dark green): 25 000 collectors · 0.5–0.7 DT/kg · 4 materials · 24 governorates
9. **Eco challenge teaser:** top 3 governorates (podium) and a link to `/tartib`
10. **Testimonials** (Ahmed, a point owner in Ettadhamen…; fictional, marked as demo)
11. **FAQ** (Alpine accordion): is Raskl a bank? (no), without a phone? (card), my data? (consent)
12. **CTA band:** "Raskl — khedmtek 3andha 9ima" + [Sajjel tawa]
13. **Footer:** 4 columns + legal (partners licensed by the BCT, demo data)

**Sign in / sign up pages:** split screen. Left: green panel with an illustration and slogan. Right: form card. Step 1 is a large choice between 2–3 role tiles with icons, then the form slides in via HTMX (`hx-get="/auth/login/form?role=collector"`). The PIN uses a large keypad (big touch buttons, usable without reading).

---

## 5. AI components (what to train and how)

The dossier names 4 AI building blocks plus 2 innovations. All run **offline** with scikit-learn.

### 5.1 Voice → transaction (NLU in darija) — *the demo highlight*

**Pipeline**

```
🎤 Browser Web Speech API (lang = ar-TN, fallback fr-FR)  ─┐
   or typed text (stage fallback)                         ├─► POST /api/voice/parse
   or optional server STT: faster-whisper "small"         ─┘
        │
        ▼
normalize(text): lowercase, Arabic→Arabizi transliteration map (ب→b, ع→3, ح→7, ق→9, خ→kh…),
                 Arabic & word numbers → digits ("3achra"/"عشرة" → 10), strip accents
        │
        ▼
intent classifier (TF-IDF char 2-5-grams + LogisticRegression)  → intent + probability
        │
        ▼
entity extraction (rules + rapidfuzz): amount, weight, unit, material, bill provider, person
        │
        ▼
if prob < 0.6 → "ma fhemtekch, 3awed?"   (optional: LLM fallback with a strict JSON schema)
        │
        ▼
reply + confirmation card ("Bi3t 10 kg plastique → 6 DT. Nakked?") → PIN if money moves
        │
        ▼
speechSynthesis reads the reply aloud
```

**Intents:** `sell`, `balance`, `pay_bill`, `withdraw`, `send_money`, `save_goal`, `score`, `points`, `insurance`, `advance`, `hotspots`, `referral`, `help`, `other`.

**Training data:** `ml/gen_darija_dataset.py` generates about **3 000 phrases** from templates × synonyms × materials × numbers, in **3 scripts** (Latin darija, Arabic script, French), with noise (typos, missing letters, `9/q`, `3/a`, `7/h` swaps). Example templates:

```
sell:     "bi3t {n} kilo {mat}", "ba3t {n} kg {mat}", "بعت {n} كيلو {mat_ar}", "j'ai vendu {n} kg de {mat_fr}"
balance:  "9addech 3andi fel compte", "chnowa rasidi", "قداش عندي", "combien j'ai"
pay_bill: "n7eb nkhalles factourat el {prov}", "khalles {prov}", "نخلص فاتورة {prov}"
withdraw: "n7eb nlem {n} dinar", "n7eb nos7eb {n}", "retirer {n} dinars"
```

Material lexicon: `plastique|plastik|blastik|9ar3a|bouteille|بلاستيك` → plastic; `karton|carton|cartoun|كرطون` → cardboard; `canette|kanet|7did|métal|حديد` → metal; `bellar|verre|zjej|زجاج` → glass.

**Train:** `python -m app.ml.train_intent`
- Split 80/20 stratified, `TfidfVectorizer(analyzer="char_wb", ngram_range=(2,5))` + `LogisticRegression(C=5, max_iter=2000, class_weight="balanced")`.
- Report the per-intent F1 score and a confusion matrix. Aim for **≥ 0.95** on synthetic data and check **20 real phrases** you record yourselves (put them in `ml/data/real_test.csv`).
- Save `artifacts/intent.joblib` with `model_version`.
- Store every voice request in `voice_logs`. That is your future real dataset.

**Optional LLM fallback:** only when confidence is low. Send a strict prompt (return JSON `{intent, amount, weight_kg, material, provider}`), validate it with Pydantic, and **never** execute without the user's confirmation + PIN.

### 5.2 Explainable collector score /100 (rules, no training)

`services/scoring.py`, pure functions, unit-tested:

| Dimension (weight) | Sub-indicators (each 0..1) |
|---|---|
| Economic activity (35) | active months over the last 6, sale regularity (1 − CV of weekly income), verified monthly income vs median |
| Wallet management (25) | cash available until the next income, bills paid on time, savings rate (withdrawing everything is **not** penalized) |
| Reliability (25) | % confirmed sales, disputes, verified anomalies |
| Commitments (15) | advances / credits repaid on time, current ones |

- **Missing data = unknown:** its weight is redistributed proportionally over the known dimensions. `confidence = known_weight / 100`, shown as Low / Medium / High.
- Points, kg, eco score and referrals are **never** inputs.
- Output: `{total, confidence, breakdown:[{dim, score, weight, reasons[], tips[]}], tier}` → `score_snapshots`.
- Inclusion tier: 1 Identity (1st confirmed sale), 2 Documented income (3 active months), 3 Ready to be assessed (6 months + tracked cash flow), 4 Formalization.
- A **collection point score** is computed the same way (turnover, active collectors, regularity, payments honored, seniority, documents).

### 5.3 TrustAI — anomaly / fraud detection (Isolation Forest + rules)

**Hybrid = rules (explainable) + model (unusual patterns).**

Rules (`services/fraud.py`):
- weight of one material > 300 kg for a collector on foot → high (the **2 000 kg demo sale** is caught here)
- weight > 4 × the collector's median, or z-score > 3 → medium
- price per kg outside the point's price ± 30 % → medium
- > 5 sales / day, or 2 sales < 10 min apart at different points → medium
- point × collector pair with an unusual share of the point's volume (collusion) → medium
- new account + referral bonus + first sale far above the average → medium

**Isolation Forest features (per sale):** `log(total_kg)`, kg per material, `kg / collector_median_kg`, `price_dev_pct`, `sales_today`, `minutes_since_last_sale`, `hour`, `weekday`, `account_age_days`, `pair_share_of_point_volume`, `point_daily_volume_ratio`.

**Training data:** `ml/gen_transactions.py` simulates 300 collectors × 6 months (lognormal weights per material, realistic schedules and seasonal patterns) plus **~2 % injected frauds** (inflated weight, duplicates, collusion pair, burst of sales). The same generator seeds the demo history.

**Train:** `python -m app.ml.train_fraud`
- `IsolationForest(n_estimators=200, contamination=0.02, random_state=42)` in a Pipeline with `StandardScaler`.
- Because the injected frauds are labelled, measure precision / recall / ROC-AUC on them.
- Final risk = `max(rule_level, model_level)`: low → confirmed; medium → provisional, points `pending`; high → `flagged`, human review in `/admin/fraud`. The **reasons** are shown (rule names + the top features that deviate).
- "An anomaly is not proof": the collector sees "en vérification" and can **contest**.

### 5.4 Income forecast (for the advance *Tasbi9a*)

- Weekly income series per collector. Model: `GradientBoostingRegressor` on lags (last 1–4 weeks, same week last month, mean, std, weekday mix), trained on the synthetic data. `python -m app.ml.train_forecast`. Report MAE vs a naive baseline (last week).
- Simpler alternative if time is short: an exponentially weighted mean × 0.9.
- Offer = `min(25 % of the forecast, cap 25 DT)` if 3+ months of history and no current advance. Repayment = 20 % kept on each next sale. The cost is shown before acceptance, and the advance is "granted by partner X (simulated)".

### 5.5 Financial coach (rules + templates)

- Inputs: average monthly income, essential spending (bills), goal.
- `months = ceil(target / monthly_saving)`; suggested saving = 10–15 % of income; sustainable credit installment = (income − essentials) × 0.3.
- Text in darija from templates, read aloud. Example: "Bech techri charrette b 400 DT, ken tlem 50 DT fel chhar, ba3d 8 chhour tkoun 3andek."

### 5.6 Hotspots map (*Win nal9a akther?*)

- Aggregate confirmed sales by **zone (grid cell ~500 m) × hour × material** (no individual tracking). Show the top zones with Leaflet + a heat layer, with filters by material and hour. Exclude dangerous zones (admin list). Synthetic data for the demo.

### 5.7 Micro-insurance per kg

- `5 millimes × kg` set aside on each sale (opt-in), shown on the ticket and summed in "Assurance mte3i" (simulated insurer).

### 5.8 Eco score and governorate challenge

- `eco_points = kg × points_per_kg(material)`, only for **low-risk / confirmed** sales.
- Monthly ranking: `0.60 × eco points per active collector (normalized) + 0.25 × material diversity (Shannon index) + 0.15 × progress vs last month`. Computed by an admin button (`/admin/governorates/compute`) and shown on the public page `/tartib`.
- Never used in the financial score.

---

## 6. Business rules to implement exactly

**Sale flow (`services/sales.py`)**
1. `create_draft(point, client_uuid)` → `identify(code|qr|phone)` → `add_participant` (duo: 2 codes, 50/50)
2. `add_item(material, weight, photo)`: price taken from `point_prices`, amount computed server-side
3. `submit` → fraud check → `pending_confirmation`
4. `confirm(participant, pin)` for each participant (or confirmation on the phone via polling)
5. When everyone has confirmed: `confirmed` (or `flagged`), then `pay(cash|wallet)`: a wallet credit only after server confirmation
6. Side effects in **one DB transaction**: wallet tx, insurance contribution, points (pending if medium risk), eco ledger, referral bonus check, audit log
7. The same `client_uuid` sent twice → return the existing sale (idempotent)

**Points and referrals (`services/points.py`, `referral.py`)**
- Individual: sponsor 50, newcomer 20, **after the newcomer's 1st confirmed sale**
- Duo with a newcomer: member 70, newcomer 40 · duo between members: 10 each, max once a day
- Group goal: 100 split · point onboards an active collector: 30
- Only **one bonus per sale** (the highest), never on a sale under review, the newcomer bonus only once per person, one referral level only, 18+ only
- Levels: Green < 500 ≤ Silver < 2 000 ≤ Gold (illustrative)

**Security**
- PIN required for: confirming a sale, payment, withdrawal, transfer, bill, consent
- Card: block / replace keeps `user_id`, so the history stays
- Consent: a partner sees a profile only if `consents` has a non-revoked row

**AlwaysOn / offline (if time allows)**
- Service worker caches the POS shell. Offline sales are stored in IndexedDB with `client_uuid` and status "en attente", then `POST /api/sync` when back online. The server deduplicates by `client_uuid`.
- Paper receipt numbers (`channel=paper`) are re-entered and then verified.
- **No balance is credited without server confirmation.**

---

## 7. Step-by-step build order

> Each step ends with something **visible and demo-able**. Steps marked ★ are the MVP "indispensable" items.

### Step 0 — Setup (30 min)
```powershell
cd C:\Users\inesb\Desktop\Raskl
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
git init
```
- Create the folders from 1.4, `.env.example` (`SECRET_KEY`, `DATABASE_URL=sqlite:///./raskl.db`, `DEMO_MODE=1`), `.gitignore` (`.venv`, `raskl.db`, `app/ml/artifacts/*.joblib` optional).
- `run.ps1`: `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`

### Step 1 — Foundation ★ (2 h)
- `config.py`, `database.py` (WAL + foreign keys), `main.py` (static, templates, SessionMiddleware, routers)
- All models from section 2, `scripts/init_db.py`
- `base_public.html` / `base_app.html` / `base_admin.html` with Tailwind CDN + HTMX + Alpine + fonts + brand CSS
- `i18n.py` + `locales/darija.json` with the strings from the dossier
- ✅ `/` displays "Aslema" and the DB is created.

### Step 2 — Home page + public site ★ (3 h)
- `public/home.html` with all sections from section 4, responsive (mobile check at 375 px)
- `/services`, `/tartib` (empty ranking for now)
- Images: hero, icons (Lucide/Heroicons inline SVG), illustrations
- ✅ The landing page looks finished. Take a screenshot for the pitch.

### Step 3 — Auth ★ (2–3 h)
- Role choice → HTMX form partials; register collector (phone + simulated OTP + PIN + referral code), register point (pending verification), login by phone/card code + PIN, admin/partner email + password
- `deps.require_role`, PIN keypad component, lockout after 5 failures, audit log
- ✅ The 4 roles log in and land on their own (empty) dashboards.

### Step 4 — Seed data (1 h, then keep improving it)
- `scripts/seed.py`: admin, 2 partners, 3 verified points with prices, **Ahmed** (card only, 6 months of history, goal "charrette 400 DT"), a few collectors in 6 governorates, uses `gen_transactions.py`
- ✅ `python -m scripts.seed` resets the demo in 5 seconds (important on stage).

### Step 5 — Collection point POS ★ (4–5 h) — *the core*
- `/p/collectors/new` + card generation (QR) + print page `print_card.html` (front/back as in the dossier)
- `/p/sale/new`: QR scan (`html5-qrcode`), code input, phone search; duo; lines with live total (HTMX OOB); photo upload; PIN confirmation per participant; payment cash/wallet; receipt with QR
- `/p/prices`, `/p/history`, card replacement
- ✅ Demo steps 1–3 work: Ahmed registered, Sami created, ticket at 12 DT confirmed by 2 PINs.

### Step 6 — Collector space ★ (4 h)
- Dashboard faithful to the **inspiration image** (sidebar, balance, quick actions, score ring, last transactions, goal, referral, eco card, assistant bubble), in darija
- Wallet (simulated): withdraw, send, top up, bills STEG/SONEDE/phone, all with PIN
- Sales list + **pending confirmation** polling (confirm a sale from the phone)
- Card page, points, levels, referral page
- ✅ After a sale at the point, the phone updates within 3 s.

### Step 7 — Score ★ (2–3 h)
- `services/scoring.py` + unit tests (missing data, redistribution, confidence)
- `/c/score`: ring + 4 bars + reasons + tips + inclusion tier; partner view reuses the same partial
- Point score on `/p`
- ✅ Ahmed shows a score of e.g. 72/100 with confidence "Medium" and clear reasons.

### Step 8 — Voice in darija ★ (4–5 h)
- `gen_darija_dataset.py` → `train_intent.py` → `intent.joblib` (print the F1 report)
- `services/voice_nlu.py` (normalize → classify → entities), `POST /api/voice/parse`
- `static/js/voice.js`: 🎤 button, Web Speech API, typed fallback, confirmation card, `speechSynthesis` reply
- Wire the intents to actions: sell (prefills a draft sale at the point / "pre-sale" on the phone), balance, bill, withdraw (PIN), score, goal
- ✅ "bi3t 3achra kilo plastique" → confirmation card "10 kg plastique ≈ 6 DT".

### Step 9 — Points, referral, savings and coach (3 h)
- Full referral rules (section 6), duo bonus, group goal (simple)
- Savings goals + coach text + voice reading
- ✅ Demo step 4: Sami's phone shows the referral bonus.

### Step 10 — TrustAI fraud ★ (3 h)
- `gen_transactions.py` with injected frauds → `train_fraud.py` (print precision/recall)
- `services/fraud.py` (rules + model + reasons), hooked into `sales.submit`
- `/admin/fraud` queue (auto-refresh), validate / reject, collector "contester" button
- ✅ Demo step 6: a 2 000 kg sale turns **red** and appears in the admin queue with its reasons.

### Step 11 — Back office: admin + partner (3 h)
- Admin dashboard KPIs (Chart.js), point verification, users/cards, audit log, campaigns
- Partner: list of consenting collectors, profile detail, printable **attestation d'activité**, consent revoke on the collector side
- ✅ The full loop: the collector consents → the partner sees the score.

### Step 12 — Innovations (3 h, simulated)
- Insurance per kg (ticket line + page), advance (`train_forecast.py` + offer + 20 % repayment on sales), hotspots map (Leaflet + aggregated synthetic data)
- Eco ledger + governorate ranking compute + public `/tartib` podium

### Step 13 — If time allows
- Offline mode (service worker + IndexedDB + `/api/sync`)
- Server STT with faster-whisper (if the Web Speech API is too weak with darija)
- Optional LLM fallback for low-confidence voice requests

### Step 14 — Quality and demo (last 3–4 h, non-negotiable)
- `pytest`: scoring, points rules, idempotency, fraud rules, NLU on 20 real phrases
- Mobile check (375 px), print check of card and receipt
- Rehearse the **3-minute demo** from the dossier 3 times, with `seed.py` reset between runs
- Stage backups: typed phrase instead of voice, preloaded photo, screenshots/video of each step
- Run on one laptop: point screen in the browser, collector "phone" = second window at mobile size (or a real phone via `ngrok http 8000` for HTTPS microphone access)

### Suggested split for a team of 3–4

| Person | Steps |
|---|---|
| A — Front / UI | 1 (templates), 2, 6 (UI), sign in/up UI, admin UI |
| B — Backend core | 1 (DB), 3, 4, 5, 9, offline |
| C — AI | 7, 8, 10, 12 (forecast, hotspots) |
| D (or A+B) — Pitch | demo script, slides, seed data story, tests |

---

## 8. Demo script mapping (3 min)

| Dossier step | Screen | Built in |
|---|---|---|
| 1. Register Ahmed without a phone, show the card | `/p/collectors/new` → `print_card` | Step 5 |
| 2. Sami arrives, the point creates Sami's account | same | Step 5 |
| 3. 3 materials, a ticket for two, each types a PIN | `/p/sale/new` | Step 5 |
| 4. Sami's phone: referral bonus + darija command | `/c`, 🎤 | Steps 6, 8, 9 |
| 5. Ahmed's score and charrette goal (seeded history, announced as seeded) | `/c/score`, `/c/goals` | Steps 4, 7, 9 |
| 6. 2 000 kg sale → alert | `/p/sale/new` → `/admin/fraud` | Step 10 |

---

## 9. Run commands (cheat sheet)

```powershell
.\.venv\Scripts\Activate.ps1
python -m scripts.init_db
python -m app.ml.gen_darija_dataset
python -m app.ml.train_intent
python -m app.ml.gen_transactions
python -m app.ml.train_fraud
python -m app.ml.train_forecast
python -m scripts.seed
uvicorn app.main:app --reload --port 8000
pytest -q
```

Demo accounts (created by `seed.py`, demo values only): admin, 1 partner, 1 point, Ahmed (card `B-10452`), Sami. Keep their credentials in `scripts/seed.py`, not in the slides.

---

## 10. Phase 2 — small, real, demo-ready (decided 5 Dec 2026)

Keep it **small**. No external API (no Claude API): only local models + libraries. Voice assistant: **frozen for now**.

### 10.1 Cards for everyone
- Every user has a card with a **unique number**: collector `B-xxxxx`, point agent `P-xxxxx` (DB unique index, never reused, lost card = blocked forever, history follows the user).
- "Carte mte3i" exists for **both** roles (view, print, QR = number only).

### 10.2 Sign-up
- Wallet starts at **0 DT** for both roles.
- **+100 no9at welcome**, shown but **locked 🔒** until the first confirmed sale (anti fake accounts).

### 10.3 Wallet (simulated money, demo screens)
| Operation | Where | Security | Fee |
|---|---|---|---|
| Deposit cash | at a point (agent = cash-in agent) | collector PIN + agent confirms | free |
| Withdraw cash | at a point / "distributeur" (demo only, just mentioned) | collector PIN | free at a point |
| Transfer | to a card number or phone | PIN, fee shown before PIN | **1 %, min 0.100 DT, max 1 DT** |
| Bills / top-up | app, or agent for a card-only collector | PIN | — |
- The **point has its own wallet**; it pays collectors from it. It cannot pay more than its balance.
- Deposits and transfers **never count as income** in the score (only confirmed sales do).

### 10.4 Sale declared by the collector (new core flow)
1. Collector: "Sajjel bi3a" → chooses the **point** → materials + kg → **photos** (one per material) → optional location at that moment → sends.
2. TrustAI pre-check on the declaration (photo reused? kg plausible? distance?) → shown to the agent.
3. The point agent gets a **notification** (inbox) and decides:
   - **Accept + pay now** (wallet: point wallet → collector wallet; or cash: collector confirms with PIN that he received it). The **agent's weight wins**; if it differs from the declaration, the collector must agree with his PIN (or contest).
   - **Accept, pay later** → the collector sees "testanna flousek" (debt of the point, visible, counts against "payments honoured").
   - **Refuse** (reason) or **Report** (fake photo, material missing...).
4. **Money moves only after the point confirms.** A fake photo alone can never create money.
5. **Card-only collector**: the agent does the whole flow on the POS (scan/type card number, photos, weight), the collector types his PIN on the point screen.

### 10.5 Small real AI (local)
| # | AI | How |
|---|---|---|
| ① | Material in the photo (plastic / cans / cardboard / glass) | MobileNetV3 fine-tuned (PyTorch, RTX 2050) on a public dataset (TrashNet-like) + our own demo photos in `data/photos/<material>/` |
| ② | Reused / duplicated photo | perceptual hash (`imagehash`), distance ≤ 6 → alert |
| ③ | TrustAI risk | explainable rules + Isolation Forest on a synthetic dataset with injected fraud (precision/recall shown to the jury) |
- Scale OCR: **later**. Voice: **later**.

### 10.6 Points & gamification (small)
- Shop: 1 000 no9at = bon d'achat 10 DT, gloves, bags, cart. Levels Green/Silver/Gold + 3 badges (regular, saver, good sponsor).
- Points split **by kg** in a team (2–4 via QR scan), never multiplied. Max 5 rewarded referrals / month.
- Points **never** enter the financial score.

### 10.7 Reports (signalements)
- Collector ↔ point, with evidence (sale + photos + message). Admin consults everything and marks **founded / unfounded**. Only founded reports hit score and points.

### 10.8 Build order
1. Cards for point agents + Carte mte3i for both + locked welcome points.
2. Point wallet + deposit/withdraw at the point + transfer with fee (demo screens).
3. Declared sale (photos, point choice) → point inbox → pay now / pay later / refuse / report.
4. AI ② image hash + TrustAI on declarations.
5. AI ① material model (dataset + training script).
6. Gift shop, levels, badges; team collection by QR.
7. Reports + admin views; tests; reseed.

### 10.9 Status (5 Dec 2026)
**Done, tested (21 tests pass) — steps 1, 2, 3, 4 and 7 of 10.8:**
- **Cards:** every collector has a `B-xxxxx` card and every point agent a `P-xxxxx` card (unique, QR), at `/c/card` and `/p/card`. Every new account gets a wallet at 0 DT and 100 welcome points, which stay *locked* until the first confirmed sale.
- **Point wallet** (`/p/wallet`, seed: 2 000 DT per verified point):
  - Dépôt: the collector hands cash, and the money goes into his wallet.
  - Retrait: the money leaves his wallet, and he gets cash.
  - Recharge (simulated).
  - The collector confirms each operation with **his PIN** on the point's screen.
  - The ATM is only mentioned in the demo.
- **Transfers:** to a collector or a point. The fee is 1 % (min 0.100 DT, max 1 DT) and is shown before sending.
- **Declared sale** (`/c/declare`): the collector chooses the point, enters kg per material, adds a photo per material, a scale photo and a note, and can add his location *at that moment only*.
  → The point's **Talabat** inbox (`/p/inbox`, with a badge in the sidebar, the bell and the dashboard) shows the photos and the TrustAI box.
  → The agent **weighs for real** (his weight counts) and chooses **Wallet now / Cash / Ba3d (later)**, or **Refus**, or **Signaler**.
  → The collector confirms with his PIN.
  → With Wallet, the money really leaves the point's wallet; the point can't accept if its balance is too low.
  → With Ba3d, the sale shows "Testanna flousek" on the collector's side and "Ma tkhalsetch" plus a **Khalles** button in the point's history.
- **Pay later at the POS too** (the "Ba3d" option next to Wallet and Cash).
- **AI ② (real):** a pHash (`imagehash`) on every photo. A reused or recycled photo raises a high TrustAI alert. TrustAI also checks:
  - declared vs weighed gap above 25 %;
  - declaration without a photo;
  - distance above 15 km from the point.
- **Reports:** collector ↔ point, with sale, photos and message. On `/admin/reports` the admin rules **Fondé** (−50 points and −10 % on the score's reliability axis) or **Non fondé** (no impact), with a note kept in the audit log. Everywhere else the admin only consults.

**Next:**
1. AI ① material classifier. Put the user's photos in `data/photos/<plastic|metal|carton|glass>/` (about 30 per class), add a public TrashNet-like dataset, write a `scripts/train_material.py` script (MobileNetV3-small, PyTorch, GPU), then add a check: "the photo shows cans but you declared plastic" → medium alert.
2. TrustAI ③: an Isolation Forest on synthetic data (with precision and recall for the jury).
3. Gift shop + levels/badges + team collection by QR (points split by kg) + max 5 referrals/month.
4. Later: voice (declare everything by voice), scale OCR.

**Demo script (declared sale):**
1. Log in as Ahmed `B-10452 / 1234` → Sajjel bi3a → Tunis Recycle, 10 kg plastic + photo → send.
2. Log in as the point `71000001 / 4321` → bell (1) → Talabat → Ewzen 9.5 kg → Wallet → PIN 1234.
3. Receipt: the point's wallet goes down and Ahmed's goes up.
4. Send the same photo again: TrustAI shows a high alert.

### 10.10 Status (5 Dec 2026, evening): real AI + nearby points + score
**AI ①: material in the photo (real, trained)**
- Data: TrashNet (Thung & Yang, Stanford 2016), downloaded from the author's GitHub. It has 2,527 photos; *paper* is merged into *cardboard* and *trash* becomes *other*. Own photos can be added in `data/photos/<plastic|metal|cardboard|glass|other>/`; they count ×3.
- Model: MobileNetV2 pretrained on ImageNet (ONNX Model Zoo) is kept **frozen** and extracts 1,280 features per photo. A logistic-regression head (scikit-learn) is trained on top, with mirror-flip augmentation.
- Results: **87.2 % accuracy** on 506 test photos; cardboard reaches F1 0.96. Training takes about 1 min on CPU: `.venv/Scripts/python.exe -m scripts.train_material`. Metrics are in `app/ml/material_metrics.json`.
- In the app:
  - The collector sees "AI: Canettes 94 % ✓" live under each photo.
  - The point sees an AI chip on each photo in Talabat.
  - TrustAI adds a medium alert if the photo shows another material, or nothing recyclable (confidence ≥ 60 %).

~~OCR of the scale photo~~: removed in 10.13 (the point re-weighs anyway; the photo added nothing).

**Nearby points: do they pay well?** (`/c/nearby`)
- Map plus a list sorted by distance, using the browser location (not stored) or the governorate centre.
- Per point: % paid on the spot, average delay, current debts, oldest debt, declarations refused, founded reports, and the tariff per material.
- 5 stars, computed only from real sales of the last 90 days.

**Score:**
- Activity now counts **how many different points** (bonus up to 3 points in 90 days).
- Wallet is penalised (up to −40 % of that axis) when more than 50 % of sale credits are fully withdrawn **within the hour**. Normal withdrawals are not penalised.
- Founded reports lower reliability.

**Wallet history:** filters in/out × 7 d / 30 d / 3 months / all, the balance after each operation, in/out totals, and "Flous testanna-hom" (money the points still owe, with date and days waiting). Every sale now stores `paid_at`.

**Demo data:** Grand Tunis has 6 points with different habits:
- Tunis Recycle, Ettadhamen and Manouba pay on the spot;
- Ben Arous pays 2–6 days later;
- La Marsa pays more per kg but runs debts and has a founded report.

Collectors with different profiles:
- Rim: regular, 4 points, saves; score 81.
- Karim: one point, La Marsa, owed money.
- Walid: takes every dinar out at once; score 58.
- Imed and Hela: Ben Arous.

### 10.11 Wallet, Cha9a9ati, gifts (5 Dec 2026, night)
- **No more "Os7ob" in the app.** Cash goes in and out only **at a collection point**: the agent enters the amount, the collector types his PIN on the agent's screen. The partner ATM is mentioned only in the demo.
- **Every money action has 2 popups.**
  1. *Before:* a real calculation: current balance − amount − fee (transfers: 1 %, min 0.100, max 1 DT) = balance after. If the result is below 0, it shows "Rasidek ma ykaffich" in red and the **PIN keypad doesn't appear**.
  2. *After:* a popup "balance before → after" with the amount animating down (or up).

  This works for send, bill, top-up, the jar, and cash-in/cash-out at the point, where the agent's screen shows the live "point wallet before → after".
- **The server re-checks everything**, whatever the screen shows:
  - balance (`post()` refuses any negative balance);
  - PIN (attempt counter + lock);
  - valid amounts (`nan`, `inf` and 0 are refused);
  - 1,500 DT cap on level-1 wallets.
- **Cha9a9ati** (replaces "Ahdefi"): a jar per project (moto, cart, phone, family, house, health…), up to 3 open at once.
  - Money put in leaves the spendable balance and is **locked**: "Ksar" is refused until the goal is reached.
  - Deposits above what is missing are capped.
  - Each jar has its dated history.
  - Once the goal is reached: "🔨 Kassar el cha9a9a" (PIN) → the money comes back to the balance.
- **Milestone gifts** at 100 / 250 / 500 / 1,000 / 2,000 / 5,000 points **earned**: kit, bags, 10 DT voucher, transport pass, 50 DT voucher, cart.
  - Claiming a gift **doesn't remove any points**: the counter only goes up, as pure encouragement. It isn't counted in the financial score either.
  - Each gift can be claimed only once and comes with a code (`RSK-XXXXXXXX`).

### 10.12 Bill fix + PDF receipt (5 Dec 2026)
- **Bug "Khalles doesn't ask for the PIN / doesn't pay":** the code was correct (tested), but the dev server was serving a mix of old and new code.
  - Cause: on Windows, `uvicorn --reload` waited forever for the browser's connections to close before restarting. Templates reload on their own, Python code doesn't, so a new page ran on old Python.
  - The browser could also keep an old `pin.js` in cache.
  - Fix: `--reload-dir app --timeout-graceful-shutdown 2` (README + `.claude/launch.json`), and `pin.js` / `app.css` are now versioned (`?v=<mtime>`).
- **PDF receipt** (`/c/wallet/tx/<id>/receipt.pdf`, fpdf2) for every wallet operation. It contains:
  - number `REC-YYYYMMDD-000123`, client, card, operation, provider + bill reference;
  - amount, fee, balance after;
  - QR code + HMAC verification code;
  - the note "paiement simulé".

  Download it from the "after" popup or from any line of the history. Only the wallet owner can download it (404 for anyone else).
- A paid bill is now linked to its transaction (`ref_type="bill"`), and the balance is checked before the bill is created.

### 10.13 Logic pass: no scale photo, prices, ratings, live score (5 Dec 2026)

**Removed: the scale (balance) photo + OCR.** The point re-weighs every declaration on its own scale and *its* weight is what counts, so a photo of the collector's scale added nothing. Gone: the 4 `scale_*` columns, `scale_ocr.py`, RapidOCR, the TrustAI checks, and the UI in declare, inbox, admin reports and my sales.

**Point prices** (`/p/prices`). The point sets its own price per kg, and that price is what the ticket uses (kg × price). The page now shows, per material, the min → max and the average paid by the *other* points, with "a9al / a7sen mel marché". An invalid value (text, 0, > 20 DT) is ignored and reported; it is never saved as 0.

**Ratings** (`ratings` table, `app/services/ratings.py`).
- After a confirmed sale, each side may rate the other once: 1–5 stars plus quick tags.
  - Collector → point: "Khlas fel wa9t", "Wazn s7i7", "Ta2khir fel khlas"…
  - Point → collector: "Matière ndhifa", "Mfarza behi", "Matière mkhallta"…
- "From time to time", not after every bag: one invitation at a time, only for a sale from the last 14 days, and none for 3 days after answering. "Ba3d" (skip) counts as answered.
- Shown where people choose:
  - stars and top tags in "Win nbi3?" (points), in Talabat (collectors), and on the point dashboard and score page (what others say about me).
- Ratings are **not** a score input: they are subjective and easy to game.
- Seed: about 1 sale in 4 is rated by each side. La Marsa ≈ 2.4★ ("Ta2khir fel khlas"), Manouba 5★, Bilel ≈ 2.7★ ("Matière mkhallta").

**Live score**
- `scoring.compute(db, user, now)` now stops every query at `now`, so the score at any past date is *replayed* from real data, not invented.
- `scoring.record(db, user, reason)` runs after every event that can move the score:
  - sale confirmed or settled;
  - bill, top-up or transfer;
  - jar deposit or break;
  - cash deposit or withdrawal at a point;
  - a founded report.
  - It also runs on dashboard or score open (time passing).
  - A snapshot is stored only if the number changed, with the event as the reason (new column `score_snapshots.reason`).
- `/c/score`:
  - "Kifech score mte3ek tbna": line chart of the history, with the reason in the tooltip.
  - "Chnowa baddel": each change ±N with its reason and the axis that moved (Nachat +2, Wallet −5…).
  - When an "unknown" axis starts to count (for example a first bill makes the wallet axis known), the line says "Axe jdid y7seb · confiance X %", so a change is never unexplained.
- The seed replays 26 weeks per collector ("Jem3a: 4 bi3a, 1 factoura, 1 retrait"). Ahmed's score is now his real computed score (92), not the static 78 snapshot.

**Readable labels**: Paiement (Wallet / Cash / Ba3d), risk (Behi / Thabbet / Khatar, faible / moyen / élevé), advance and alert statuses.

**Tests**: `tests/test_phase3.py` covers:
- referral (register with code → first sale → +50 / +20, referral granted, first score snapshot);
- ratings both ways (range, once per sale, cooldown, skip, display);
- score moves after a bill and the history shows it;
- prices and market, and the new price used on the ticket;
- a founded report lowers the score.

Full suite: **33 passed**. The crawl of every page for collector, point, admin and partner shows 0 errors.

