"""Aynı ilan hem ilan.gov.tr'de hem Kariyer Kapısı'nda yayınlanabiliyor; ikinci bildirimi önler."""
import datetime as dt
import re

from .config import tr_lower

DURAK = {"t.c.", "tc", "ve", "ile", "alım", "alımı", "ilanı", "ilan", "sözleşmeli", "personel", "personeli", "adet",
         "kişilik", "4/b", "4-b", "rektörlüğü", "başkanlığı", "müdürlüğü", "genel", "bakanlığı", "-", "–"}


def _kelimeler(s: str) -> set:
    return {w for w in re.findall(r"[a-zçğıöşü0-9]+", tr_lower(s)) if w not in DURAK and len(w) > 2 and not w.isdigit()}


ANAHTAR = ["bilişim", "müfettiş", "uzman", "tekniker", "teknisyen", "mühendis", "öğretim", "şoför", "pilot", "avukat", "memur"]


def _bayraklar(s: str) -> frozenset:
    t = tr_lower(s)
    return frozenset(k for k in ANAHTAR if k in t)


def _gun_farki(a: str, b: str):
    try:
        return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)
    except ValueError:
        return None


def ikiz_bul(kk, db: dict):
    """Kariyer Kapısı ilanının ilan.gov.tr'deki ikizini döndürür (yoksa None)."""
    kk_kel = _kelimeler(kk.baslik)
    kk_bayrak = _bayraklar(kk.baslik)
    for aday in db.values():
        if aday.kaynak != "ilangov" or not aday.kurum:
            continue
        kurum_kel = _kelimeler(aday.kurum)
        if not kurum_kel or len(kurum_kel & kk_kel) / len(kurum_kel) < 0.8:
            continue
        fark = _gun_farki(kk.yayin_tarihi, aday.yayin_tarihi)
        if fark is None or fark > 10:
            continue
        if kk_bayrak != _bayraklar(aday.baslik):      # farklı türde ilan (ör. bilişim / müfettiş) ikiz sayılmaz
            continue
        return aday
    return None
