import os
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)


def _bildirim_ayari(profil: dict) -> dict:
    # Bu depoda bildirim Trabzon ile sınırlıdır; gizli profil bilgileri değişmez.
    return {**profil, "il_tercih": ["Trabzon"], "yalnizca_tercih_edilen_il": True}


def load_profile() -> dict:
    raw = os.environ.get("PROFIL_YAML")
    if raw and raw.strip():
        return _bildirim_ayari(yaml.safe_load(raw))
    p = ROOT / "profil.yaml"
    if p.exists():
        return _bildirim_ayari(yaml.safe_load(p.read_text(encoding="utf-8")))
    return _bildirim_ayari(yaml.safe_load((ROOT / "profil.example.yaml").read_text(encoding="utf-8")))


def tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()
