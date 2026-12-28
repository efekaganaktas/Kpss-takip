import argparse
import datetime as dt
import re
import time
from zoneinfo import ZoneInfo

from . import telegram, kamu_isci
from .config import load_profile, tr_lower
from .matcher import KURAL_SURUMU, siniflandir
from .models import METIN_SURUMU
from .sources import KAYNAKLAR
from .storage import load_db, save_db, load_durum, save_durum
from .tekrar import ikiz_bul

TR = ZoneInfo("Europe/Istanbul")
GUNLUK_LIMIT = 20
OZET_LIMITI = 25
KAYNAK_ADI = {"ilangov": "ilan.gov.tr", "kariyerkapisi": "Kariyer Kapısı", "osym": "ÖSYM duyuruları",
             "iskur": "İŞKUR", "iskur_esube": "İŞKUR e-Şube", "saglik": "Sağlık Bakanlığı", "kamu_ilan_kesif": "Kamu İlan Takip"}


def suresi_dolmus(i, bugun: dt.date) -> bool:
    try:
        if not i.son_basvuru:
            return False
        tarih = dt.date.fromisoformat(i.son_basvuru)
        return tarih < bugun or (tarih == bugun and bool(i.son_basvuru_saati)
                                and dt.datetime.now(TR).time() >= dt.time.fromisoformat(i.son_basvuru_saati))
    except ValueError:
        return False


def taze(i, bugun: dt.date, gun: int = 60) -> bool:
    """Son başvurusu belli değilse yayın tarihi yakın olanlar 'güncel' sayılır."""
    if i.son_basvuru:
        return not suresi_dolmus(i, bugun)
    try:
        return (bugun - dt.date.fromisoformat(i.yayin_tarihi)).days <= gun
    except ValueError:
        return True


def bildirimlik(i, profil) -> bool:
    if i.kaynak in {"iskur", "iskur_esube"} or i.durum == "uygun_degil" or i.tekrar_of:
        return False
    if not profil.get("yalnizca_tercih_edilen_il"):
        return True
    # Kurum adı/başvuru adresi tek başına görev yerini veya uygunluğu doğrulamaz.
    iller = {tr_lower(x.strip()) for x in re.split(r"[,;/]", i.il or "") if x.strip()}
    hedef = {tr_lower(x) for x in profil.get("il_tercih", [])}
    if "trabzon" in hedef:
        hedef.update(kamu_isci.ILCELER)
    try:
        dt.date.fromisoformat(i.son_basvuru or "")
    except ValueError:
        return False
    return i.durum == "uygun" and bool(iller) and iller <= hedef


def hatirlatmalar(db, bugun: dt.date, profil=None):
    for i in db.values():
        if not bildirimlik(i, profil or {}) or not i.son_basvuru or suresi_dolmus(i, bugun):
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
    aday = tr_lower(" ".join([i.baslik, *i.karsilanan]))
    bilisim = any(k in aday for k in ("bilişim", "programcı", "sistem destekçisi", "bilgisayar işletmeni"))
    return (i.durum != "uygun", not bilisim, not any("⭐" in x for x in i.karsilanan),
            i.son_basvuru or "9999")


def degerlendir(i, profil, db) -> None:
    """Sınıflandırır; Kariyer Kapısı ilanı ilan.gov.tr'de de varsa ikizinin sonucunu kullanır."""
    siniflandir(i, profil)
    i.tekrar_of = ""
    if i.kaynak == "kamu_ilan_kesif" and i.metin:
        ikiz = next((d for d in db.values() if d.kaynak != i.kaynak and d.url == i.url), None)
        if ikiz:
            i.tekrar_of = ikiz.id
            return
    if i.kaynak == "kariyerkapisi" and i.durum != "uygun_degil" and not i.kamu_isci_belgeli:
        ikiz = ikiz_bul(i, db)
        if ikiz and (not i.alt_kadrolar or
                     (ikiz.durum == "uygun" and (ikiz.bildirildi or bildirimlik(ikiz, profil)))):
            i.tekrar_of = ikiz.id
            if ikiz.durum == "uygun_degil":
                i.durum = "uygun_degil"
                i.karsilanan = []
                i.kontrol = []
                i.karsilanmayan = ["ilan.gov.tr'deki aynı ilan elendi: " + (ikiz.karsilanmayan[0] if ikiz.karsilanmayan else "şartlar uymuyor")]
            else:
                i.karsilanan.append("Aynı ilan ilan.gov.tr'de de var, orada ayrıntılı değerlendirildi")
                i.bildirildi = True


def aksam_raporu(db, durum, profil, simdi):
    """Başarılı Telegram teslimi sonrası o günün özeti işaretlenir; yeniden denemeler tekilleşir."""
    bugun = simdi.date().isoformat()
    if simdi.hour < 20 or durum.get("aksam_raporu") == bugun:
        return False
    kaynaklar = durum.get("kaynaklar", {})
    hatali = [KAYNAK_ADI.get(ad, ad) for ad, v in kaynaklar.items() if not v.get("ok")]
    acik = [i for i in db.values() if bildirimlik(i, profil) and not suresi_dolmus(i, simdi.date())]
    yeni = sum(i.telegram_gonderim[:10] == bugun for i in db.values())
    satir = [f"🌙 <b>Trabzon günlük takip · {simdi:%d.%m.%Y}</b>",
             f"✅ Son tarama: {sum(bool(v.get('ok')) for v in kaynaklar.values())}/{len(kaynaklar)} kaynak başarılı.",
             f"📨 Bugün gönderilen yeni ilan: {yeni}", f"📌 Açık ve doğrulanmış uygun ilan: {len(acik)}"]
    bekleyen = sum(not i.bildirildi for i in acik)
    if bekleyen:
        satir.append(f"⚠️ Gönderimi bekleyen uygun ilan: {bekleyen}")
    if hatali:
        satir.append("⚠️ Kontrol edilemeyen: " + telegram._e(", ".join(hatali)) + ". Sonuç eksik olabilir.")
    elif not acik and not yeni:
        satir.append("Bugün uygun yeni ilan bulunmadı.")
    satir.append("İŞKUR doğrudan taranmıyor; kamu işçisi ilanları resmî diğer kaynaklardan kontrol edilir.")
    try:
        telegram.gonder("\n".join(satir))
    except Exception as e:
        print("Akşam özeti gönderilemedi:", type(e).__name__)
        return False
    durum["aksam_raporu"] = bugun
    return True


def calistir() -> None:
    profil = load_profile()
    db = load_db()
    durum = load_durum()
    ilk_calisma = not durum.get("kurulum_tamam")
    if "tohumlanan" not in durum:                       # eski kurulumlarda yalnızca ilan.gov.tr vardı
        durum["tohumlanan"] = ["ilangov"] if durum.get("kurulum_tamam") else []
    simdi = dt.datetime.now(TR)
    bugun = simdi.date()
    onceki = set(db)                                   # bu çalışmadan önce kayıtlı ilanlar
    yeniden = durum.get("kural_surumu") != KURAL_SURUMU
    yeni = 0
    yeni_kaynak_idler: dict[str, list] = {}            # ilk kez taranan kaynak -> eklenen ilan id'leri

    for kaynak in KAYNAKLAR:
        onceki_ok = durum["kaynaklar"].get(kaynak.ad, {}).get("ok", True)
        tohumlu = kaynak.ad in durum["tohumlanan"]
        try:
            ilanlar = kaynak.getir({k for k, v in db.items() if (v.metin or v.alt_kadrolar) and v.metin_surumu >= METIN_SURUMU and not (v.kaynak == "kariyerkapisi" and not v.kamu_isci_belgeli and kamu_isci.isci_ilani(v))})
            durum["kaynaklar"][kaynak.ad] = {"ok": True, "sayi": len(ilanlar)}
        except Exception as e:  # tek kaynak bozulsa diğerleri sürsün
            durum["kaynaklar"][kaynak.ad] = {"ok": False, "hata": str(e)[:300]}
            if onceki_ok and kaynak.ad in {"osym", "ilangov", "kariyerkapisi"}:
                try:
                    telegram.gonder(f"🔧 <b>Kaynak hatası:</b> {kaynak.ad}")
                except Exception as hata:
                    print("Kaynak hata mesajı gönderilemedi:", type(hata).__name__)
            continue
        for i in ilanlar:
            mevcut = db.get(i.id)
            if mevcut is None:
                degerlendir(i, profil, db)
                i.ilk_gorulme = simdi.isoformat(timespec="seconds")
                if ilk_calisma or not tohumlu:
                    i.bildirildi = True                 # ilk taramada mevcut ilanlar sessizce kaydedilir
                db[i.id] = i
                yeni += 1
                if not tohumlu:
                    yeni_kaynak_idler.setdefault(kaynak.ad, []).append(i.id)
            elif ((mevcut.metin_surumu < METIN_SURUMU or (i.kamu_isci_belgeli and (mevcut.metin != i.metin or mevcut.son_basvuru != i.son_basvuru))) and (i.metin or i.alt_kadrolar)):   # eski kayıt: güncel metinle zenginleştir
                for alan in ("metin", "metin_surumu", "ozet", "son_basvuru", "basvuru_kanali", "basvuru_url", "alt_kadrolar", "il",
                             "resmi_kadro", "kadro_kodu", "nitelik_kodlari", "kpss_yontemi", "son_basvuru_saati", "kamu_isci_belgeli", "kontenjan", "notlar"):
                    setattr(mevcut, alan, getattr(i, alan))
                yeniden = True
        if not tohumlu:
            durum["tohumlanan"].append(kaynak.ad)

    herhangi_ok = any(v.get("ok") for v in durum["kaynaklar"].values())

    if yeniden and herhangi_ok:                        # kurallar/metin değişti: hepsini sessizce yeniden değerlendir
        for i in sorted(db.values(), key=lambda ilan: ilan.kaynak == "kariyerkapisi"):
            if i.id in onceki:
                degerlendir(i, profil, db)

    if ilk_calisma and not herhangi_ok:
        pass  # hiçbir kaynak çalışmadı; sonraki çalışmada tekrar dene
    elif ilk_calisma:
        telegram.gonder(f"✅ Sistem kuruldu. {len(db)} mevcut ilan kaydedildi (bildirim gönderilmedi). "
                        "Bundan sonra yeni ilanlar gelince haber vereceğim.")
    else:
        # Kural sürümü geçmiş kayıtları yeniden değerlendirir, ama geçmişi tekrar göndermeyiz.
        # ilk kez taranan yeni kaynaklar: tek özet mesajı
        for ad, idler in yeni_kaynak_idler.items():
            if ad in {"iskur", "iskur_esube", "saglik", "kamu_ilan_kesif"}:
                # İlk tarama geçmişi depolar, toplu Telegram mesajı göndermez.
                continue
            liste = sorted([db[k] for k in idler if bildirimlik(db[k], profil)
                            and taze(db[k], bugun)], key=siralama)
            baslik = (f"🆕 <b>Yeni kaynak eklendi: {KAYNAK_ADI.get(ad, ad)}.</b> Şu an güncel ve ilgili görünen "
                      f"{len(liste)} kayıt" + (f" (ilk {OZET_LIMITI})" if len(liste) > OZET_LIMITI else "") + ":")
            if liste:
                for m in telegram.ozet_mesajlari(liste[:OZET_LIMITI], baslik):
                    telegram.gonder(m)
                    baslik = ""
            else:
                telegram.gonder(f"🆕 Yeni kaynak eklendi: {KAYNAK_ADI.get(ad, ad)}. Şu an ilgili görünen kayıt yok, "
                                "yeni çıkanları bildireceğim.")

        bekleyen = [i for i in db.values() if bildirimlik(i, profil) and not i.bildirildi]
        for i in sorted(bekleyen, key=siralama)[:GUNLUK_LIMIT]:
            if suresi_dolmus(i, bugun):
                i.bildirildi = True
                continue
            try:
                metin, butonlar = telegram.ilan_mesaji(i, profil=profil)
                i.telegram_mesaj_id = telegram.gonder(metin, butonlar)
                i.telegram_gonderim = simdi.isoformat(timespec="seconds")
                i.bildirildi = True
                time.sleep(0.6)
            except Exception as e:
                print("Gönderilemedi, sonraki çalışmada denenecek:", type(e).__name__)
                break
        for i, baslik, bayrak in list(hatirlatmalar(db, bugun, profil)):
            metin, butonlar = telegram.ilan_mesaji(i, baslik, profil=profil)
            try:
                telegram.gonder(metin, butonlar)
                setattr(i, bayrak, True)
            except Exception as e:
                print("Hatırlatma gönderilemedi:", type(e).__name__)

    if herhangi_ok:
        durum["kurulum_tamam"] = True
        durum["kural_surumu"] = KURAL_SURUMU
    durum["son_calisma"] = simdi.isoformat(timespec="seconds")
    save_db(db)
    aksam_raporu(db, durum, profil, simdi)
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
