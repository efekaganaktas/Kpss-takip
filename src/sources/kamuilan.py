"""Kamu İlan Portalı (kamuilan.sbb.gov.tr).

DİKKAT: Sitenin gerçek HTML/API yapısı henüz doğrulanmadı. Bu ayrıştırıcı geçici
bir tahmindir. 'Keşif' iş akışının çıktısına göre bir sonraki adımda kesinleştirilecek.
0 ilan ayrıştırılırsa KaynakHatasi fırlatır; böylece sessizce bozulmaz, Telegram'dan haber verir.
"""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from ..models import Ilan, make_id
from .base import Kaynak, KaynakHatasi

BASE = "https://kamuilan.sbb.gov.tr/"


class KamuIlan(Kaynak):
    ad = "kamuilan"

    def getir(self):
        r = self.get(BASE)
        soup = BeautifulSoup(r.text, "lxml")
        sonuc, gorulen = [], set()
        for a in soup.select("a[href]"):
            metin = " ".join(a.get_text(" ", strip=True).split())
            href = urljoin(BASE, a["href"])
            if len(metin) < 20 or href in gorulen:
                continue
            if not re.search(r"ilan|detay|duyuru|id=", href, re.I):
                continue
            gorulen.add(href)
            sonuc.append(Ilan(id=make_id(self.ad, href), kaynak=self.ad, baslik=metin,
                              url=href, basvuru_url=href))
        if not sonuc:
            raise KaynakHatasi("0 ilan ayrıştırıldı (site JS ile yükleniyor veya yapı değişmiş olabilir)")
        return sonuc
