import os
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)


def load_profile() -> dict:
    raw = os.environ.get("PROFIL_YAML")
    if raw and raw.strip():
        return yaml.safe_load(raw)
    p = ROOT / "profil.yaml"
    if p.exists():
        return yaml.safe_load(p.read_text(encoding="utf-8"))
    return yaml.safe_load((ROOT / "profil.example.yaml").read_text(encoding="utf-8"))


def tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()
