"""Public İŞKUR e-Şube search form; does not sign in or apply."""
import http.cookiejar
import re
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, build_opener, HTTPCookieProcessor, HTTPRedirectHandler

from bs4 import BeautifulSoup

from ..config import tr_lower
from ..models import Ilan, make_id
from .base import Kaynak, KaynakHatasi
from .dogrulama import tek_tarih

ESUBE = "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx"
SEARCH = "ctl04$ctlAcikIsPageCommand$CommandItem_Search"
NEXT = "ctl04$ctlDataPagerDetay$btnNext"
KAMU = "ctl04$IsyeriTuruRadios"
MAX_PAGES = 10


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def form_veri(soup, olay):
    form = soup.select_one("form#form1")
    city = soup.select_one('select[id$="_ctlIl"]')
    kamu = soup.select_one('#ctl04_kamuRadio[value="kamuRadio"]')
    button = soup.find(id=olay.replace("$", "_"), href=True)
    if not form or not city or not kamu or not button:
        raise KaynakHatasi("İŞKUR e-Şube herkese açık arama formu doğrulanamadı")
    if soup.select_one('.g-recaptcha, .h-captcha, iframe[src*="captcha"]'):
        raise KaynakHatasi("İŞKUR e-Şube doğrulama ekranı")
    trabzon = next((x.get("value") for x in city.select("option") if tr_lower(x.get_text(strip=True)) == "trabzon"), None)
    if not trabzon:
        raise KaynakHatasi("İŞKUR e-Şube Trabzon seçeneği bulunamadı")
    data = {x["name"]: x.get("value", "") for x in form.select('input[type="hidden"][name]')}
    for drop in form.select("select[name]"):
        opt = drop.select_one("option[selected]") or drop.select_one("option")
        if opt:
            data[drop["name"]] = opt.get("value", "")
    if olay == SEARCH:
        data[city["name"]] = trabzon
    data.update({KAMU: kamu["value"], "__EVENTTARGET": olay, "__EVENTARGUMENT": ""})
    return data


def ara_sayfa(acici, onceki=None, olay=SEARCH):
    if onceki is None:
        req = Request(ESUBE)
    else:
        req = Request(ESUBE, data=urlencode(form_veri(onceki, olay)).encode(), headers={"Referer": ESUBE})
    with acici.open(req, timeout=12) as r:
        ham = r.read(2_500_001)
        if len(ham) > 2_500_000:
            raise KaynakHatasi("İŞKUR e-Şube yanıt boyutu sınırı")
    return BeautifulSoup(ham, "lxml")


def e_subede_kayitlar(soup):
    """Use only government tiles whose workplace itself is Trabzon, not 'ülke geneli'."""
    for el in soup.select(".share-toggle[data-ilanno][data-url]"):
        no = el["data-ilanno"].strip()
        yer = tr_lower(el.get("data-il", ""))
        if tr_lower(el.get("data-isverentur", "")) != "kamu" or not re.search(r"(?:^|\()\s*trabzon\s*(?:/|\)|$)", yer):
            continue
        u = urlsplit(el["data-url"])
        if (u.netloc != "esube.iskur.gov.tr" or u.path.lower() != "/istihdam/acikisilandetay.aspx"
                or not u.query.startswith("uiID=") or not no.isdigit()):
            continue
        url = urlunsplit(("https", u.netloc, u.path, u.query, ""))
        unvan = el.get("data-meslekler", "").strip()
        if not unvan:
            continue
        yield Ilan(make_id("iskur_esube", no), "iskur_esube", unvan, url,
                   il="Trabzon", kategori="Kamu işçisi", basvuru_url=url, basvuru_kanali="İŞKUR e-Şube",
                   resmi_kadro=unvan, son_basvuru=tek_tarih(el.get("data-sontarih", "")), kadro_kodu=no)


class IskurESube(Kaynak):
    ad = "iskur_esube"

    def getir(self, bilinen):
        a = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()), NoRedirect())
        r = ara_sayfa(a, ara_sayfa(a))
        gorulen, out = set(), []
        for sayfa in range(1, MAX_PAGES+1):
            kamu = r.select_one("#ctl04_kamuRadio[checked]")
            tiles = r.select(".share-toggle[data-ilanno][data-url]")
            if not kamu or (not tiles and not re.search(
                    r"(?:ilan|kayıt) bulunamadı|toplam kayıt\s*:\s*0\b", tr_lower(r.get_text(" ", strip=True)))):
                raise KaynakHatasi("İŞKUR e-Şube arama sonucu doğrulanamadı")
            key = tuple(el["data-ilanno"] for el in tiles)
            if key in gorulen:
                raise KaynakHatasi("İŞKUR e-Şube sonraki sayfayı doğrulamadı")
            gorulen.add(key)
            out.extend(i for i in e_subede_kayitlar(r) if i.id not in bilinen)
            if not r.find(id=NEXT.replace("$","_"), href=True):
                break
            if sayfa == MAX_PAGES:
                raise KaynakHatasi("İŞKUR e-Şube tarama sınırı aşıldı")
            r = ara_sayfa(a, r, NEXT)
        return out  # İlan numarası/şehir bilinse de şartlar okunmadan Telegram'a verilmez.
