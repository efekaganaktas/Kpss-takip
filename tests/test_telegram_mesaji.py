import unittest
from src.models import Ilan
from src.telegram import ilan_mesaji


class TelegramMesajiTest(unittest.TestCase):
    def test_kisa_duzen_ve_ondalik_puan(self):
        i = Ilan("1", "ilangov", "Örnek Üniversite & Birim", "https://example.org/ilan",
                 il="Ankara", son_basvuru="2026-12-29", durum="uygun",
                 karsilanan=["Uygun kadro: Büro personeli", "Taban puan 70.5 (sende 72.25)"])
        metin, buton = ilan_mesaji(i, profil={"kpss": {"tur": "P93", "puan": 72.25}})
        self.assertIn("Üniversite &amp; Birim", metin)
        for bilgi in ("Büro personeli", "Ankara", "P93 taban: 70,5", "Senin puanın: 72,25", "29.12.2026"):
            self.assertIn(bilgi, metin)
        self.assertLessEqual(len(metin.splitlines()), 7)
        self.assertEqual(buton[0][1], i.url)

    def test_belirsizlik_gosterilir_ve_notlar_sinirlanir(self):
        i = Ilan("1", "kariyerkapisi", "Üniversite alımı", "https://example.org/ilan",
                 kontrol=["Taban puan okunamadı", "Diploma", "Sertifika", "Deneyim"])
        metin, _ = ilan_mesaji(i, "Son gün", profil={"kpss": {"tur": "P93", "puan": 72.25}})
        self.assertIn("Uygunluk doğrulanmadı", metin)
        self.assertIn("P93 taban: Doğrulanmadı", metin)
        self.assertIn("İlandan kontrol et", metin)
        self.assertIn("Diploma", metin)
        self.assertIn("Sertifika", metin)
        self.assertNotIn("Deneyim", metin)

    def test_osym_duyurusundan_kadro_uydurulmaz(self):
        i = Ilan("1", "osym", "KPSS tercih kılavuzu", "https://example.org/ilan")
        self.assertIn("ÖSYM duyurusu; kadro kılavuzda", ilan_mesaji(i)[0])
