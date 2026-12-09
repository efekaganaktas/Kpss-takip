import argparse
import datetime as dt
import time
from zoneinfo import ZoneInfo

from . import telegram
from .config import load_profile
from .models import METIN_SURUMU
from .matcher import KURAL_SURUMU, siniflandir
from .sources import KAYNAKLAR
from .storage import load_db, save_db, load_durum, save_durum

TR = ZoneInfo("Europe/Istanbul")
GUNLUK_LIMIT = 20
OZET_LIMITI = 25


def suresi_dolmus(i, bugun: dt.date) -> bool:
    try:
        return bool(i.son_basvuru) and dt.date.fromisoformat(i.son_basvuru) < bugun
    except ValueError:
        return False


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


def siralama(i):
    return (i.durum != "uygun", not any("⭐" in x for x in i.karsilanan), i.son_basvuru or "9999")


def calistir() -> None:
    profil = load_profile()
    db = load_db()
    durum = load_durum()
    ilk_calisma = not durum.get("kurulum_tamam")
    simdi = dt.datetime.now(TR)
    bugun = simdi.date()
    onceki = set(db)                                   # bu çalışmadan önce kayıtlı ilanlar
    yeniden = durum.get("kural_surumu") != KURAL_SURUMU
    yeni = 0

    for kaynak in KAYNAKLAR:
        onceki_ok = durum["kaynaklar"].get(kaynak.ad, {}).get("ok", True)
        try:
            ilanlar = kaynak.getir({k for k, v in db.items() if v.metin and v.metin_surumu >= METIN_SURUMU})
            durum["kaynaklar"][kaynak.ad] = {"ok": True, "sayi": len(ilanlar)}
        except Exception as e:  # tek kaynak bozulsa diğerleri sürsün
            durum["kaynaklar"][kaynak.ad] = {"ok": False, "hata": str(e)[:300]}
            if onceki_ok:
                telegram.gonder(f"🔧 <b>Kaynak hatası:</b> {kaynak.ad}\n{telegram._e(str(e)[:300])}")
            continue
        for i in ilanlar:
            mevcut = db.get(i.id)
            if mevcut is None:
                siniflandir(i, profil)
                i.ilk_gorulme = simdi.isoformat(timespec="seconds")
                i.bildirildi = ilk_calisma
                db[i.id] = i
                yeni += 1
            elif mevcut.metin_surumu < METIN_SURUMU and i.metin:   # eski kayıt: güncel metinle zenginleştir
                for alan in ("metin", "metin_surumu", "ozet", "son_basvuru", "basvuru_kanali", "basvuru_url"):
                    setattr(mevcut, alan, getattr(i, alan))
                yeniden = True

    herhangi_ok = any(v.get("ok") for v in durum["kaynaklar"].values())

    if yeniden and herhangi_ok:                        # kurallar/metin değişti: hepsini sessizce yeniden değerlendir
        for i in db.values():
            if i.id in onceki:
                siniflandir(i, profil)

    if ilk_calisma and not herhangi_ok:
        pass  # hiçbir kaynak çalışmadı; sonraki çalışmada tekrar dene
    elif ilk_calisma:
        telegram.gonder(f"✅ Sistem kuruldu. {len(db)} mevcut ilan kaydedildi (bildirim gönderilmedi). "
                        "Bundan sonra yeni ilanlar gelince haber vereceğim.")
    else:
        if yeniden and herhangi_ok:                    # tek seferlik: şu an açık ve uygun görünenler
            acik = sorted([i for i in db.values() if i.id in onceki and i.durum != "uygun_degil"
                           and not suresi_dolmus(i, bugun)], key=siralama)
            baslik = (f"🔄 <b>Şart kontrolü devreye girdi.</b> Şu an açık ve sana uygun görünen "
                      f"{len(acik)} ilan" + (f" (ilk {OZET_LIMITI} gösteriliyor)" if len(acik) > OZET_LIMITI else "") + ":")
            if acik:
                for m in telegram.ozet_mesajlari(acik[:OZET_LIMITI], baslik):
                    telegram.gonder(m)
                    baslik = ""
            else:
                telegram.gonder("🔄 Şart kontrolü devreye girdi. Şu an açık ve uygun görünen ilan yok.")
            for i in db.values():
                if i.id in onceki:
                    i.bildirildi = True                # eski ilanlar tek tek tekrar gelmesin

        bekleyen = [i for i in db.values() if i.durum != "uygun_degil" and not i.bildirildi]
        for i in sorted(bekleyen, key=siralama)[:GUNLUK_LIMIT]:
            if suresi_dolmus(i, bugun):
                i.bildirildi = True
                continue
            try:
                metin, butonlar = telegram.ilan_mesaji(i)
                telegram.gonder(metin, butonlar)
                i.bildirildi = True
                time.sleep(0.6)
            except Exception as e:
                print("Gönderilemedi, sonraki çalışmada denenecek:", e)
                break
        for i, baslik, bayrak in list(hatirlatmalar(db, bugun)):
            metin, butonlar = telegram.ilan_mesaji(i, baslik)
            telegram.gonder(metin, butonlar)
            setattr(i, bayrak, True)

    if herhangi_ok:
        durum["kurulum_tamam"] = True
        durum["kural_surumu"] = KURAL_SURUMU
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
