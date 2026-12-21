"""ÖSYM duyuruları (osym.gov.tr/Duyurular/Index). Sunucu tarafında üretilmiş düz HTML.
Kaynak tüm duyuruları döndürür; hangilerinin ilgili olduğuna matcher karar verir."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..config import tr_lower
from ..models import METIN_SURUMU, Ilan, make_id
from .base import Kaynak, KaynakHatasi
from .osym_tablo import kadrolari_getir

BASE = "https://osym.gov.tr"
LISTE = BASE + "/Duyurular/Index"
AYLAR = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
         "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
KALIP = re.compile(r"^(\d{1,2})\s+(Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)\s+(20\d{2})\s+(.+)$")


class OsymDuyuru(Kaynak):
    ad = "osym"

    def getir(self, bilinen: set):
        html = self.get(LISTE).text
        soup = BeautifulSoup(html, "lxml")
        sonuc, gorulen = [], set()
        for a in soup.select("a[href]"):
            metin = " ".join(a.get_text(" ", strip=True).split())
            m = KALIP.match(metin)
            if not m:
                continue
            gun, ay, yil, baslik = int(m.group(1)), AYLAR[tr_lower(m.group(2))], int(m.group(3)), m.group(4)
            tarih = f"{yil:04d}-{ay:02d}-{gun:02d}"
            anahtar = f"{tarih}|{tr_lower(baslik)}"
            if anahtar in gorulen:                       # aynı duyuru listede iki kez geçebiliyor
                continue
            gorulen.add(anahtar)
            url = urljoin(BASE + "/", a["href"].strip())
            sonuc.append(Ilan(id=make_id(self.ad, anahtar), kaynak=self.ad, baslik=baslik, url=url,
                              basvuru_url=url, kurum="ÖSYM", kategori="ÖSYM Duyurusu",
                              yayin_tarihi=tarih, basvuru_kanali="ÖSYM (ais.osym.gov.tr)",
                              metin_surumu=METIN_SURUMU))
        if not sonuc:
            raise KaynakHatasi("ÖSYM duyuru listesinde kayıt bulunamadı (sayfa yapısı değişmiş olabilir)")
        try:
            sonuc.extend(kadrolari_getir(sonuc))
        except Exception as e:
            print(f"ÖSYM kadro tablosu okunamadı: {type(e).__name__}")
        return sonuc
