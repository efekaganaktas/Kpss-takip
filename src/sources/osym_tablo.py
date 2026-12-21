"""ÖSYM açılış duyurusu + doğrudan resmî ön lisans kontenjan tablosu."""
import datetime as dt
import re

from .. import sartlar
from ..config import tr_lower
from ..models import METIN_SURUMU, Ilan, make_id
from .dogrulama import bağlantılar, html_al, pdf_metni

OSYM = ("osym.gov.tr",)
DONEM = re.compile(r"kpss[-\s]*(20\d{2})\s*[/–-]\s*(\d{1,2})", re.I)
ACILIS = re.compile(r"tercih alın|tercihlerinin alın|adaylardan tercih|tercih yap", re.I)


def tablo_satirlari(metin, il="trabzon"):
    """Hizalama başlıklarına bağlı oku; il adı kurum sütunundan alınmaz."""
    for sayfa, govde in enumerate(metin.split("\f"), 1):
        satirlar = govde.splitlines()
        konum = next((i for i, line in enumerate(satirlar)
                      if all(x in line for x in ("KURUM ADI", "KADRO-ÜNVANI", "İLÇE", "Nit1"))), None)
        if konum is None:
            continue
        h = satirlar[konum]
        k, u, v = [h.index(x) for x in ("KURUM ADI", "KADRO-ÜNVANI", "İLÇE")]
        s = h.index("İL", u)
        a = h.index("ADET")
        # Sütun başlıkları hücre içinde ortalı; sayfadaki il sütununun sol boşluğu değişebilir.
        for i, line in enumerate(satirlar[konum+1:], konum+1):
            m = re.match(r"\s*(\d{9,10})\s+\d{4,7}\s", line)
            if not m:
                continue
            sehir = next((x for x in re.finditer(r"(?<!\S)" + re.escape(il) + r"(?!\S)", tr_lower(line))
                          if s-18 <= x.start() <= v-5), None)
            if not sehir:
                continue
            stat = re.search(r"(?:KİT\s+)?SÖZLEŞMELİ PERSONEL|\bMEMUR\b|\bİŞÇİ\b", line[m.end():sehir.start()])
            sinir = m.end() + stat.start() if stat else h.index("İSTİHDAM ŞEKLİ") - 4
            kurum = line[m.end():sinir].strip()
            if not kurum and i:
                parcala = lambda satir: satir[max(0,k-16):sinir].strip()
                kurum = parcala(satirlar[i-1])
                if i+1 < len(satirlar) and not re.match(r"\s*\d{9,10}\b", satirlar[i+1]):
                    kurum = " ".join(filter(None, (kurum, parcala(satirlar[i+1]))))
            onceki = line[:sehir.start()].rstrip()
            ayrac = list(re.finditer(r"\s{2,}", onceki))
            unvan = onceki[ayrac[-1].end():].strip() if ayrac else ""
            unvan = re.sub(r"^(?:KİT\s+)?SÖZLEŞMELİ PERSONEL\s+|^MEMUR\s+", "", unvan)
            if not unvan or len(unvan) > 70:
                continue
            kuyruk = re.search(r"\s{2,}(\d{1,3})\s+((?:\d{4}\s*)+)$", line[max(0,a-28):])
            if not unvan or not kuyruk:
                continue
            yield (m[1], kurum, unvan, int(kuyruk[1]), kuyruk[2].split(), sayfa)


def kapanis(metin):
    t = tr_lower(metin)
    # Yalnızca metinde açıkça 'sona erecektir' öncesinde geçen son tarihi al.
    for m in re.finditer(r"sona er(?:ecektir|er)", t):
        window = t[max(0, m.start()-180):m.start()]
        if "saat" not in window:
            continue
        ds = sartlar._tarihler(window)
        saat = re.findall(r"saat\s*(\d{1,2})[.:](\d{2})", window)
        if ds and saat:
            h, d = map(int, saat[-1])
            if h < 24 and d < 60:
                return ds[-1].isoformat(), f"{h:02d}:{d:02d}"
    return "", ""


def kadrolari_getir(ilanlar):
    out, gorulen = [], set()
    bugun = dt.date.today()
    for i in ilanlar:
        m = DONEM.search(i.baslik)
        if not m or not ACILIS.search(tr_lower(i.baslik)) or not i.yayin_tarihi:
            continue
        if not 0 <= (bugun - dt.date.fromisoformat(i.yayin_tarihi)).days <= 25:
            continue
        detay = html_al(i.url, OSYM)
        tarih, saat = kapanis(detay.get_text(" ", strip=True))
        if not tarih or tarih < bugun.isoformat():
            continue
        linkler = list(bağlantılar(detay, i.url, OSYM))
        tablolink = next((u for t,u in linkler if "ön lisans" in tr_lower(t) and "kadro" in tr_lower(t)
                          and u.lower().endswith(".pdf")), None)
        if not tablolink:
            kilavuz = next((u for t,u in linkler if "tercih kılavuzu ve tablolar" in tr_lower(t)), None)
            if not kilavuz:
                continue
            linkler = list(bağlantılar(html_al(kilavuz, OSYM), kilavuz, OSYM))
            tablolink = next((u for t,u in linkler if "ön lisans" in tr_lower(t) and "kadro" in tr_lower(t)
                              and u.lower().endswith(".pdf")), None)
        if not tablolink:
            continue
        for no, kurum, unvan, adet, kodlar, sayfa in tablo_satirlari(pdf_metni(tablolink, OSYM)):
            anahtar = f"{m[1]}/{m[2]}:{no}"
            if anahtar in gorulen:
                continue
            gorulen.add(anahtar)
            out.append(Ilan(make_id("osym_kadro", anahtar), "osym", f"{kurum or 'ÖSYM'} · {unvan}",
                            f"{tablolink}#page={sayfa}", kurum=kurum, il="Trabzon", kategori="ÖSYM merkezi yerleştirme",
                            yayin_tarihi=i.yayin_tarihi, son_basvuru=tarih, son_basvuru_saati=saat,
                            basvuru_kanali="ÖSYM AİS", basvuru_url="https://ais.osym.gov.tr/",
                            metin=f"KPSS-{m[1]}/{m[2]} · {adet} kontenjan · Nitelikler: {', '.join(kodlar)}",
                            metin_surumu=METIN_SURUMU, resmi_kadro=unvan, kadro_kodu=no, nitelik_kodlari=kodlar,
                            kpss_yontemi="osym_siralama"))
    return out
