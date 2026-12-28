"""Kariyer Kapısı: RSS keşfi ve resmî ilanın kamuya açık alt kadroları."""
import email.utils
import datetime as dt
import re
import time
import uuid
import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, urlparse

from ..models import METIN_SURUMU, Ilan, make_id
from .base import HEADERS, Kaynak, KaynakHatasi
from .ilangov import _baslik_harf
from .. import kamu_isci
from ..config import tr_lower

API = "https://api.kariyerkapisi.gov.tr/api"
BB = re.compile(r"\[/?[a-z]+(?:=[^\]\r\n]*)?\]", re.I)


def _metin(ham):
    h = BeautifulSoup(BB.sub(" ", str(ham or "")), "lxml")
    for eleman in h(["script", "style"]):
        eleman.decompose()
    return " ".join(h.get_text(" ", strip=True).split())


RSS = "https://kariyerkapisi.gov.tr/RSS"


class KariyerKapisi(Kaynak):
    ad = "kariyerkapisi"

    def _kamu_detayi(self, yol, guid):
        r = requests.post(API + yol, json={"ilanGuid": guid},
                          headers={**HEADERS, "Origin": "https://kariyerkapisi.gov.tr"},
                          timeout=(3, 7), allow_redirects=False)
        r.raise_for_status()
        return r.json() if r.status_code == 200 else None

    def _zenginlestir(self, ilan, guid, resmi=None):
        altlar = self._kamu_detayi("/altilan/GetAltIlanInfoByIlanIdPublic", guid)
        if not isinstance(altlar, list):
            return
        for alt in altlar:
            if not isinstance(alt, dict):
                continue
            unvan = str(alt.get("unvan") or alt.get("ilanBaslik") or "")[:140]
            ham = _metin(alt.get("ilanMetni"))
            iller = sorted({str(k["il"]).strip() for k in (alt.get("kontenjanList") or [])
                            if isinstance(k, dict) and k.get("il") and str(k.get("kontenjan", "")).isdigit()
                            and int(k["kontenjan"]) > 0})
            if unvan and ham:
                ilan.alt_kadrolar.append([unvan, ham[:25000], iller])
        if ilan.alt_kadrolar:
            try:
                d = resmi if resmi is not None else self._kamu_detayi("/ilan/GetIlanPreviewPublic", guid) or {}
                bitis = dt.datetime.fromisoformat(str(d.get("bitTarih", "")))
                ilan.son_basvuru = bitis.date().isoformat()
                ilan.son_basvuru_saati = bitis.strftime("%H:%M")
            except (requests.RequestException, ValueError, TypeError):
                pass
            ilan.metin_surumu = METIN_SURUMU

    def getir(self, bilinen: set):
        r = self.get(RSS)
        try:
            root = ET.fromstring(r.content.lstrip(b"\xef\xbb\xbf"))
        except ET.ParseError as e:
            raise KaynakHatasi(f"RSS okunamadı: {e}")
        sonuc, gorulen = [], set()
        for it in root.findall("./channel/item"):
            link = (it.findtext("link") or "").strip()
            guid = (parse_qs(urlparse(link).query).get("i") or [link])[0]
            baslik = " ".join((it.findtext("title") or "").split())
            if not link or not baslik or guid in gorulen:
                continue
            gorulen.add(guid)
            try:
                yayin = email.utils.parsedate_to_datetime(it.findtext("pubDate")).date().isoformat()
            except Exception:
                yayin = ""
            enc = it.find("enclosure")
            kurum = baslik.split(" - ", 1)[0].strip() if " - " in baslik else ""
            sonuc.append(Ilan(
                id=make_id(self.ad, guid), kaynak=self.ad, baslik=baslik, url=link, basvuru_url=link,
                kurum=_baslik_harf(kurum), kategori=(it.findtext("category") or "").strip(),
                yayin_tarihi=yayin, basvuru_kanali="Kariyer Kapısı (e-Devlet)",
                gorsel=enc.get("url") if enc is not None else "",
            ))
        bugun = dt.date.today()
        alt_bekleyen = [(i, (parse_qs(urlparse(i.url).query).get("i") or [""])[0])
                        for i in sonuc if i.id not in bilinen and
                        (not i.yayin_tarihi or (bugun - dt.date.fromisoformat(i.yayin_tarihi)).days <= 35)]
        # Dönüşümlü sıra: erişilemeyen ilk ilanlar bir sonraki grubu sürekli engellemesin.
        if alt_bekleyen:
            bas = (int(time.time() // 3600) // 4 * 17) % len(alt_bekleyen)
            alt_bekleyen = alt_bekleyen[bas:] + alt_bekleyen[:bas]
        sinir = time.monotonic() + 50
        for ilan, guid in alt_bekleyen[:18]:
            if time.monotonic() >= sinir:
                break
            try:
                uuid.UUID(guid)  # RSS bağlantısından yalnızca kimlik kullan; dış URL çağırma.
                self._zenginlestir(ilan, guid)
            except (ValueError, TypeError, AttributeError, requests.RequestException):
                pass
        # KPSS'siz işçi ilanı: her kamuya açık alt kadroyu kendi kontenjanıyla ayrı kaydet.
        eklenecek = []
        for ilan in sonuc:
            if not kamu_isci.isci_ilani(ilan) or not ilan.son_basvuru:
                continue
            for sira, (unvan, metin, iller) in enumerate(ilan.alt_kadrolar):
                yer = [il for il in iller if tr_lower(il) in ("trabzon", *kamu_isci.ILCELER)]
                if not yer or not kamu_isci.kpss_yok(metin):
                    continue
                eklenecek.append(Ilan(make_id(self.ad, ilan.id + "|isci|" + str(sira) + "|" + unvan), self.ad,
                    f"{ilan.kurum} - {unvan}", ilan.url, kurum=ilan.kurum, il=", ".join(yer),
                    kategori="Kamu işçisi", yayin_tarihi=ilan.yayin_tarihi, son_basvuru=ilan.son_basvuru,
                    son_basvuru_saati=ilan.son_basvuru_saati, basvuru_url=ilan.basvuru_url,
                    basvuru_kanali=ilan.basvuru_kanali, resmi_kadro=unvan, metin=metin,
                    metin_surumu=METIN_SURUMU, kamu_isci_belgeli=True, kpss_yontemi="aranmiyor",
                    notlar=["İlandaki genel kişisel şartları ve kontenjanı teyit et."]))
        sonuc.extend(eklenecek)
        if not sonuc:
            raise KaynakHatasi("Kariyer Kapısı RSS'inde ilan yok (yapı değişmiş olabilir)")
        return sonuc
