"""Eşleştirici: önce unvan/kategori ilgisi, sonra sartlar.analiz ile şart kontrolü."""
import re

from . import sartlar, kamu_isci
from .config import tr_lower

KURAL_SURUMU = 7   # kurallar değişince artır: tüm kayıtlı ilanlar sessizce yeniden değerlendirilir

VARSAYILAN_HARIC = ["şoför", "danışmanlık hizmet", "uzman erbaş", "uzman çavuş", "sınav duyurusu", "iptal ilanı", "düzeltme ilanı"]
VARSAYILAN_KATEGORILER = ["mahalli idareler", "ilk defa atanacak", "bilişim personeli",
                          "sözleşmeli personel", "kpss b"]


KK_HARIC = ["uzman yardımcı", "müfettiş", "uzman personel", "alan uzmanı", "uzmanı alım", "pilot", "yurt dışı",
            "yurtdışı", "sözlü sınav", "sınav sonuç", "mülakat", "giriş sınavı", "yarışma sınav", "proje bazlı"]
OSYM_ILGILI = re.compile(r"kpss|kamu personel|sözleşmeli bilişim|bilişim personeli|zabıt kâtib|zabıt katib|memur|kadro")
OSYM_EYLEM = re.compile(r"tercih|kılavuz|başvuru|kadro|pozisyon|yerleştirme|ilan|duyuru")
OSYM_ELE = re.compile(r"e-?kpss|dhbt|din hizmetleri alan bilgisi|sonuç|cevap|soru kitapçığı|sıralama|dilekçe|ücret|branş|ortaöğretim|yükseköğretim programları|ales|yds|tus|dus|yks|kaymakam")


def _osym(ilan, profil: dict) -> None:
    t = tr_lower(ilan.baslik)
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], [], []
    lisans_basvurusu = "kpss" in t and "başvuru" in t and "lisans" in t and not re.search(r"ön\s?lisans|önlisans", t)
    if OSYM_ILGILI.search(t) and OSYM_EYLEM.search(t) and not OSYM_ELE.search(t) and not lisans_basvurusu:
        ilan.durum = "kontrol"
        ilan.karsilanan = ["ÖSYM KPSS / kamu personel duyurusu"]
        ilan.kontrol = ["Duyuruyu aç: tercih kılavuzundaki kadroları kendi puanın, bölümün ve şartlarınla kıyasla"]
    else:
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["ÖSYM duyurusu, KPSS/kamu personel alımıyla ilgili görünmüyor"]


def _kariyer_kapisi(ilan, profil: dict) -> None:
    baslik_kat = tr_lower(f"{ilan.baslik} {ilan.kategori}")
    # "KURUM ADI - İLAN BAŞLIĞI": eleme yalnızca ilan kısmına bakar ('Hakimler ve Savcılar Kurulu' 'hakim' sayılmasın)
    ilan_kismi = tr_lower(ilan.baslik.split(" - ", 1)[1] if " - " in ilan.baslik else ilan.baslik)
    ilan_kismi = f"{ilan_kismi} {tr_lower(ilan.kategori)}"
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], [], []
    if "a grubu memur" in tr_lower(ilan.kategori):
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["A Grubu memur kadrosu (lisans ve üzeri gerekir)"]
        return
    for k in KK_HARIC + list(profil.get("haric_anahtar_kelimeler", [])) + VARSAYILAN_HARIC:
        if tr_lower(k) in ilan_kismi:
            ilan.durum = "uygun_degil"
            ilan.karsilanmayan = [f"Unvan ilgi alanı dışı ({k})"]
            return
    unvanlar = [tr_lower(x) for x in profil.get("unvan_anahtar_kelimeler", [])]
    eslesen = next((k for k in unvanlar if k in baslik_kat), None)
    if not eslesen and "b grubu memur" in baslik_kat:
        eslesen = "b grubu memur"
    if not eslesen:
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["Unvan/kategori ilgi alanınla eşleşmiyor"]
        return
    if ilan.alt_kadrolar:
        hedef = {tr_lower(x) for x in profil.get("il_tercih", [])}
        adaylar = []
        for unvan, metin, iller in ilan.alt_kadrolar:
            sonuc = sartlar.analiz(metin, profil)
            yer = [il for il in iller if tr_lower(il) in hedef]
            if len(metin) >= 25000:
                sonuc["kontrol"].append("Kadro metni kesilmiş olabilir")
            if sonuc["pozitif"] and not sonuc["kontrol"] and not sonuc["karsilanmayan"] and (
                    yer or not profil.get("yalnizca_tercih_edilen_il")):
                ilan.il = ", ".join(yer or iller)
                ilan.durum = "uygun"
                ilan.karsilanan = [f"Uygun kadro: {unvan}"] + sonuc["karsilanan"]
                return
            adaylar.append(sonuc)
        if all(x["karsilanmayan"] for x in adaylar):
            ilan.durum = "uygun_degil"
            ilan.karsilanmayan = list(dict.fromkeys(k for x in adaylar for k in x["karsilanmayan"]))[:5]
            return
        ilan.durum = "kontrol"
        ilan.kontrol = ["Trabzon’da şartları doğrulanan kadro bulunmadı"]
        return
    ilan.durum = "kontrol"
    ilan.karsilanan = [f"İlgi alanı: {eslesen}"]
    if "bilişim" in baslik_kat:
        ilan.karsilanan.append("Bilişim personeli ilanı (bölümünle ilgili olabilir)")
    ilan.kontrol = ["İlanın ayrıntılı şartları kaynaktan alınamadı"]


def _osym_kadro(ilan, profil):
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], [], []
    kodlar = {str(k) for k in ilan.nitelik_kodlari}
    diploma = {k for k in kodlar if k.startswith("3")}
    kabul = {"3001"}
    if tr_lower(str(profil.get("bolum", ""))) == "bilgisayar programcılığı":
        kabul.add("3249")
    tur = str((profil.get("kpss") or {}).get("tur", "")).upper()
    if tur != "P93" or (diploma and not diploma & kabul):
        ilan.durum = "uygun_degil"
        ilan.karsilanmayan = ["Ön lisans KPSS türü veya diploma kodu uyuşmuyor"]
        return
    if not diploma or kodlar - diploma:
        ilan.durum = "kontrol"
        ilan.kontrol = ["Doğrulanmamış özel nitelik kodları: " + ", ".join(sorted(kodlar - diploma))]
        return
    ilan.durum = "uygun"
    ilan.karsilanan = [f"Uygun kadro: {ilan.resmi_kadro} ({ilan.kadro_kodu})", "ÖSYM öğrenim kodu eşleşiyor"]


def siniflandir(ilan, profil: dict) -> None:
    if kamu_isci.isci_ilani(ilan) and ilan.kaynak in {"ilangov", "saglik", "kamu_ilan_kesif", "kariyerkapisi"}:
        if ilan.kamu_isci_belgeli or kamu_isci.kpss_yok(ilan.metin):
            return kamu_isci.isci_degerlendir(ilan, profil)
    if ilan.kaynak == "osym" and ilan.kadro_kodu:
        return _osym_kadro(ilan, profil)
    if ilan.kaynak == "osym":
        return _osym(ilan, profil)
    if ilan.kaynak == "kariyerkapisi":
        return _kariyer_kapisi(ilan, profil)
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
    sonuc = sartlar.analiz(metin, profil, genel_baslik, puan_yok=ilan.kpss_yontemi == "aranmiyor")
    ilan.karsilanan = [f"İlgi alanı: {eslesen}"] + sonuc["karsilanan"]
    ilan.kontrol = list(sonuc["kontrol"])
    ilan.karsilanmayan = sonuc["karsilanmayan"]
    if ilan.kaynak in {"iskur", "iskur_esube", "saglik", "kamu_ilan_kesif"} and not ilan.son_basvuru:
        ilan.kontrol.append("Başvurunun açık olduğu doğrulanmadı")
    if not ilan.metin:
        ilan.kontrol.append("İlan metni tam alınamadı, linkten oku")
    elif len(ilan.metin) >= 25000:
        ilan.kontrol.append("İlan metni uzunluk sınırında kesilmiş olabilir; kalan şartları ilandan doğrula")

    for il in profil.get("il_tercih", []):
        if tr_lower(il) in tr_lower(f"{ilan.il} {ilan.kurum}"):
            ilan.karsilanan.append(f"Tercih ettiğin il: {il} ⭐")

    if ilan.karsilanmayan:
        ilan.durum = "uygun_degil"
    elif ilan.kontrol or not sonuc["pozitif"]:
        ilan.durum = "kontrol"
    else:
        ilan.durum = "uygun"
