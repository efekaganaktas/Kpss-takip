import datetime as dt
from decimal import Decimal, InvalidOperation
import html
import os
import re
import requests

from .config import tr_lower

API = "https://api.telegram.org/bot{token}/sendMessage"


def _kimlik():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise RuntimeError("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID tanımlı değil")
    return token, chat


def gonder(metin: str, butonlar: list[tuple[str, str]] | None = None) -> int:
    token, chat = _kimlik()
    payload = {
        "chat_id": chat,
        "text": metin[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if butonlar:
        payload["reply_markup"] = {"inline_keyboard": [[{"text": t, "url": u} for t, u in butonlar if u]]}
    r = requests.post(API.format(token=token), json=payload, timeout=20)
    if not r.ok:
        raise RuntimeError(f"Telegram hatası {r.status_code}")
    cevap = r.json()
    mesaj_id = (cevap.get("result") or {}).get("message_id")
    if cevap.get("ok") is not True or not isinstance(mesaj_id, int):
        raise RuntimeError("Telegram gönderimi doğrulanamadı")
    return mesaj_id


def _tarih(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d.%m.%Y")
    except ValueError:
        return iso or ""


def _e(s: str) -> str:
    return html.escape(s or "", quote=False)


_TABAN = re.compile(r"^Taban puan (\d+(?:[.,]\d+)?) \(sende (\d+(?:[.,]\d+)?)\)$")
_KADRO = re.compile(r"^(?:Uygun kadro|İncelenecek kadro): (.+)$")
_UNVANLAR = ("büro personeli", "bilişim personeli", "bilgisayar işletmeni",
             "veri hazırlama ve kontrol işletmeni", "sistem destekçisi",
             "destek personeli", "temizlik görevlisi", "zabıt kâtibi", "zabıt katibi", "güvenlik görevlisi",
             "programcı", "tekniker", "teknisyen", "memur")


def _kisa(s: str, uzunluk: int = 150) -> str:
    return s if len(s) <= uzunluk else s[:uzunluk - 1].rstrip() + "…"


def _kadro(i) -> str:
    if i.resmi_kadro:
        return i.resmi_kadro
    for satir in i.karsilanan:
        m = _KADRO.match(satir)
        if m:
            return m[1]
    if i.kaynak == "osym":
        return "ÖSYM duyurusu; kadro kılavuzda"
    baslik = tr_lower(i.baslik)
    unvanlar = [k for k in _UNVANLAR if re.search(rf"\b{re.escape(k)}\b", baslik)]
    return unvanlar[0][0].upper() + unvanlar[0][1:] if len(unvanlar) == 1 else "İlandan kontrol et"


def _puan(i, profil: dict | None) -> str:
    eslesme = next((m for s in i.karsilanan if (m := _TABAN.match(s))), None)
    kpss = (profil or {}).get("kpss", {})
    tur = str(kpss.get("tur") or "KPSS").upper()
    kendi = kpss.get("puan")
    if kendi is None and eslesme:
        kendi = eslesme[2]
    kendi_metin = str(kendi).replace(".", ",") if kendi is not None else "Belirtilmemiş"
    taban = eslesme[1].replace(".", ",") if eslesme else "Doğrulanmadı"
    if i.kpss_yontemi == "aranmiyor":
        return "KPSS şartı aranmıyor"
    if i.kpss_yontemi == "osym_siralama":
        return f"{tur} ile sıralama · Senin puanın: {kendi_metin}"
    durum = ""
    if eslesme and kendi is not None:
        try:
            durum = " ✅" if Decimal(str(kendi).replace(",", ".")) >= Decimal(eslesme[1].replace(",", ".")) else " ❌"
        except InvalidOperation:
            pass
    return f"{tur} taban: {taban} · Senin puanın: {kendi_metin}{durum}"


def ilan_mesaji(i, baslik_oneki: str = "🆕 Yeni ilan", *,
                profil: dict | None = None) -> tuple[str, list[tuple[str, str]]]:
    durum = {"uygun": "✅ Profile uyuyor", "kontrol": "⚠️ Uygunluk doğrulanmadı",
             "uygun_degil": "❌ Profile uymuyor"}.get(i.durum, "⚠️ İlandan kontrol et")
    if i.kamu_isci_belgeli and i.durum == "uygun":
        durum = "✅ Temel şartlarınla eşleşiyor"
    tarih = _tarih(i.son_basvuru)
    if tarih and i.son_basvuru_saati:
        tarih += " " + i.son_basvuru_saati
    satirlar = []
    if baslik_oneki != "🆕 Yeni ilan":
        satirlar.append(_e(baslik_oneki))
    satirlar.extend([
        f"<b>{_e(_kisa(i.baslik, 190))}</b>",
        durum,
        f"👤 <b>Kadro:</b> {_e(_kisa(_kadro(i)))}",
        f"📍 <b>İl:</b> {_e(_kisa(i.il or 'İlandan kontrol et'))}",
        f"🎯 <b>Puan:</b> {_e(_puan(i, profil))}",
        f"📅 <b>Son başvuru:</b> {_e(tarih or 'İlandan kontrol et')}",
    ])
    if i.basvuru_kanali and i.basvuru_kanali != "İlan metnine bak":
        satirlar.append(f"📝 <b>Başvuru:</b> {_e(_kisa(i.basvuru_kanali))}")
    if i.kontenjan:
        satirlar.append(f"👥 <b>Kontenjan:</b> {i.kontenjan}")
    if i.notlar:
        satirlar.extend(f"• {_e(_kisa(n, 150))}" for n in i.notlar[:3])
    # Başlıkta, tarihte ve puan satırında zaten görünen bilgileri tekrarlama.
    notlar = i.karsilanmayan or [
        s for s in i.kontrol if s not in ("Taban puan okunamadı", "KPSS puan türü ilandan okunamadı")
    ]
    if notlar:
        satirlar.extend(f"• {_e(_kisa(s, 110))}" for s in notlar[:2])
        if len(notlar) > 2:
            satirlar.append("Diğer şartlar için ilanı aç.")
    butonlar = [("📄 İlanı aç", i.url)]
    if i.basvuru_url and i.basvuru_url != i.url:
        butonlar.append(("📝 Başvur", i.basvuru_url))
    if dash := os.environ.get("DASHBOARD_URL"):
        butonlar.append(("📊 Panel", dash))
    return "\n".join(satirlar), butonlar


def ozet_mesajlari(ilanlar, baslik: str) -> list[str]:
    """Birden çok ilanı kısa satırlar halinde özetler (4000 karakter sınırına göre bölünür)."""
    simge = {"uygun": "✅", "kontrol": "⚠️"}
    satirlar = []
    for i in ilanlar:
        son = f" · son {_tarih(i.son_basvuru)}" if i.son_basvuru else ""
        yer = f" ({_e(i.il)})" if i.il else ""
        satirlar.append(f'{simge.get(i.durum, "")} <a href="{html.escape(i.url, quote=True)}">{_e(i.baslik)}</a>{yer}{son}')
    mesajlar, cur = [], baslik
    for s in satirlar:
        if len(cur) + len(s) + 2 > 3500:
            mesajlar.append(cur)
            cur = ""
        cur += "\n\n" + s if cur else s
    if cur:
        mesajlar.append(cur)
    return mesajlar
