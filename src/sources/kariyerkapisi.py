"""Kariyer Kapısı (kariyerkapisi.gov.tr) - herkese açık RSS akışı.
RSS yalnızca başlık, kategori, yayın tarihi ve ilan görselini verir; ilan metni görsel olarak yayınlanıyor.
Bu yüzden şart ayrıştırma yapılamaz, ilanlar başlık/kategoriye göre ⚠️ olarak sınıflanır."""
import email.utils
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, urlparse

from ..models import METIN_SURUMU, Ilan, make_id
from .base import Kaynak, KaynakHatasi
from .ilangov import _baslik_harf

RSS = "https://kariyerkapisi.gov.tr/RSS"


class KariyerKapisi(Kaynak):
    ad = "kariyerkapisi"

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
                gorsel=enc.get("url") if enc is not None else "", metin_surumu=METIN_SURUMU,
            ))
        if not sonuc:
            raise KaynakHatasi("Kariyer Kapısı RSS'inde ilan yok (yapı değişmiş olabilir)")
        return sonuc
