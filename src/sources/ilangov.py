"""ilan.gov.tr (Basın İlan Kurumu) - 'Kamu-Akademik Personel' kategorisi (taxId=8).
Sitenin kendi JSON API'sini kullanır (keşifle doğrulandı):
  POST /api/api/services/app/Ad/AdsByFilter   {"keys":{"txv":[8]},"skipCount":0,"maxResultCount":12}
  GET  /api/api/services/app/AdDetail/GetAdDetail?id=<id>
"""
import datetime as dt
import json
import re
import time
from urllib.parse import quote, urlencode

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
    ("kariyer kapısı", "Kariyer Kapısı (e-Devlet)"),
    ("ais.osym", "ÖSYM AİS"),
    ("ösym", "ÖSYM"),
    ("iskur", "İŞKUR"),
    ("e-devlet", "e-Devlet"),
    ("e-posta", "E-posta"),
    ("posta yoluyla", "Posta"),
    ("elden", "Elden başvuru"),
]
YASAK_BASLIK = {"host", "content-length", "cookie", "user-agent", "origin", "referer",
                "accept-encoding", "connection"}
KATEGORI_SAYFASI = SITE + "/ilan/kategori/8/kamu-akademik-personel"
UA = HEADERS["User-Agent"]
JS_FETCH = """async ([url, metod, govde, basliklar]) => {
  const h = Object.assign({'accept': 'application/json'}, basliklar);
  if (govde !== null) h['content-type'] = 'application/json';
  const r = await fetch(url, {method: metod, headers: h, credentials: 'include',
                              body: govde === null ? undefined : JSON.stringify(govde)});
  return {status: r.status, text: await r.text()};
}"""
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
        self.s.headers.update({"Accept": "application/json, text/plain, */*", "Origin": SITE,
                               "Referer": KATEGORI_SAYFASI})
        self._tarayici_modu = False
        self._pw = self._br = self._page = None
        self._basliklar = {}

    # --- ağ katmanı: önce düz istek, 403 gelirse gerçek tarayıcı ---
    def _istek(self, metod: str, yol: str, govde=None, params=None):
        url = API + yol + ("?" + urlencode(params) if params else "")
        if not self._tarayici_modu:
            r = self.s.request(metod, url, json=govde, timeout=30)
            if r.status_code != 403:
                return r.status_code, r.text
            print(f"requests 403 aldı ({yol}), tarayıcı moduna geçiliyor")
            self._tarayici_modu = True
        return self._tarayicidan(metod, url, govde)

    def _tarayici_ac(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._br = self._pw.chromium.launch()
        ctx = self._br.new_context(user_agent=UA, locale="tr-TR")
        self._page = ctx.new_page()

        def istegi_yakala(rq):  # sitenin kendi API isteğinin başlıklarını kopyala
            if "AdsByFilter" in rq.url and not self._basliklar:
                self._basliklar = {k.lower(): v for k, v in rq.headers.items()
                                   if k.lower() not in YASAK_BASLIK and not k.lower().startswith(("sec-", ":"))}

        self._page.on("request", istegi_yakala)
        self._page.goto(KATEGORI_SAYFASI, wait_until="domcontentloaded", timeout=60000)
        self._page.wait_for_timeout(8000)

    def _tarayicidan(self, metod: str, url: str, govde):
        if self._page is None:
            self._tarayici_ac()
        res = self._page.evaluate(JS_FETCH, [url, metod, govde, self._basliklar])
        return res["status"], res["text"]

    def _kapat(self):
        for nesne, ad in ((self._br, "close"), (self._pw, "stop")):
            try:
                if nesne:
                    getattr(nesne, ad)()
            except Exception:
                pass
        self._pw = self._br = self._page = None

    def _liste(self, skip: int) -> list:
        kod, metin = self._istek("POST", "/Ad/AdsByFilter",
                                 govde={"keys": {"txv": [8]}, "skipCount": skip, "maxResultCount": SAYFA_BOYUTU})
        if kod != 200:
            raise KaynakHatasi(f"AdsByFilter HTTP {kod}" + (" (tarayıcı modunda)" if self._tarayici_modu else ""))
        j = json.loads(metin)
        if not j.get("success", True):
            raise KaynakHatasi(f"AdsByFilter hata: {str(j.get('error'))[:200]}")
        return (j.get("result") or {}).get("ads") or []

    def _detay(self, ilan_id: str) -> dict:
        kod, metin = self._istek("GET", "/AdDetail/GetAdDetail", params={"id": ilan_id})
        if kod != 200:
            raise KaynakHatasi(f"GetAdDetail HTTP {kod}")
        return json.loads(metin).get("result") or {}

    # --- ana akış ---
    def getir(self, bilinen: set):
        try:
            return self._getir(bilinen)
        finally:
            self._kapat()

    def _getir(self, bilinen: set):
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
