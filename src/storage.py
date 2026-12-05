import json
from dataclasses import asdict, fields
from .config import DATA
from .models import Ilan

ILAN_DOSYA = DATA / "ilanlar.json"
DURUM_DOSYA = DATA / "durum.json"
_ALANLAR = {f.name for f in fields(Ilan)}


def load_db() -> dict[str, Ilan]:
    if not ILAN_DOSYA.exists():
        return {}
    ham = json.loads(ILAN_DOSYA.read_text(encoding="utf-8"))
    return {k: Ilan(**{a: b for a, b in v.items() if a in _ALANLAR}) for k, v in ham.items()}


def save_db(db: dict[str, Ilan]) -> None:
    ham = {k: asdict(v) for k, v in db.items()}
    ILAN_DOSYA.write_text(json.dumps(ham, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def load_durum() -> dict:
    if DURUM_DOSYA.exists():
        return json.loads(DURUM_DOSYA.read_text(encoding="utf-8"))
    return {"kaynaklar": {}}


def save_durum(d: dict) -> None:
    DURUM_DOSYA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
