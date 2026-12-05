import argparse
import datetime as dt
import time
from zoneinfo import ZoneInfo

from . import telegram
from .config import load_profile
from .matcher import siniflandir
from .sources import KAYNAKLAR
from .storage import load_db, save_db, load_durum, save_durum

TR = ZoneInfo("Europe/Istanbul")
GUNLUK_LIMIT = 20


def hatirlatmalar(db, bugun: dt.date):
    for i in db.values():
        if i.durum == "uygun_degil" or not i.son_basvuru:
            continue
        try:
            kalan = (dt.date.fromisoformat(i.son_basvuru) - bugun).days
        except ValueError:
            continue
        if 1 < kalan <= 3 and not i.hatirlatma_3:
            yield i, f"⏰ Son 3 gün ({kalan} gün kaldı)", "hatirlatma_3"
        elif 0 <= kalan <= 1 and not i.hatirlatma_1:
            yield i, "🚨 Son gün yaklaşıyor", "hatirlatma_1"


def calistir() -> None:
    profil = load_profile()
    db = load_db()
    durum = load_durum()
    ilk_calisma = not durum.get("kurulum_tamam")
    simdi = dt.datetime.now(TR)
    yeni = 0

    for kaynak in KAYNAKLAR:
        onceki_ok = durum["kaynaklar"].get(kaynak.ad, {}).get("ok", True)
        try:
            ilanlar = kaynak.getir(set(db))
            durum["kaynaklar"][kaynak.ad] = {"ok": True, "sayi": len(ilanlar)}
        except Exception as e:  # tek kaynak bozulsa diğerleri sürsün
            durum["kaynaklar"][kaynak.ad] = {"ok": False, "hata": str(e)[:300]}
            if onceki_ok:
                telegram.gonder(f"🔧 <b>Kaynak hatası:</b> {kaynak.ad}\n{telegram._e(str(e)[:300])}")
            continue
        for i in ilanlar:
            if i.id in db:
                continue
            siniflandir(i, profil)
            i.ilk_gorulme = simdi.isoformat(timespec="seconds")
            i.bildirildi = ilk_calisma  # ilk çalışmada mevcut ilanlar sessizce kaydedilir
            db[i.id] = i
            yeni += 1

    herhangi_ok = any(v.get("ok") for v in durum["kaynaklar"].values())
    if ilk_calisma and not herhangi_ok:
        pass  # hiçbir kaynak çalışmadı: kurulum mesajı gönderme, sonraki çalışmada tekrar dene
    elif ilk_calisma:
        telegram.gonder(f"✅ Sistem kuruldu. {len(db)} mevcut ilan kaydedildi (bildirim gönderilmedi). "
                        "Bundan sonra yeni ilanlar gelince haber vereceğim.")
    else:
        bekleyen = [i for i in db.values() if i.durum != "uygun_degil" and not i.bildirildi]
        for i in bekleyen[:GUNLUK_LIMIT]:
            try:
                metin, butonlar = telegram.ilan_mesaji(i)
                telegram.gonder(metin, butonlar)
                i.bildirildi = True
                time.sleep(0.6)
            except Exception as e:
                print("Gönderilemedi, sonraki çalışmada denenecek:", e)
                break
        for i, baslik, bayrak in list(hatirlatmalar(db, simdi.date())):
            metin, butonlar = telegram.ilan_mesaji(i, baslik)
            telegram.gonder(metin, butonlar)
            setattr(i, bayrak, True)

    if any(v.get("ok") for v in durum["kaynaklar"].values()):
        durum["kurulum_tamam"] = True
    durum["son_calisma"] = simdi.isoformat(timespec="seconds")
    save_db(db)
    save_durum(durum)
    print(f"Bitti. Yeni kayıt: {yeni}, toplam: {len(db)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-telegram", action="store_true")
    a = ap.parse_args()
    if a.test_telegram:
        telegram.gonder("👋 Telegram bağlantısı çalışıyor. KPSS takip sistemi hazır.")
    else:
        calistir()
