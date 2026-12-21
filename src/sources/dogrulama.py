"""Yalnızca HTTPS resmî belgeler; üçüncü taraf bağlantısı uygunluk kanıtı değildir."""
import datetime as dt
import re
import subprocess
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from .. import sartlar
from ..config import tr_lower
from .base import HEADERS, KaynakHatasi


def url_izinli(url, alanlar):
    try:
        u = urlsplit(url)
        return (u.scheme == "https" and not (u.username or u.password) and u.port in (None, 443)
                and any(u.hostname == d or (u.hostname or "").endswith("." + d) for d in alanlar))
    except ValueError:
        return False


def indir(url, alanlar, limit=6_000_000):
    if not url_izinli(url, alanlar):
        raise KaynakHatasi("Kaynak alanı izinli değil")
    with requests.get(url, headers=HEADERS, timeout=(4, 9), stream=True, allow_redirects=False) as r:
        if r.status_code != 200:
            raise KaynakHatasi(f"{urlsplit(url).hostname} HTTP {r.status_code}")
        chunks = bytearray()
        for chunk in r.iter_content(65536):
            chunks.extend(chunk)
            if len(chunks) > limit:
                raise KaynakHatasi("Dosya boyut sınırı aşıldı")
        return bytes(chunks)


def html_al(url, alanlar):
    return BeautifulSoup(indir(url, alanlar, 2_500_000), "lxml")


def pdf_metni(url, alanlar):
    ham = indir(url, alanlar)
    if not ham.startswith(b"%PDF-"):
        raise KaynakHatasi("Kaynak PDF döndürmedi")
    r = subprocess.run(["pdftotext", "-layout", "-", "-"], input=ham, capture_output=True, timeout=15, check=True)
    return r.stdout.decode("utf-8", errors="replace")


def bağlantılar(soup, page, alanlar):
    for a in soup.select("a[href]"):
        url = urljoin(page, a["href"])
        if url_izinli(url, alanlar):
            yield a.get_text(" ", strip=True), url


def tek_tarih(yazi):
    tarihler = sartlar._tarihler(tr_lower(yazi))
    return tarihler[0].isoformat() if len(tarihler) == 1 else ""


def yer_belgeli(metin):
    return bool(re.search(r"(?:çalışma yeri|görev yeri|istihdam yeri|işin yapılacağı yer)\s*[:\-]?\s*trabzon\b",
                          tr_lower(metin)))
