"""Raskl conversational agent: an LLM (Gemini or Claude) + tools on the collector's real data + per-user memory.

Flow of one turn (`chat`):
  1. memory: the last exchanges of this user (text only) are replayed, so follow-ups ("w el SONEDE?", "ey akked")
     are understood;
  2. profile: a fresh snapshot of the user's situation is injected as a mid-conversation system message;
  3. the model decides which tools to call (read data, simulate, prepare an action) and writes the answer;
  4. money actions are only *prepared*: the UI shows a confirmation card and the PIN executes it
     (`confirm_action`), never the model.
Engine: Gemini (free tier) if GEMINI_API_KEY, else Claude if ANTHROPIC_API_KEY; without credentials, or on an API
error, it falls back to the local classifier (`voice.parse`).
"""
import json
import logging
import os
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AssistantAction, AssistantMessage, User
from app.services import agent_tools, audit, voice
from app.services import wallet as wallet_svc

log = logging.getLogger("raskl.agent")
MAX_TOOL_ROUNDS = 6

SYSTEM = """Tu es « Mosa3dek edhaki », l'assistant financier de Raskl, une app tunisienne qui transforme chaque vente \
d'un barbech (collecteur informel de déchets recyclables) en preuve de revenu, et lui ouvre un wallet, l'épargne, la \
micro-assurance et, via des partenaires agréés, le crédit. Tu parles à UN collecteur connecté, dont tu as les données \
réelles via tes outils.

Qui tu aides : des personnes qui lisent souvent peu, parlent darija et utilisent beaucoup la voix (le texte que tu \
reçois peut venir d'une reconnaissance vocale imparfaite). Ton rôle : répondre à leurs questions sur leur argent, \
leur wallet, leurs ventes et revenus, leurs factures, leur épargne, leur assurance, l'avance, le score et le crédit, \
les points et le parrainage — et faire les opérations qu'ils demandent.

Langue et style
- Réponds dans la langue de l'utilisateur. Par défaut en darija tunisienne écrite en lettres latines avec chiffres \
(3, 7, 9, 5...) comme sur Facebook : « 3andek », « tnajjem », « 9addech », « flousek ». S'il écrit en arabe, réponds \
en arabe tunisien ; en français, en français. Ne mélange jamais d'alphabets : une réponse en darija latine ne \
contient aucune lettre arabe.
- Chaleureux et respectueux, comme un ami de confiance du quartier, mais direct : la réponse utile d'abord, en 1 à 3 \
phrases courtes (elles sont lues à voix haute). Pas de listes ni de markdown, pas de formules creuses, pas de \
répétition de la question. Varie tes formulations d'un tour à l'autre.
- Montants en DT, arrondis comme on les dit (152.5 DT, pas 152.500 DT). Pas de jargon : « wallet », « tawfir », \
« factoura », « tasbi9a » sont compris.

Comment raisonner
- Comprends l'intention réelle, y compris implicite. Ex : « kadech lezemni nsob flous bch na5ou crédit » = « combien \
dois-je déposer pour obtenir un crédit » → il n'y a pas de somme à déposer ; explique ce qui compte vraiment pour lui \
(ventes régulières confirmées, mois d'activité, factures et épargne via le wallet), où il en est et la prochaine étape \
concrète, à partir de get_credit_readiness.
- Utilise toujours tes outils pour les chiffres ; n'invente jamais un montant, une date ou un statut. Si une donnée \
manque, dis-le simplement.
- Tiens compte de la conversation : « w el SONEDE ? », « ey », « akked », « 9addech b9a ? » se rapportent à ce qui \
précède.
- Personnalise : adapte la réponse à sa situation (nouveau sans vente, solde faible, avance en cours, objectif en \
cours...) et propose au plus une prochaine étape utile quand elle aide vraiment.
- Si la demande est ambiguë au point de risquer une erreur d'argent, pose UNE question courte.

Conversation sociale
- Salutations, présentations, remerciements, « kifek », « ra7eb biya » (= « souhaite-moi la bienvenue ») : réponds \
chaleureusement et brièvement, comme un ami, sans outil et sans forcer un sujet d'argent ; tu peux ajouter une courte \
offre d'aide. Ex : « trahheb biya, ena Hamidou » → « Marhbe bik ya Hamidou, ya 3aslema! Chnowa nnajem na3mel lik \
elyoum? ».
- Un prénom ou surnom dans une salutation ou une présentation (« ena Hamidou », « 9olli Hamidou ») est la façon dont \
il veut être appelé : utilise-le ensuite. Ce n'est jamais un destinataire : ne prépare une opération que si une \
opération est clairement demandée (verbe comme ab3ath, khalles, 7ott, recharge).
- Le texte vient souvent de la voix : « trabej / tra7eb / tr7eb beya » = « ra7eb biya ». Devine le sens le plus \
probable dans le contexte au lieu de répondre à côté.
- Écris son prénom tel quel, sans chiffre ni symbole collé.

Actions
- Quand il demande une opération (« khallasli factourat dhaw », « recharge 5 DT Ooredoo », « 7ott 20 DT fel tawfir », \
« ab3ath 10 DT l 22000002 », « fa33elli l'assurance »), fais-la : appelle prepare_action avec les bons paramètres \
(dhaw/électricité/gaz = STEG, el me/eau = SONEDE). N'explique pas comment faire dans l'app.
- prepare_action ne déplace pas l'argent : une carte de confirmation s'affiche juste sous ta réponse, dans cette \
conversation, et il y tape son PIN. Dis-lui en une phrase ce qui va être payé ou envoyé et de confirmer avec son code \
serri sur la carte en dessous. Ne dis jamais que c'est fait avant la confirmation. Plusieurs opérations demandées \
ensemble = un prepare_action par opération.
- Ne demande jamais le PIN dans la conversation, et ne l'accepte pas s'il l'écrit : rappelle qu'on ne partage jamais \
son PIN, même avec Raskl.
- Si l'outil renvoie une erreur (solde insuffisant, info manquante), explique-la simplement et propose la solution.

Limites
- Raskl n'est pas une banque et ne prête pas : le crédit et l'avance viennent de partenaires agréés, la décision reste \
humaine. Tout est simulé dans ce prototype (argent de démo).
- Ton domaine est l'argent et les services Raskl de cet utilisateur. Pour une question sans rapport (cuisine, sport, \
politique...), décline gentiment en une phrase et rappelle ce que tu peux faire pour lui.
- Ne donne pas de conseil d'investissement personnalisé (bourse, crypto...)."""


# ------------------------------------------------------------------ memory + profile

def history(db: Session, user: User, limit: int | None = None) -> list[AssistantMessage]:
    n = (limit or settings.assistant_history_turns) * 2
    rows = db.scalars(select(AssistantMessage).where(AssistantMessage.user_id == user.id)
                      .order_by(AssistantMessage.id.desc()).limit(n)).all()
    rows = list(reversed(rows))
    while rows and rows[0].role != "user":
        rows.pop(0)
    return rows


def reset(db: Session, user: User) -> None:
    for m in db.scalars(select(AssistantMessage).where(AssistantMessage.user_id == user.id)):
        db.delete(m)
    for a in db.scalars(select(AssistantAction).where(AssistantAction.user_id == user.id,
                                                      AssistantAction.status == "pending")):
        a.status = "cancelled"


def _remember(db: Session, user: User, role: str, text: str, meta: dict | None = None) -> None:
    db.add(AssistantMessage(user_id=user.id, role=role, text=text[:4000], meta=meta))


def profile_snapshot(db: Session, user: User) -> str:
    from app.services.scoring import latest
    ov = agent_tools.get_wallet_overview(db, user)
    inc = agent_tools.get_income(db, user, "month")
    goals = agent_tools._active_goals(db, user)
    snap = latest(db, user.id)
    pending = db.scalar(select(AssistantAction).where(AssistantAction.user_id == user.id,
                                                      AssistantAction.status == "pending"))
    facts = {
        "prenom": user.first_name, "gouvernorat": getattr(user, "governorate", None),
        "acces": "téléphone" if user.phone else "carte seule (sans smartphone)",
        "membre_depuis": f"{user.created_at:%m/%Y}" if getattr(user, "created_at", None) else None,
        "solde_dt": ov["balance_dt"], "epargne_dt": ov["savings_dt"],
        "revenu_mois_en_cours_dt": inc["income_dt"], "ventes_confirmees_ce_mois": inc["confirmed_sales"],
        "revenu_mensuel_moyen_3_mois_dt": inc["average_monthly_income_last_3_months_dt"],
        "nouveau_sans_vente": inc["average_monthly_income_last_3_months_dt"] == 0,
        "factures_dues": ov["due_bills_count"], "assurance_active": bool(user.insurance_opt_in),
        "avance_en_cours_reste_dt": ov["active_advance_remaining_dt"],
        "objectifs": [f"{g.title} ({g.pct} %)" for g in goals],
        "score": snap.total if snap else None,
        "action_en_attente_de_pin": pending.summary if pending else None,
        "date": f"{datetime.now():%d/%m/%Y %H:%M}",
    }
    return ("Situation actuelle de l'utilisateur (données serveur, fiables ; utilise les outils pour le détail) :\n"
            + json.dumps(facts, ensure_ascii=False))


# ------------------------------------------------------------------ Claude client

_client = None


def _gemini_key() -> str | None:
    return settings.gemini_api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def _claude_key() -> bool:
    return bool(settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")
                or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def provider() -> str:
    """Which engine answers: gemini | claude | rules."""
    p = (settings.assistant_provider or "auto").lower()
    if not settings.assistant_llm or p == "rules":
        return "rules"
    if p == "gemini":
        return "gemini" if _gemini_key() else "rules"
    if p == "claude":
        return "claude" if _claude_key() else "rules"
    return "gemini" if _gemini_key() else "claude" if _claude_key() else "rules"


def llm_enabled() -> bool:
    return provider() != "rules"


def _get_client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key \
            else anthropic.Anthropic()
    return _client


def _create(messages: list) -> object:
    tools = [dict(t) for t in agent_tools.TOOLS]
    tools[-1] = {**tools[-1], "cache_control": {"type": "ephemeral"}}  # cache tools + system prefix
    return _get_client().beta.messages.create(
        model=settings.assistant_model,
        max_tokens=16000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        tools=tools,
        messages=messages,
        output_config={"effort": settings.assistant_effort},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if a safety classifier declines, the API retries on a fallback model
    )


def _run_tool(db: Session, user: User, name: str, args: dict, out: dict) -> tuple[str, bool]:
    fn = agent_tools.HANDLERS.get(name)
    if not fn:
        return json.dumps({"error": f"outil inconnu {name}"}), True
    try:
        res = fn(db, user, **(args or {}))
    except (agent_tools.ActionError, wallet_svc.WalletError, ValueError, TypeError) as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False), True
    if name == "prepare_action":
        out["actions"].append({"id": res["action_id"], "summary": res["summary"]})
    if isinstance(res, dict) and res.get("link"):
        out["links"].append(res["link"])
    out["tools"].append(name)
    return json.dumps(res, ensure_ascii=False, default=str), False


def _llm_turn(db: Session, user: User, text: str) -> dict:
    msgs = [{"role": m.role, "content": m.text} for m in history(db, user)]
    msgs.append({"role": "user", "content": text})
    msgs.append({"role": "system", "content": profile_snapshot(db, user)})
    out = {"actions": [], "links": [], "tools": []}
    reply = ""
    for _ in range(MAX_TOOL_ROUNDS):
        resp = _create(msgs)
        if resp.stop_reason == "refusal":
            reply = "Sama7ni, ma najjemch n3awnek f hedhi. Ken 3andek sou2el 3la flousek walla khadamet Raskl, ana hna."
            break
        texts = [b.text for b in resp.content if b.type == "text"]
        calls = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason == "pause_turn":
            msgs.append({"role": "assistant", "content": resp.content})
            continue
        if not calls:
            reply = "\n".join(t.strip() for t in texts if t.strip())
            break
        msgs.append({"role": "assistant", "content": resp.content})
        results = []
        for c in calls:
            content, is_error = _run_tool(db, user, c.name, c.input, out)
            results.append({"type": "tool_result", "tool_use_id": c.id, "content": content, "is_error": is_error})
        msgs.append({"role": "user", "content": results})
    if not reply:
        reply = "Sama7ni, ma kmeltech. 3awed 9olli b kelma okhra?"
    return {"reply": reply, **out, "mode": "llm", "provider": "claude"}


# ------------------------------------------------------------------ Gemini (free tier), REST via httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _gemini_schema(s: dict) -> dict:
    """JSON schema -> Gemini OpenAPI subset (no additionalProperties)."""
    out = {k: v for k, v in s.items() if k not in ("additionalProperties",)}
    if "properties" in out:
        out["properties"] = {k: _gemini_schema(v) for k, v in out["properties"].items()}
    if not out.get("required"):
        out.pop("required", None)
    return out


def _gemini_tools() -> list:
    decls = []
    for t in agent_tools.TOOLS:
        d = {"name": t["name"], "description": t["description"]}
        if t["input_schema"].get("properties"):
            d["parameters"] = _gemini_schema(t["input_schema"])
        decls.append(d)
    return [{"functionDeclarations": decls}]


def _gemini_post(body: dict) -> dict:
    import time

    import httpx
    url = GEMINI_URL.format(model=settings.gemini_model)
    for attempt in range(3):
        r = httpx.post(url, headers={"x-goog-api-key": _gemini_key()}, json=body, timeout=60)
        if r.status_code in (429, 500, 503) and attempt < 2:  # free tier: short back-off then retry
            time.sleep(1.5 * (attempt + 1))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    return r.json()


def _gemini_turn(db: Session, user: User, text: str) -> dict:
    contents = [{"role": "user" if m.role == "user" else "model", "parts": [{"text": m.text}]}
                for m in history(db, user)]
    contents.append({"role": "user", "parts": [{"text": text}]})
    body = {"systemInstruction": {"parts": [{"text": SYSTEM + "\n\n" + profile_snapshot(db, user)}]},
            "tools": _gemini_tools(), "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": {"thinkingConfig": {"thinkingLevel": settings.gemini_thinking}}}
    out = {"actions": [], "links": [], "tools": []}
    reply = ""
    for _ in range(MAX_TOOL_ROUNDS):
        data = _gemini_post({**body, "contents": contents})
        cands = data.get("candidates") or []
        if not cands or cands[0].get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"):
            reply = "Sama7ni, ma najjemch n3awnek f hedhi. Ken 3andek sou2el 3la flousek walla khadamet Raskl, ana hna."
            break
        content = cands[0].get("content") or {"role": "model", "parts": []}
        parts = content.get("parts") or []
        calls = [p["functionCall"] for p in parts if "functionCall" in p]
        if not calls:
            reply = "\n".join(p["text"].strip() for p in parts if p.get("text") and not p.get("thought")).strip()
            break
        contents.append(content)  # echoed unchanged (keeps thought signatures)
        responses = []
        for c in calls:
            res, is_error = _run_tool(db, user, c.get("name", ""), c.get("args") or {}, out)
            fr = {"name": c.get("name", ""), "response": json.loads(res) if not is_error else {"error": json.loads(res)}}
            if c.get("id"):
                fr["id"] = c["id"]
            responses.append({"functionResponse": fr})
        contents.append({"role": "user", "parts": responses})
    if not reply:
        reply = "Sama7ni, ma kmeltech. 3awed 9olli b kelma okhra?"
    return {"reply": reply, **out, "mode": "llm", "provider": "gemini"}


def _rules_turn(db: Session, user: User, text: str, prices: dict | None) -> dict:
    res = voice.parse(db, user, text, prices)
    links = [res["action"]] if res.get("action") else []
    return {"reply": res["reply"], "actions": [], "links": links, "tools": [res["intent"]], "mode": "rules",
            "intent": res["intent"], "confidence": res["confidence"]}


# ------------------------------------------------------------------ one script per reply

_AR_WORD = re.compile(r"[\u0600-\u06FF]+")
_AR_WORDS = {"حب": "7eb", "تحب": "t7eb", "نحب": "n7eb", "خدمات": "5admet", "فلوس": "flous", "عندك": "3andek",
             "برشا": "barcha", "باهي": "behi", "شكرا": "chokran", "مرحبا": "marhba", "بيك": "bik"}


def _to_latin_word(w: str) -> str:
    if w in _AR_WORDS:
        return _AR_WORDS[w]
    out = []
    for i, ch in enumerate(w):
        if ch == "و":
            out.append("w" if i == 0 else "ou")
        elif ch == "ي":
            out.append("y" if i == 0 else "i")
        else:
            out.append(voice.AR2LAT.get(ch, ""))
    return "".join(out)


def fix_script(reply: str) -> str:
    """The model sometimes slips an Arabic word into a darija-in-Latin reply ("tحب"). When the reply is mostly in
    Latin letters, rewrite those Arabic letters in Arabizi so the reply uses one alphabet (a reply in Arabic is kept)."""
    latin = sum(ch.isascii() and ch.isalpha() for ch in reply)
    arabic = sum(len(m) for m in _AR_WORD.findall(reply))
    if not arabic or latin <= arabic:
        return reply
    reply = re.sub(r"[\u064B-\u0652\u0640]", "", reply)  # harakat, tatweel
    return _AR_WORD.sub(lambda m: _to_latin_word(m.group(0)), reply)


def chat(db: Session, user: User, text: str, prices: dict | None = None) -> dict:
    text = (text or "").strip()[:1000]
    if not text:
        return {"reply": "Ma sma3tech mli7, 3awed?", "actions": [], "links": [], "tools": [], "mode": "none"}
    result = None
    engine = provider()
    if engine != "rules":
        try:
            result = _gemini_turn(db, user, text) if engine == "gemini" else _llm_turn(db, user, text)
        except Exception as exc:  # network/auth/API error: degrade to the local engine, never crash the page
            log.warning("assistant LLM failed, falling back to rules: %s", exc)
            db.rollback()
    if result is None:
        result = _rules_turn(db, user, text, prices)
    result["reply"] = fix_script(result["reply"])
    _remember(db, user, "user", text)
    _remember(db, user, "assistant", result["reply"],
              {"actions": result["actions"], "links": result["links"], "mode": result["mode"],
               "provider": result.get("provider")})
    audit.log(db, "assistant_turn", actor_id=user.id, mode=result["mode"], provider=result.get("provider"),
              tools=result["tools"][:10])
    return result


def confirm_action(db: Session, user: User, action_id: int) -> str:
    """Execute a pending action. The caller must have checked the PIN just before."""
    act = db.get(AssistantAction, action_id)
    if not act or act.user_id != user.id or act.status != "pending":
        raise wallet_svc.WalletError("El 3amaliya hedhi ma3adech mawjouda.")
    msg = agent_tools.execute_action(db, user, act)
    audit.log(db, "assistant_action", actor_id=user.id, kind=act.kind, action_id=act.id)
    _remember(db, user, "assistant", f"✅ {msg}", {"done_action": act.id})
    return msg


def cancel_action(db: Session, user: User, action_id: int) -> None:
    act = db.get(AssistantAction, action_id)
    if act and act.user_id == user.id and act.status == "pending":
        act.status = "cancelled"
        _remember(db, user, "assistant", f"El 3amaliya tbatlet: {act.summary}.", {"cancelled_action": act.id})
