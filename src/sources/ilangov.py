"""ilan.gov.tr (Basın İlan Kurumu) - 'Kamu-Akademik Personel' kategorisi (taxId=8).
Sitenin kendi JSON API'sini kullanır (keşifle doğrulandı):
  POST /api/api/services/app/Ad/AdsByFilter   {"keys":{"txv":[8]},"skipCount":0,"maxResultCount":12}
  GET  /api/api/services/app/AdDetail/GetAdDetail?id=<id>
"""
import datetime as dt
import re
import time
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from ..config import tr_lower
from ..models import Ilan, make_id
from .base import HEADERS, Kaynak, KaynakHatasi

SITE = "https://www.ilan.gov.tr"
API = SITE + "/api/api/services/app"
SAYFA_BOYUTU = 12
MAKS_SAYFA = 20          # en fazla 240 ilan taranır (kategori ~150 ilan)
OZET_UZUNLUK = 1500

BASVURU_KANALLARI = [
    ("kariyerkapisi", "Kariyer Kapısı (e-Devlet)"),
    ("ais.osym", "ÖSYM AİS"),
    ("iskur", "İŞKUR"),
    ("e-devlet", "e-Devlet"),
    ("e-posta", "E-posta"),
    ("posta yoluyla", "Posta"),
    ("elden", "Elden başvuru"),
]
TERCIH_LINK = ("kariyerkapisi", "ais.osym", "iskur", "turkiye.gov.tr")


def _baslik_harf(s: str) -> str:
    s = tr_lower(s or "")
    return " ".join((w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:]) if w else w for w in s.split(" "))


def _tarih_iso(s: str) -> str:
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](20\d{2})", s or "")
    if not m:
        return ""
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return ""


def _metne_cevir(html: str) -> str:
    soup = BeautifulSoup(html or "", "lxml")
    for t in soup(["style", "script", "meta"]):
        t.decompose()
    return " ".join(soup.get_text(" ", strip=True).split())


class IlanGov(Kaynak):
    ad = "ilangov"

    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.s.headers.update({"Accept": "application/json", "Referer": SITE + "/ilan/kategori/8/kamu-akademik-personel"})

    # --- ağ katmanı (testte taklit edilebilsin diye ayrı) ---
    def _liste(self, skip: int) -> list:
        r = self.s.post(API + "/Ad/AdsByFilter", json={"keys": {"txv": [8]}, "skipCount": skip,
                                                       "maxResultCount": SAYFA_BOYUTU}, timeout=30)
        if r.status_code != 200:
            raise KaynakHatasi(f"AdsByFilter HTTP {r.status_code}")
        j = r.json()
        if not j.get("success", True):
            raise KaynakHatasi(f"AdsByFilter hata: {str(j.get('error'))[:200]}")
        return (j.get("result") or {}).get("ads") or []

    def _detay(self, ilan_id: str) -> dict:
        r = self.s.get(API + "/AdDetail/GetAdDetail", params={"id": ilan_id}, timeout=30)
        if r.status_code != 200:
            raise KaynakHatasi(f"GetAdDetail HTTP {r.status_code}")
        return (r.json().get("result") or {})

    # --- ana akış ---
    def getir(self, bilinen: set):
        ham, gorulen = [], set()
        for sayfa in range(MAKS_SAYFA):
            ads = self._liste(sayfa * SAYFA_BOYUTU)
            if not ads:
                break
            for a in ads:
                if str(a.get("id")) not in gorulen:
                    gorulen.add(str(a.get("id")))
                    ham.append(a)
            if len(ads) < SAYFA_BOYUTU:
                break
            time.sleep(0.4)
        if not ham:
            raise KaynakHatasi("ilan.gov.tr listesi boş döndü (API değişmiş olabilir)")

        sonuc = []
        for a in ham:
            ilan = self._ilana_cevir(a)
            if ilan.id not in bilinen:      # detay sadece yeni ilanlar için çekilir
                try:
                    self._detayla(ilan, self._detay(str(a["id"])))
                    time.sleep(0.4)
                except Exception as e:
                    print(f"Detay alınamadı ({a.get('id')}): {e}")
                    ilan.kontrol.append("İlan detayı alınamadı, linkten oku")
            sonuc.append(ilan)
        return sonuc

    def _ilana_cevir(self, a: dict) -> Ilan:
        url = SITE + quote(a.get("urlStr") or f"/ilan/{a['id']}", safe="/-_.~")
        kategori = next((v.get("value", "") for v in (a.get("values") or []) if v.get("key") == "Kategori"), "")
        return Ilan(
            id=make_id(self.ad, str(a["id"])), kaynak=self.ad,
            baslik=(a.get("title") or "").strip(), url=url, basvuru_url=url,
            kurum=_baslik_harf(a.get("advertiserName", "")), il=_baslik_harf(a.get("addressCityName", "")),
            kategori=kategori, yayin_tarihi=(a.get("publishStartDate") or "")[:10],
            basvuru_kanali="İlan metnine bak",
        )

    def _detayla(self, ilan: Ilan, d: dict) -> None:
        html = d.get("content") or ""
        metin = _metne_cevir(html)
        ilan.ozet = metin[:OZET_UZUNLUK]
        # son başvuru: önce yapısal alan, yoksa metinden
        for f in d.get("adTypeFilters") or []:
            if "son başvuru" in tr_lower(f.get("key", "")):
                ilan.son_basvuru = _tarih_iso(f.get("value", ""))
        if not ilan.son_basvuru:
            m = re.search(r"son\s+başvuru[^.]{0,120}?(\d{1,2}[./]\d{1,2}[./]20\d{2})", metin, re.I)
            if m:
                ilan.son_basvuru = _tarih_iso(m.group(1))
        # başvuru kanalı ve linki
        dusuk = tr_lower(html)
        for anahtar, ad in BASVURU_KANALLARI:
            if anahtar in dusuk:
                ilan.basvuru_kanali = ad
                break
        linkler = re.findall(r"https?://[^\s<>\"')]+", html)
        tercih = [l for l in linkler if any(t in l.lower() for t in TERCIH_LINK)]
        if tercih:
            ilan.basvuru_url = tercih[0].rstrip(".,;")
