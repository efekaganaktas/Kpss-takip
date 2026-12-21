import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
from src.main import bildirimlik
from src.matcher import siniflandir
from src.models import Ilan
from src.sources.dogrulama import url_izinli
from src.sources.ek_kaynaklar import Iskur, KamuIlanKesif, SaglikBakanligi, resmi_ilan
from src.sources.osym_tablo import kapanis, tablo_satirlari
from src.telegram import ilan_mesaji

P = {"bolum": "Bilgisayar Programcılığı", "kpss": {"tur": "P93", "puan": 66.61},
     "il_tercih": ["Trabzon"], "yalnizca_tercih_edilen_il": True, "unvan_anahtar_kelimeler": ["büro"]}
HTML = lambda s: BeautifulSoup(s, "lxml")
TABLO = """ÖSYM KODU SBB KAYIT NO                  KURUM ADI                  İSTİHDAM ŞEKLİ         KADRO-ÜNVANI                 İL        İLÇE     BİRİM ADI   TEŞKİLAT           DERECE ADET Nit1 Nit2 Nit3 Nit4 Nit5 Nit6 Nit7 Nit8
                            DEVLET HAVA MEYDANLARI İŞLETMESİ
 202012180        78243                                        KİT SÖZLEŞMELİ PERSONEL TEKNİKER            TRABZON          ORTAHİSAR         -        TAŞRA                     1   3366 7300 7322
                            GENEL MÜDÜRLÜĞÜ
 202012187        78230     KURUM                              KİT SÖZLEŞMELİ PERSONEL TEKNİKER            KAYSERİ          MERKEZ            -        TAŞRA                     1   3001
"""


class EkKaynaklarTest(unittest.TestCase):
    def test_osym_resmi_tablo_il_ve_kod(self):
        self.assertEqual(list(tablo_satirlari(TABLO)), [
            ("202012180", "DEVLET HAVA MEYDANLARI İŞLETMESİ GENEL MÜDÜRLÜĞÜ", "TEKNİKER",
             1, ["3366", "7300", "7322"], 1)])

    def test_merkezi_kadronun_ozel_kodunu_yok_sayma(self):
        i = Ilan("id", "osym", "Tekniker", "", il="Trabzon", resmi_kadro="Tekniker",
                 son_basvuru="2026-12-24", kadro_kodu="202012180", nitelik_kodlari=["3366", "7300"], kpss_yontemi="osym_siralama")
        siniflandir(i, P)
        self.assertFalse(bildirimlik(i, P))
        i.nitelik_kodlari = ["3249", "7300"]
        siniflandir(i, P)
        self.assertFalse(bildirimlik(i, P))
        i.nitelik_kodlari = ["3249", "3248"]
        siniflandir(i, P)
        self.assertTrue(bildirimlik(i, P))
        self.assertIn("P93 ile sıralama", ilan_mesaji(i, profil=P)[0])

    def test_saat_kilavuzdan(self):
        self.assertEqual(kapanis("Tercih işlemleri 17 Aralık 2026 tarihinde saat 14.45’te başlayacak ve "
                                 "24 Aralık 2026 tarihinde saat 23.59'da sona erecektir."), ("2026-12-24", "23:59"))

    @patch("src.sources.ek_kaynaklar.pdf_metni", return_value="Herhangi bir ön lisans mezunu olmak. KPSS şartı aranmaz.")
    @patch("src.sources.ek_kaynaklar.html_al", return_value=HTML(
        '<select id="city-dropdown"><option value="Trabzon" selected>Trabzon</option></select>'
        '<table><tr class="clickable-row" data-file-url="/medya/ornek.pdf" data-has-file="True">'
        '<td>24.12.2026 23:59</td><td>Trabzon Büro Personeli</td><td></td></tr></table>'))
    def test_iskur_resmi_pdf_ve_acik_kpss_yok(self, *_):
        i, = Iskur().getir(set())
        siniflandir(i, P)
        self.assertFalse(bildirimlik(i, P))
        self.assertIn("KPSS şartı aranmıyor", ilan_mesaji(i, profil=P)[0])
        self.assertEqual(i.son_basvuru, "2026-12-24")

    @patch("src.sources.ek_kaynaklar.html_al")
    def test_planlama_haberi_acik_kadro_sayilmaz(self, al):
        al.side_effect = [
            HTML('<a href="/TR-123/personel.html">38.000 Personel İstihdamına İlişkin Duyuru</a>'),
            HTML('<div class="content_link_active">Kılavuz hazırlanacak ve kamuoyuyla paylaşılacaktır.</div>')]
        i, = SaglikBakanligi().getir(set())
        siniflandir(i, P)
        self.assertFalse(bildirimlik(i, P))
        self.assertFalse(i.son_basvuru)

    @patch("src.sources.ek_kaynaklar.indir", return_value=b"User-agent: *\nDisallow: /belge/\n")
    @patch("src.sources.ek_kaynaklar.html_al")
    def test_toplayici_ozeti_delil_degil(self, al, indir):
        al.side_effect = [HTML('<a href="/ilan/42-deneme">Büro</a>'),
                          HTML('<p>KPSS şartı aranmaz.</p><a href="/belge/42">İlan belgesini aç</a>')]
        i, = KamuIlanKesif().getir(set())
        siniflandir(i, P)
        self.assertFalse(bildirimlik(i, P))
        self.assertFalse(i.metin)
        self.assertEqual(al.call_count, 2)

    @patch("src.sources.ek_kaynaklar.indir", return_value=b"User-agent: *\\nAllow: /\\n")
    @patch("src.sources.ek_kaynaklar.html_al")
    @patch("src.sources.ek_kaynaklar.KariyerKapisi._kamu_detayi")
    def test_toplayici_kariyer_kapisinin_kimligini_kullanir(self, detay, al, _):
        from src.models import make_id
        kimlik = "8b68c185-3965-4745-8d95-c855af9ef0ca"
        al.side_effect = [HTML('<a href="/ilan/42-deneme">Büro</a>'),
                          HTML(f'<a href="https://kariyerkapisi.gov.tr/IlanDetay?i={kimlik}">Kaynakta aç</a>')]
        detay.side_effect = [
            {"ilanBaslik": "Sözleşmeli Büro Personeli", "kurumAdi": "Resmî Kurum", "bitTarih": "2027-01-04T13:00:00"},
            [{"unvan": "Büro", "ilanMetni": "Herhangi bir ön lisans mezunu olmak. P93 en az 60 puan.",
              "kontenjanList": [{"il": "Trabzon", "kontenjan": 1}]}]]
        i, = KamuIlanKesif().getir(set())
        self.assertEqual(i.id, make_id("kariyerkapisi", kimlik))
        self.assertEqual(i.son_basvuru_saati, "13:00")
        self.assertTrue(i.alt_kadrolar)

    def test_yonlendirme_alan_siniri(self):
        self.assertTrue(url_izinli("https://media.iskur.gov.tr/belge.pdf", ("iskur.gov.tr",)))
        for url in ("http://iskur.gov.tr", "https://iskur.gov.tr.evil.example", "https://iskur.gov.tr@evil.example",
                    "https://www.iskur.gov.tr:8080"):
            self.assertFalse(url_izinli(url, ("iskur.gov.tr",)))
