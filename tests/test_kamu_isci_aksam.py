import datetime as dt
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from src.config import load_profile
from src.main import aksam_raporu, bildirimlik
from src.matcher import siniflandir
from src.models import Ilan
from src.sources.saglik_isci import isci_kadrolari
from src.sources.base import KaynakHatasi
from src.telegram import ilan_mesaji

# 22 Aralık YHGM belgesinin 8 ve 9. sayfalarından ayrılmış satır yapısı.
TABLO = """S.N. ÇALIŞTIRILACAĞI İLİ ÜNVANI MESLEK ADI ÖĞRENİM DÜZEYİ ÖZEL ŞARTLAR

111    TRABZON SOSYALLEŞTİRME BÖLGESİ     SÜREKLİ İŞÇİ   KLİNİK DESTEK ELEMANI (HASTANE)     77     ORTAÖĞRETİM
       SAĞLIK HİZMETLERİ ALANI - HEMŞİRE YARDIMCILIĞI DALININ BİRİNDEN MEZUN OLMAK.

112    TRABZON SOSYALLEŞTİRME BÖLGESİ     SÜREKLİ İŞÇİ   GÜVENLİK GÖREVLİSİ (SİLAHSIZ)      102    ÖNLİSANS
       ÖZEL GÜVENLİK KİMLİK KARTINA SAHİP OLMAK.

       EN AZ 5 YILLIK İLKOKUL
113    TRABZON SOSYALLEŞTİRME BÖLGESİ     SÜREKLİ İŞÇİ   TEMİZLİK GÖREVLİSİ                 523    EN AZ 5 YILLIK İLKOKUL MEZUNU OLMAK.

114    UŞAK SOSYALLEŞTİRME BÖLGESİ     SÜREKLİ İŞÇİ   TEMİZLİK GÖREVLİSİ                 24    EN AZ 5 YILLIK İLKOKUL MEZUNU OLMAK.
"""
KOSUL = """İŞKUR başvuruları il düzeyinde alınır. Doğrudan noter kurası ile belirlenir.
BAŞVURU ŞARTLARI 1. 18 yaşını tamamlamış olmak. 2. 40 yaşını doldurmamış olmak.
7. Güvenlik görevlisi için ek şartlar."""
KAPAK = "Başvurular 22/12/2026 – 28/12/2026 tarihleri arasında alınır."
PROFIL = {"ogrenim":"onlisans", "yas":23, "bolum":"Bilgisayar Programcılığı", "sertifikalar":[],
          "il_tercih":["Trabzon"],"yalnizca_tercih_edilen_il":True,"kpss":{"tur":"P93","puan":66.61}}

class KamuIsciAksamTest(unittest.TestCase):
    def test_saglik_pdf_kadro_ayri_ve_trabzon(self):
        a = isci_kadrolari("https://yhgm.saglik.gov.tr/ilan", "2026-12-22", KAPAK, TABLO, KOSUL)
        self.assertEqual([x.kontenjan for x in a], [77,102,523])
        for i in a: siniflandir(i, PROFIL)
        gecer = [i for i in a if bildirimlik(i, PROFIL)]
        self.assertEqual(len(gecer), 1)
        self.assertEqual(gecer[0].kontenjan, 523)
        self.assertIn("KPSS şartı aranmıyor", ilan_mesaji(gecer[0], profil=PROFIL)[0])
        self.assertIn("Kontenjan:</b> 523", ilan_mesaji(gecer[0], profil=PROFIL)[0])
        self.assertFalse(bildirimlik(a[0], PROFIL)); self.assertFalse(bildirimlik(a[1], PROFIL))

    def test_kura_kaniti_ve_tablo_zorunlu(self):
        with self.assertRaises(KaynakHatasi):
            isci_kadrolari("https://yhgm.saglik.gov.tr/ilan", "2026-12-22", KAPAK, TABLO, "İŞKUR il düzeyinde")
        with self.assertRaises(KaynakHatasi):
            isci_kadrolari("https://yhgm.saglik.gov.tr/ilan", "2026-12-22", KAPAK, "TRABZON", KOSUL)

    def test_resmi_tek_kadro_ve_gorev_yeri(self):
        i=Ilan("abc","ilangov","Sürekli İşçi Temizlik Görevlisi", "https://www.ilan.gov.tr/ilan/abc", il="Trabzon",
               son_basvuru="2027-01-20",metin="Görev yeri: Trabzon. En az ilkokul mezunu olmak. KPSS şartı aranmaz.")
        siniflandir(i, PROFIL); self.assertTrue(bildirimlik(i, PROFIL))
        i.il="Ankara"; self.assertFalse(bildirimlik(i, PROFIL))
        i.il="Trabzon"; i.metin="Başvuru adresi Trabzon. En az ilkokul mezunu olmak. KPSS şartı aranmaz."
        siniflandir(i, PROFIL); self.assertFalse(bildirimlik(i, PROFIL))
        i.metin="Görev yeri Trabzon. En az ilkokul mezunu olmak. KPSS şartı aranmaz. MYK belgesine sahip olmak."
        siniflandir(i, PROFIL); self.assertFalse(bildirimlik(i, PROFIL))

    @patch("src.telegram.gonder",return_value=10)
    def test_aksam_bir_kez_ve_bos_ilan(self, gonder):
        tz=ZoneInfo("Europe/Istanbul")
        durum={"kaynaklar":{"saglik":{"ok":True}}}
        self.assertFalse(aksam_raporu({},durum,PROFIL,dt.datetime(2026,12,28,19,59,tzinfo=tz)))
        self.assertTrue(aksam_raporu({},durum,PROFIL,dt.datetime(2026,12,28,20,13,tzinfo=tz)))
        self.assertIn("uygun yeni ilan bulunmadı",gonder.call_args.args[0]); self.assertEqual(durum["aksam_raporu"],"2026-12-28")
        self.assertFalse(aksam_raporu({},durum,PROFIL,dt.datetime(2026,12,28,21,31,tzinfo=tz)))
        self.assertEqual(gonder.call_count,1)
        self.assertTrue(aksam_raporu({},durum,PROFIL,dt.datetime(2026,12,29,20,13,tzinfo=tz)))

    @patch("src.telegram.gonder",side_effect=[RuntimeError,10])
    def test_hata_yeniden_denenir_ve_kaynak_eksigi_yazilir(self,gonder):
        durum={"kaynaklar":{"saglik":{"ok":False},"osym":{"ok":True}}}
        simdi=dt.datetime(2026,12,28,20,13,tzinfo=ZoneInfo("Europe/Istanbul"))
        self.assertFalse(aksam_raporu({},durum,PROFIL,simdi));self.assertNotIn("aksam_raporu",durum)
        self.assertTrue(aksam_raporu({},durum,PROFIL,simdi));self.assertIn("Sonuç eksik olabilir",gonder.call_args.args[0])
        self.assertNotIn("uygun yeni ilan bulunmadı",gonder.call_args.args[0])
