"""KPSS'siz kamu işçisi ilanlarında yalnızca resmî, yer ve şartı ayrılmış kadrolar."""
import re
from . import sartlar
from .config import tr_lower

ISCI = re.compile(r"\b(?:sürekli|daimi|geçici|kamu)\s+işçi\w*\b|\b4\s*/\s*d\b")
KPSS_YOK = re.compile(r"\bkpss\s*(?:puan(?:ı)?\s*)?(?:şartı\s*)?(?:aranma(?:z|maktadır)|aranmıyor|istenmi(?:yor|r)|yoktur)")
KURA = re.compile(r"sınava tabi tutulmaksızın.{0,110}noter kurası|doğrudan noter kurası")
ILCELER = ("akçaabat", "araklı", "arsin", "beşikdüzü", "çarşıbaşı", "çaykara", "dernekpazarı", "düzköy", "hayrat", "köprübaşı", "maçka", "of", "ortahisar", "sürmene", "şalpazarı", "tonya", "vakfıkebir", "yomra")


def kpss_yok(metin):
    t = tr_lower(" ".join(metin.split()))
    if sartlar._isaretler(t) or sartlar._taban_genel(t) is not None:
        return False
    return bool(KPSS_YOK.search(t) or ("kpss" not in t and KURA.search(t)))


def isci_ilani(ilan):
    return bool(ISCI.search(tr_lower(f"{ilan.baslik} {ilan.kategori}")))


def yer_dogrula(metin):
    t = tr_lower(" ".join(metin.split()))
    # Yalnız ilan metninde ASIL çalışma yeri; kurumun merkez adresi değil.
    yer = "|".join(re.escape(x) for x in ("trabzon", *ILCELER))
    m = re.search(rf"(?:çalışma yeri|görev yeri|istihdam yeri|işin yapılacağı yer)\s*[:\-]?\s*(?:{yer})\b", t)
    # Aynı alanda birden fazla il/alternatif yer verilmişse doğrudan uygun sayma.
    return bool(m and not re.match(r"\s*(?:ve\s|veya\s|/|,|;)", t[m.end():]))


def isci_degerlendir(ilan, profil):
    """Kadroya özgü koşulları değerlendir; belirsiz olanı uygun sayma."""
    t = tr_lower(" ".join(ilan.metin.split()))
    ad = tr_lower(ilan.resmi_kadro or ilan.baslik)
    ilan.karsilanan, ilan.kontrol, ilan.karsilanmayan = [], [], []
    if not ilan.metin or not kpss_yok(ilan.metin):
        ilan.kontrol = ["KPSS'siz alım usulü resmî metinden doğrulanmadı"]
    elif not ilan.kamu_isci_belgeli and not yer_dogrula(ilan.metin):
        ilan.kontrol = ["Trabzon'daki çalışma yeri doğrulanmadı"]
    elif not ilan.son_basvuru or len(ilan.metin) >= 25000:
        ilan.kontrol = ["Tam şartlar veya açık başvuru tarihi doğrulanmadı"]
    else:
        ilan.kpss_yontemi = "aranmiyor"
        if not ilan.kamu_isci_belgeli and yer_dogrula(ilan.metin):
            ilan.il = "Trabzon"
        # Kamu işçisinde minimum ilkokul/lise şartı bir bölüm listesi değildir.
        sonuc = sartlar.analiz(ilan.metin, profil, puan_yok=True)
        r = list(sonuc["karsilanmayan"])
        c = list(sonuc["kontrol"])
        k = list(sonuc["karsilanan"])
        alt_ogrenim = re.search(r"en az\s+(?:(?:beş|5|sekiz|8)\s+yıllık\s+)?(?:ilkokul|ilköğretim|ortaokul|ortaöğretim|lise)\b", t)
        onlisans = str(profil.get("ogrenim", "")).lower() in {"onlisans", "önlisans", "ön lisans"}
        # YHGM'de satır kimliği doğrulandı: diğer meslek grubunun özel şartı bu satıra aktarılmaz.
        if ilan.kaynak == "saglik" and ilan.kamu_isci_belgeli and "klinik destek elemanı" in ad:
            r.append("Sağlık hizmetleri alanında belirli ortaöğretim diploması isteniyor")
        if "güvenlik görevlisi" in ad and not profil.get("sertifikalar"):
            r.append("Geçerli özel güvenlik kimlik kartı zorunlu")
        if alt_ogrenim and onlisans and not re.search(r"(?:en fazla|yalnızca|sadece)\s+(?:lise|ortaöğretim)|(?:alanı|dalı|bölümü)\s*[-:]", t):
            c = [x for x in c if x != "Bölüm şartı okunamadı"]
            k.append("Asgari öğrenim koşulunu karşılıyor")
        elif not sonuc["pozitif"] and not r and not c:
            c.append("Öğrenim şartı doğrulanmadı")
        # Bilinmeyen mesleki şartlar, özellikle ehliyet/sertifika/tecrübe, sessizce geçilmez.
        if not (ilan.kaynak == "saglik" and ilan.kamu_isci_belgeli) and re.search(r"(?:sertifika|mesleki yeterlilik|ustalık|kalfalık|ehliyet|deneyim|tecrübe|ikamet)\b", t) and not r:
            c.append("Mesleki veya ikamet şartını ayrıca doğrula")
        if not ilan.kamu_isci_belgeli and re.search(r"kadro(?:lar|ları)|meslek(?:ler|leri)|pozisyon(?:lar|ları)", t) and not ilan.resmi_kadro:
            c.append("İlan birden fazla kadro içerebilir")
        if ilan.kaynak == "saglik" and ilan.kamu_isci_belgeli and not ("temizlik görevlisi" in ad and alt_ogrenim) and not r:
            c.append("Bu mesleğin öğrenim/özel şartları doğrulanmadı")
        if int(profil.get("yas", 0) or 0) == 0 and re.search(r"\d{2}\s*yaş", t):
            c.append("Yaş şartı doğrulanmadı")
        ilan.karsilanan = list(dict.fromkeys(([f"Uygun kadro: {ilan.resmi_kadro}"] if ilan.resmi_kadro and not r and not c else []) + k))
        ilan.kontrol = list(dict.fromkeys(c))
        ilan.karsilanmayan = list(dict.fromkeys(r))
    ilan.durum = "uygun_degil" if ilan.karsilanmayan else ("kontrol" if ilan.kontrol else "uygun")
