"""t("key") -> darija (Latin letters) by default, with fr / ar."""
import json
from pathlib import Path

LOCALES_DIR = Path(__file__).parent / "locales"
LANGS = ("darija", "fr", "ar")
DEFAULT_LANG = "darija"

_catalog: dict[str, dict[str, str]] = {}


def load() -> None:
    for lang in LANGS:
        path = LOCALES_DIR / f"{lang}.json"
        _catalog[lang] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def t(key: str, lang: str = DEFAULT_LANG, **kwargs) -> str:
    text = _catalog.get(lang, {}).get(key) or _catalog.get(DEFAULT_LANG, {}).get(key) or key
    return text.format(**kwargs) if kwargs else text


load()
