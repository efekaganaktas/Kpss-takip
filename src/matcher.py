"""Aşama 1 eşleştirici: sadece unvan anahtar kelimeleri.
Aşama 3'te yaş/puan/askerlik/bölüm şartı ayrıştırması buraya eklenecek."""
from .config import tr_lower


def siniflandir(ilan, profil: dict) -> None:
    metin = tr_lower(f"{ilan.baslik} {ilan.ozet}")
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], [], []

    for k in profil.get("haric_anahtar_kelimeler", []):
        if tr_lower(k) in metin:
            ilan.durum = "uygun_degil"
            ilan.karsilanmayan = [f"Unvan ilgi alanı dışı ({k})"]
            return

    eslesen = [k for k in profil.get("unvan_anahtar_kelimeler", []) if tr_lower(k) in metin]
    if not eslesen:
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["Unvan ilgi alanınla eşleşmiyor"]
        return

    ilan.durum = "kontrol"
    ilan.karsilanan = [f"Unvan eşleşti ({eslesen[0]})"]
    ilan.kontrol = ["Yaş, puan, askerlik, bölüm şartlarını ilandan oku (otomatik kontrol Aşama 3'te)"]
    for il in profil.get("il_tercih", []):
        if tr_lower(il) in tr_lower(f"{ilan.il} {ilan.kurum} {ilan.baslik}"):
            ilan.karsilanan.append(f"Tercih ettiğin il: {il} ⭐")
