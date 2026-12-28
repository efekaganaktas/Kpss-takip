"""YHGM'nin il, meslek, kontenjan ve koşulları olan resmî PDF tablosu."""
import re
from ..config import tr_lower
from ..models import Ilan, make_id, METIN_SURUMU
from ..kamu_isci import kpss_yok
from ..sartlar import _tarihler
from .base import KaynakHatasi

SATIR = re.compile(r"^[ \t]*(\d{1,4})[ \t]+([^\n]+?) {2,}SÜREKLİ İŞÇİ {2,}([^\n]+?) {2,}(\d{1,5})(?= {2,}|$)", re.M)


def trabzon_satirlari(tablo):
    """Sadece tek bir kadroya ait, boş satırla ayrılan blokları al. İl başka sütundan okunmaz."""
    if "ÇALIŞTIRILACAĞI İLİ" not in tablo or "MESLEK ADI" not in tablo or "ÖZEL ŞARTLAR" not in tablo:
        raise KaynakHatasi("Sağlık işçi tablosu başlıkları doğrulanamadı")
    if not SATIR.search(tablo):
        raise KaynakHatasi("Sağlık işçi tablosunda kadro satırı okunamadı")
    bulunan = 0
    for sayfa in tablo.split("\f"):
        for blok in re.split(r"\n[ \t]*\n", sayfa):
            satirlar = list(SATIR.finditer(blok))
            if len(satirlar) != 1:
                if any(re.match(r"TRABZON(?:\s|$)", m[2]) for m in satirlar):
                    raise KaynakHatasi("Trabzon kadro satırları birbirinden ayrılamadı")
                continue
            m = satirlar[0]
            if not re.fullmatch(r"TRABZON(?:\s+SOSYALLEŞTİRME BÖLGESİ)?", m[2].strip()):
                continue
            adet = int(m[4]); meslek = m[3].strip()
            if adet <= 0 or not meslek:
                continue
            bulunan += 1
            yield m[1], meslek, adet, blok
    if "TRABZON" in tablo and not bulunan:
        raise KaynakHatasi("Trabzon satırı tam doğrulanamadı")


def isci_kadrolari(url, yayin, kapak, tablo, sartlar):
    """Kura usulü, il düzeyinde istihdam, başvuru aralığı ve resmî şart belgeleri birlikte gerekir."""
    metin = " ".join(sartlar.split())
    t = tr_lower(metin)
    if not kpss_yok(metin) or "işkur" not in t or "il düzeyinde" not in t:
        raise KaynakHatasi("Sağlık işçi alımındaki kura/il yöntemi doğrulanamadı")
    kapak = " ".join(kapak.split())
    aralik = re.search(r"(\d{1,2}[./]\d{1,2}[./]20\d{2})\s*[–—-]\s*(\d{1,2}[./]\d{1,2}[./]20\d{2})", kapak)
    if not aralik:
        raise KaynakHatasi("Sağlık işçi başvuru aralığı okunamadı")
    tarihler = _tarihler(aralik.group(0))
    if len(tarihler) != 2 or tarihler[1] < tarihler[0]:
        raise KaynakHatasi("Sağlık işçi başvuru aralığı geçersiz")
    ortak = re.search(r"BAŞVURU ŞARTLARI\s+(.*?)\s+7\.\s+Güvenlik görevlisi", metin, re.S)
    if not ortak:
        raise KaynakHatasi("Ortak başvuru şartları ayrılamadı")
    # Başvuru koşullarını meslek satırından ayır; diğer mesleklere ait özel şartlar karışmaz.
    sonuc = []
    for kod, meslek, adet, blok in trabzon_satirlari(tablo):
        rol = " ".join(w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:] for w in tr_lower(meslek).split())
        # Bölüm, özel koşullar ve adet yalnız aynı satır bloğundan gelir.
        satir = " ".join(blok.split())
        # Kura usulü resmî belgenin genel şartlarından doğrulandı.
        kosul = f"{satir}. {ortak[1]} Doğrudan noter kurası."
        i = Ilan(make_id("saglik", url + "|isci|" + kod + "|" + meslek), "saglik",
                 f"Sağlık Bakanlığı - {rol}", url, kurum="Sağlık Bakanlığı", il="Trabzon",
                 kategori="Kamu işçisi (4/D)", yayin_tarihi=yayin, son_basvuru=tarihler[1].isoformat(),
                 basvuru_kanali="İŞKUR e-Şube / noter kurası", basvuru_url="https://esube.iskur.gov.tr/",
                 resmi_kadro=rol, kontenjan=adet, kamu_isci_belgeli=True, kpss_yontemi="aranmiyor",
                 metin=kosul, metin_surumu=METIN_SURUMU,
                 notlar=["Görev yeri İl Sağlık Müdürlüğünce belirlenecek.",
                         "Trabzon ikameti ve ilandaki genel kişisel şartları teyit et."])
        sonuc.append(i)
    return sonuc
