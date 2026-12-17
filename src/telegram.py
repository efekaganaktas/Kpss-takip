import datetime as dt
import html
import os
import requests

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


def ilan_mesaji(i, baslik_oneki: str = "🆕 Yeni ilan") -> tuple[str, list[tuple[str, str]]]:
    if i.kaynak == "osym" and baslik_oneki == "🆕 Yeni ilan":
        baslik_oneki = "📢 ÖSYM duyurusu"
    simge = {"uygun": "✅", "kontrol": "⚠️", "uygun_degil": "❌"}.get(i.durum, "")
    if i.durum == "kontrol" and baslik_oneki == "🆕 Yeni ilan":
        baslik_oneki = "Uygunluk doğrulanmadı"
    satirlar = [f"{baslik_oneki} {simge}", f"<b>{_e(i.baslik)}</b>"]
    if i.kurum:
        satirlar.append(f"🏛 {_e(i.kurum)}")
    if i.il:
        satirlar.append(f"📍 {_e(i.il)}")
    satirlar.append(f"📅 Son başvuru: {_tarih(i.son_basvuru) or 'ilandan kontrol et'}")
    if i.basvuru_kanali:
        satirlar.append(f"📝 Başvuru: {_e(i.basvuru_kanali)}")
    if i.karsilanan:
        satirlar.append("\n✅ " + "\n✅ ".join(_e(x) for x in i.karsilanan))
    if i.kontrol:
        satirlar.append("⚠️ " + "\n⚠️ ".join(_e(x) for x in i.kontrol))
    if i.karsilanmayan:
        satirlar.append("❌ " + "\n❌ ".join(_e(x) for x in i.karsilanmayan))
    butonlar = [("📄 İlan", i.url)]
    if i.basvuru_url and i.basvuru_url != i.url:
        butonlar.append(("📝 Başvuru", i.basvuru_url))
    dash = os.environ.get("DASHBOARD_URL")
    if dash:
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
