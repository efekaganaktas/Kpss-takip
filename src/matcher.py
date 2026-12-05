"""Aşama 2 eşleştirici: unvan/kategori anahtar kelimeleri + metinden ipuçları.
Aşama 3'te yaş/puan/askerlik/bölüm şartı ayrıştırması eklenecek."""
from .config import tr_lower

IPUCLARI = [
    ("bilgisayar programcılığı", "İlanda 'bilgisayar programcılığı' geçiyor"),
    ("ön lisans", "İlanda 'ön lisans' şartı geçiyor"),
    ("önlisans", "İlanda 'önlisans' şartı geçiyor"),
    ("kpss", "İlanda KPSS şartı geçiyor"),
    ("bilişim", "İlanda 'bilişim' geçiyor"),
]


def siniflandir(ilan, profil: dict) -> None:
    baslik_kat = tr_lower(f"{ilan.baslik} {ilan.kategori}")
    tum = tr_lower(f"{ilan.baslik} {ilan.kategori} {ilan.ozet}")
    onceki_kontrol = [k for k in ilan.kontrol if "detayı alınamadı" in k]
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], list(onceki_kontrol), []

    # eleme sadece başlık + kategoriye bakar (uzun ilan metninde bir 'mühendis' geçmesi ilanı elememeli)
    for k in profil.get("haric_anahtar_kelimeler", []):
        if tr_lower(k) in baslik_kat:
            ilan.durum = "uygun_degil"
            ilan.karsilanmayan = [f"Unvan ilgi alanı dışı ({k})"]
            return

    eslesen = [k for k in profil.get("unvan_anahtar_kelimeler", []) if tr_lower(k) in tum]
    if not eslesen:
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["Unvan ilgi alanınla eşleşmiyor"]
        return

    ilan.durum = "kontrol"
    ilan.karsilanan = [f"Unvan eşleşti ({eslesen[0]})"]
    for anahtar, mesaj in IPUCLARI:
        if anahtar in tum:
            ilan.karsilanan.append(mesaj)
    ilan.kontrol.append("Yaş, puan, askerlik, bölüm şartlarını ilandan oku (otomatik kontrol Aşama 3'te)")
    for il in profil.get("il_tercih", []):
        if tr_lower(il) in tr_lower(f"{ilan.il} {ilan.kurum}"):
            ilan.karsilanan.append(f"Tercih ettiğin il: {il} ⭐")
