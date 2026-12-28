"""Resmî İŞKUR/YHGM alım ilanları ve sınırlı, salt keşif amaçlı toplayıcı."""
import re
from urllib.parse import parse_qs, urljoin, urlsplit
from uuid import UUID
from urllib.robotparser import RobotFileParser

from ..config import tr_lower
from ..models import METIN_SURUMU, Ilan, make_id
from .. import sartlar
from .base import Kaynak, KaynakHatasi
from .kariyerkapisi import KariyerKapisi
from .saglik_isci import isci_kadrolari
from .dogrulama import bağlantılar, html_al, indir, pdf_metni, tek_tarih, url_izinli, yer_belgeli

ISKUR = ("iskur.gov.tr",)
SAGLIK = ("saglik.gov.tr",)
KIT = ("kamuilantakip.com",)
ISKUR_LISTE = "https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/?idId=trabzon&il=Trabzon"
YHGM = "https://yhgm.saglik.gov.tr/"
KIT_TRABZON = "https://kamuilantakip.com/il/trabzon"
KPSS_YOK = re.compile(r"kpss\s*(?:puan(?:ı)?\s*)?(?:şartı\s*)?(?:aranma(?:z|maktadır)|istenmi(?:yor|r)|yoktur)", re.I)


def resmi_ilan(ilan, metin):
    ilan.metin = " ".join(metin.split())[:25000]
    ilan.metin_surumu = METIN_SURUMU
    if KPSS_YOK.search(tr_lower(metin)) and not sartlar._isaretler(tr_lower(metin)):
        ilan.kpss_yontemi = "aranmiyor"
    if not ilan.son_basvuru:
        ilan.son_basvuru = sartlar.son_basvuru_bul(metin, ilan.yayin_tarihi)
    return ilan


class Iskur(Kaynak):
    ad = "iskur"
    def getir(self, bilinen):
        sayfa = html_al(ISKUR_LISTE, ISKUR)
        if not sayfa.select_one('#city-dropdown option[value="Trabzon"]'):
            raise KaynakHatasi("İŞKUR il seçimi doğrulanamadı")
        rows = sayfa.select("tr.clickable-row[data-file-url]")
        secili = sayfa.select_one('#city-dropdown option[value="Trabzon"][selected]')
        bos = "trabzon iline ait ilan bulunamadı" in tr_lower(sayfa.get_text(" ", strip=True))
        if not secili and not bos:
            raise KaynakHatasi("İŞKUR Trabzon filtresi doğrulanamadı")
        out = []
        for row in rows[:25]:
            raw = urljoin(ISKUR_LISTE, row.get("data-file-url", ""))
            if not url_izinli(raw, ISKUR):
                continue
            cells = [c.get_text(" ", strip=True) for c in row.select("td")]
            baslik = next((x for x in cells if len(x) > 8 and not tek_tarih(x) and tr_lower(x) != "trabzon"), "")
            if not baslik:
                continue
            tarih_hucresi = cells[0] if cells else ""
            son = tek_tarih(tarih_hucresi)
            saat = re.search(r"\b(?:[01]\d|2[0-3]):[0-5]\d\b", tarih_hucresi)
            id_ = make_id(self.ad, raw)
            if id_ in bilinen:
                continue
            i = Ilan(id_, self.ad, baslik, raw, kurum=baslik, il="Trabzon",
                     kategori="Kamu işçisi", son_basvuru=son, son_basvuru_saati=saat[0] if saat else "",
                     basvuru_url=ISKUR_LISTE, basvuru_kanali="İŞKUR / ilan belgesindeki başvuru yolu")
            try:
                resmi_ilan(i, pdf_metni(raw, ISKUR))
            except Exception as exc:
                print(f"İŞKUR belge okunamadı: {type(exc).__name__}")
            out.append(i)
        return out


class SaglikBakanligi(Kaynak):
    ad = "saglik"
    def getir(self, bilinen):
        sayfa = html_al(YHGM, SAGLIK)
        aday = {}
        for baslik, url in bağlantılar(sayfa, YHGM, SAGLIK):
            t = tr_lower(baslik)
            if re.match(r"/TR-\d+/", urlsplit(url).path) and re.search(
                    r"(personel|işçi|memur).{0,55}(alım|istihdam)", t) and not re.search(
                    r"sonuç|kurası|yedek|yer değiştir|evrak teslim|tebligat", t):
                aday.setdefault(url, baslik)
        out = []
        for url, baslik in list(aday.items())[:8]:
            id_ = make_id(self.ad, url)
            isci = bool(re.search(r"sürekli işçi|daimi işçi", tr_lower(baslik)))
            if id_ in bilinen and not isci:
                continue
            try:
                detay = html_al(url, SAGLIK)
                govde = detay.select_one(".content_link_active")
                if not govde:
                    if isci:
                        raise KaynakHatasi("Sağlık işçi ilan metni bulunamadı")
                    continue
                metin = govde.get_text(" ", strip=True)
                tarih = detay.select_one(".sayfa_tarih_bilgisi")
                i = Ilan(id_, self.ad, baslik, url, kurum="Sağlık Bakanlığı", kategori="Sağlık Bakanlığı alımları",
                         yayin_tarihi=tek_tarih(tarih.get_text(" ", strip=True)) if tarih else "")
                if isci:
                    linkler = list(bağlantılar(govde, url, SAGLIK))
                    tablo = next((u for t,u in linkler if "kadro" in tr_lower(t) and "tablo" in tr_lower(t)), "")
                    sart = next((u for t,u in linkler if "başvuru şart" in tr_lower(t)), "")
                    if not tablo or not sart:
                        raise KaynakHatasi("Sağlık işçi ilanının PDF ekleri bulunamadı")
                    out.extend(isci_kadrolari(url, i.yayin_tarihi, metin,
                        pdf_metni(tablo, SAGLIK), pdf_metni(sart, SAGLIK)))
                    continue
                # Bakanlık merkezinin adresi veya metinde ilin anılması görev yeri değildir.
                if yer_belgeli(metin):
                    i.il = "Trabzon"
                resmi_ilan(i, metin)
                out.append(i)
            except (OSError, ValueError, KaynakHatasi):
                if isci:
                    raise
                continue
        return out


class KamuIlanKesif(Kaynak):
    ad = "kamu_ilan_kesif"
    def getir(self, bilinen):
        robots = RobotFileParser()
        robots.parse(indir("https://kamuilantakip.com/robots.txt", KIT, 30000).decode().splitlines())
        if not robots.can_fetch("*", KIT_TRABZON):
            return []
        liste = html_al(KIT_TRABZON, KIT)
        out, gorulen = [], set()
        for baslik, url in bağlantılar(liste, KIT_TRABZON, KIT):
            if url in gorulen or len(gorulen) >= 12 or not re.match(r"/ilan/\d+-", urlsplit(url).path):
                continue
            if not robots.can_fetch("*", url):
                continue
            gorulen.add(url)
            id_ = make_id(self.ad, urlsplit(url).path)
            if id_ in bilinen:
                continue
            try:
                detay = html_al(url, KIT)
            except (OSError, KaynakHatasi):
                continue
            asillar = [u for t,u in bağlantılar(detay, url, (*SAGLIK, "kariyerkapisi.gov.tr",
                       "ilan.gov.tr", "resmigazete.gov.tr", "osym.gov.tr"))
                       if re.search(r"kaynakta aç|resmî ilan", tr_lower(t))]
            i = Ilan(id_, self.ad, baslik or "İlan ipucu", url, kategori="Trabzon ilan ipucu",
                     basvuru_url=next(iter(asillar), ""))
            for asıl in asillar:
                if not url_izinli(asıl, ("kariyerkapisi.gov.tr",)) or urlsplit(asıl).path.lower() != "/ilandetay":
                    continue
                try:
                    guid = str(UUID((parse_qs(urlsplit(asıl).query).get("i") or [""])[0]))
                    kimlik = make_id("kariyerkapisi", guid)
                    if kimlik in bilinen:
                        break
                    kk = KariyerKapisi()
                    resmi = kk._kamu_detayi("/ilan/GetIlanPreviewPublic", guid)
                    if not isinstance(resmi, dict) or not resmi.get("ilanBaslik"):
                        break
                    k = Ilan(kimlik, "kariyerkapisi", resmi["ilanBaslik"], asıl, kurum=resmi.get("kurumAdi") or "",
                             kategori=resmi.get("ilanTuru") or "", basvuru_url=asıl, basvuru_kanali="Kariyer Kapısı",
                             yayin_tarihi=str(resmi.get("basTarih") or "")[:10])
                    kk._zenginlestir(k, guid, resmi=resmi)
                    if k.alt_kadrolar:
                        i = k  # Aynı resmî kimlik; RSS kaydı ile ayrı ilan oluşturma.
                    break
                except Exception as exc:
                    print(f"Kariyer Kapısı aslı alınamadı: {type(exc).__name__}")
            # Yalnızca özgün resmî PDF'de açıkça iş yeri kanıtlanırsa ipucu yükselebilir.
            resmi_pdf = next((u for u in asillar if urlsplit(u).path.lower().endswith(".pdf")), "")
            if resmi_pdf and i.kaynak == self.ad:
                try:
                    resmi_ilan(i, pdf_metni(resmi_pdf, (*SAGLIK, "resmigazete.gov.tr",
                                                      "kariyerkapisi.gov.tr", "osym.gov.tr")))
                    if yer_belgeli(i.metin):
                        i.il = "Trabzon"
                        i.url = resmi_pdf
                except Exception as exc:
                    print(f"İlan ipucu doğrulanamadı: {type(exc).__name__}")
            out.append(i)
        return out
