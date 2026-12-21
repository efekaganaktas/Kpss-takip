import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from src.main import bildirimlik
from src.matcher import siniflandir
from src.sources.base import KaynakHatasi
from src.sources.iskur_esube import IskurESube, NEXT, SEARCH, e_subede_kayitlar, form_veri, detay_metni


def soup(h):
    return BeautifulSoup(h, "lxml")


def kart(il, no, kurum="Kamu", url=None):
    url = url or "http://esube.iskur.gov.tr/Istihdam/AcikIsIlanDetay.aspx?uiID=test"
    return (f'<a class="share-toggle" data-url="{url}" data-ilanno="{no}" data-il="{il}" '
            f'data-isverentur="{kurum}" data-meslekler="Büro personeli" data-sontarih="24.12.2026"></a>')


class IskurESubeTest(unittest.TestCase):
    def test_post_only_search(self):
        h = soup('<form id="form1"><input type="hidden" name="__VIEWSTATE" value="s">'
                 '<select id="ctl04_ctlIl" name="city"><option value="61">TRABZON</option></select>'
                 '<input id="ctl04_kamuRadio" value="kamuRadio">'
                 f'<a id="{SEARCH.replace("$","_")}" href="javascript:void(0)">Ara</a></form>')
        d = form_veri(h, SEARCH)
        self.assertEqual((d["city"], d["__EVENTTARGET"]), ("61", SEARCH))
        with self.assertRaises(KaynakHatasi):
            form_veri(h, NEXT)

    def test_national_and_other_city_never_pass(self):
        h = soup(kart("Ülke Geneli Başvuru (KAYSERİ / MERKEZ)", "1")
                 + kart("Ülke Geneli Başvuru (TRABZON / ORTAHİSAR)", "2")
                 + kart("TRABZON", "3", "Özel")
                 + kart("TRABZON", "4", url="https://esube.iskur.gov.tr.example/Istihdam/AcikIsIlanDetay.aspx?uiID=test"))
        i, = e_subede_kayitlar(h)
        self.assertEqual(i.kadro_kodu, "2")
        self.assertTrue(i.url.startswith("https://"))
        siniflandir(i, {"unvan_anahtar_kelimeler": ["büro"]})
        self.assertFalse(bildirimlik(i, {"yalnizca_tercih_edilen_il": True, "il_tercih": ["Trabzon"]}))

    @patch("src.sources.iskur_esube._detayi_oku")
    @patch("src.sources.iskur_esube.ara_sayfa")
    def test_two_pages_no_false_end(self, get, _):
        h = '<input id="ctl04_kamuRadio" checked>'
        next_link = f'<a id="{NEXT.replace("$","_")}" href="javascript:void(0)">Sonraki</a>'
        get.side_effect = [soup(""), soup(h+next_link+kart("İZMİR", "1")), soup(h+kart("TRABZON", "2"))]
        i, = IskurESube().getir(set())
        self.assertEqual(i.kadro_kodu, "2")
        self.assertEqual(get.call_count, 3)

    def test_exact_official_detail_id_required(self):
        h = soup("<main>İlan No: 00009938830 Aranan nitelikler P93 en az 70 puan.</main>")
        self.assertIn("70 puan", detay_metni(h, "9938830"))
        self.assertFalse(detay_metni(h, "9938831"))
        self.assertFalse(detay_metni(soup("<main>İlan No: 00009938830 Arama özeti</main>"), "9938830"))

    @patch("src.sources.iskur_esube.ara_sayfa", return_value=soup("<title>Request Rejected</title>"))
    def test_block_is_not_no_jobs(self, _):
        with self.assertRaises(KaynakHatasi):
            IskurESube().getir(set())
