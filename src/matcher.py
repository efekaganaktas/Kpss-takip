"""Eşleştirici: önce unvan/kategori ilgisi, sonra sartlar.analiz ile şart kontrolü."""
import re

from . import sartlar
from .config import tr_lower

KURAL_SURUMU = 3   # kurallar değişince artır: tüm kayıtlı ilanlar sessizce yeniden değerlendirilir

VARSAYILAN_HARIC = ["danışmanlık hizmet", "uzman erbaş", "uzman çavuş", "sınav duyurusu", "iptal ilanı", "düzeltme ilanı"]
VARSAYILAN_KATEGORILER = ["mahalli idareler", "ilk defa atanacak", "bilişim personeli",
                          "sözleşmeli personel", "kpss b"]


def siniflandir(ilan, profil: dict) -> None:
    baslik_kat = tr_lower(f"{ilan.baslik} {ilan.kategori}")
    metin = ilan.metin or ilan.ozet
    tum = tr_lower(f"{baslik_kat} {metin}")
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], [], []

    # 1) eleme: sadece başlık + kategori (uzun metinde tesadüfen geçen kelime ilanı elememeli)
    for k in list(profil.get("haric_anahtar_kelimeler", [])) + VARSAYILAN_HARIC:
        if tr_lower(k) in baslik_kat:
            ilan.durum = "uygun_degil"
            ilan.karsilanmayan = [f"Unvan ilgi alanı dışı ({k})"]
            return

    # 2) ilgi: başlık/kategori anahtar kelimesi, ilgili kategori veya bölümün adı
    unvanlar = [tr_lower(x) for x in profil.get("unvan_anahtar_kelimeler", [])]
    kategoriler = [tr_lower(x) for x in profil.get("kategori_anahtar_kelimeler", VARSAYILAN_KATEGORILER)]
    eslesen = next((k for k in unvanlar if k in baslik_kat), None) \
        or next((k for k in kategoriler if k in tr_lower(ilan.kategori)), None)
    if not eslesen and "bilgisayar programcılığı" in tum:
        eslesen = "bilgisayar programcılığı"
    if not eslesen:
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["Unvan/kategori ilgi alanınla eşleşmiyor"]
        return

    # 3) şart analizi
    # başlıkta belirli bir unvan yoksa ('... Sözleşmeli Personel Alım İlanı') ilan çok pozisyonlu olabilir
    genel_baslik = bool(re.search(r"sözleşmeli personel|personel alım|personel ilan", tr_lower(ilan.baslik))) and not \
        re.search(r"bilişim|tekniker|restorat|zabıta|memur|işletmen|programcı|teknisyen", tr_lower(ilan.baslik))
    sonuc = sartlar.analiz(metin, profil, genel_baslik)
    ilan.karsilanan = [f"İlgi alanı: {eslesen}"] + sonuc["karsilanan"]
    ilan.kontrol = list(sonuc["kontrol"])
    ilan.karsilanmayan = sonuc["karsilanmayan"]
    if not ilan.metin:
        ilan.kontrol.append("İlan metni tam alınamadı, linkten oku")

    for il in profil.get("il_tercih", []):
        if tr_lower(il) in tr_lower(f"{ilan.il} {ilan.kurum}"):
            ilan.karsilanan.append(f"Tercih ettiğin il: {il} ⭐")

    if ilan.karsilanmayan:
        ilan.durum = "uygun_degil"
    elif ilan.kontrol or not sonuc["pozitif"]:
        ilan.durum = "kontrol"
    else:
        ilan.durum = "uygun"
