import unittest
from unittest.mock import Mock, patch

from src import sartlar, telegram
from src import main
from src.main import siralama
from src.matcher import siniflandir
from src.models import Ilan

PROFIL = {"ogrenim": "onlisans", "kpss": {"tur": "P93", "puan": "66,61"},
          "ehliyet": ["B"], "sertifikalar": [], "deneyim_yil": 0}
GENEL = "Herhangi bir ön lisans programından mezun olmak."
TABLO = ("23 KAMU TPAO KPSSP93 Sistem Destekçisi (Kod.212M) "
         "Bilgisayar Programcılığı ön lisans programından birinden mezun olmak, "
         "Asıl Şartlar: - Görüntü ve Ses Sistemleri sertifikasına sahip olmak, "
         "Tercih Sebebi: - B sınıfı sürücü belgesine sahip olmak. "
         "24 KAMU TPAO KPSSP93 Muhasebe Görevlisi (Kod.217M) "
         "Bilgisayar destekli muhasebe, muhasebe ön lisans programından birinden mezun olmak. "
         "Tercih Sebebi: B sınıfı sürücü belgesine sahip olmak.")

class EslesmeTest(unittest.TestCase):
    def test_ondalik_taban(self):
        self.assertTrue(sartlar.analiz(f"{GENEL} P93 en az 66,61 puan", PROFIL)["pozitif"])
        sonuc = sartlar.analiz(f"{GENEL} P93 en az 66,62 puan", PROFIL)
        self.assertTrue(any("66.62" in x for x in sonuc["karsilanmayan"]))

    def test_lisans_ele(self):
        sonuc = sartlar.analiz("Fakültelerin dört yıllık bilgisayar mühendisliği bölümünden mezun olmak.", PROFIL)
        self.assertIn("İlan dört yıllık mezuniyet istiyor", sonuc["karsilanmayan"])

    def test_sertifika_ve_kadro_ayrimi(self):
        sonuc = sartlar.analiz(TABLO, PROFIL, genel_baslik=True)
        self.assertTrue(any("Sertifika/belge zorunlu" in x for x in sonuc["karsilanmayan"]))
        self.assertTrue(any("bölüm listesinde" in x for x in sonuc["karsilanmayan"]))

    def test_tercih_ehliyet_engellemez_ve_puan_belirsiz(self):
        ilan = ("KPSSP93 Sistem Destekçisi (Kod.212T) Bilgisayar Programcılığı ön lisans "
                "programından birinden mezun olmak. Tercih Sebebi: D sınıfı sürücü belgesine sahip olmak.")
        sonuc = sartlar.analiz(ilan, PROFIL)
        self.assertFalse(sonuc["karsilanmayan"])
        self.assertIn("Taban puan okunamadı", sonuc["kontrol"])
        self.assertIn("Ehliyet tercih sebebi; zorunlu şart değil", sonuc["karsilanan"])

    def test_dhbt_ele(self):
        i = Ilan("1", "osym", "2026-KPSS Din Hizmetleri Alan Bilgisi (DHBT): Başvuruları", "")
        siniflandir(i, PROFIL)
        self.assertEqual(i.durum, "uygun_degil")

    def test_bilisim_onceligi(self):
        a = Ilan("a", "ilangov", "Büro personeli", "", durum="uygun")
        b = Ilan("b", "ilangov", "Bilgisayar işletmeni", "", durum="uygun")
        self.assertLess(siralama(b), siralama(a))

    def test_takip_gonderimi_kaydeder_ama_gecmisi_yeniden_gondermez(self):
        def ilan(id_, onceki):
            return Ilan(id_, "ilangov", "Bilgisayar işletmeni", "",
                        metin=GENEL + " P93 en az 60 puan", metin_surumu=2, bildirildi=onceki)
        eski, yeni = ilan("eski", True), ilan("yeni", False)
        kaynak = Mock(ad="ilangov")
        kaynak.getir.return_value = [yeni]
        durum = {"kurulum_tamam": True, "tohumlanan": ["ilangov"],
                 "kural_surumu": 3, "kaynaklar": {}}
        with patch.multiple(main, KAYNAKLAR=[kaynak], load_profile=Mock(return_value={
                **PROFIL, "unvan_anahtar_kelimeler": ["bilgisayar işletmeni"]}),
                load_db=Mock(return_value={"eski": eski}), load_durum=Mock(return_value=durum),
                save_db=Mock(), save_durum=Mock(), aksam_raporu=Mock()), patch("src.main.time.sleep"), \
                patch("src.telegram.gonder", return_value=123) as gonder:
            main.calistir()
        self.assertEqual(gonder.call_count, 1)
        self.assertEqual(yeni.telegram_mesaj_id, 123)
        self.assertIsNone(eski.telegram_mesaj_id)

    @patch("src.telegram._kimlik", return_value=("token-degil", "hedef-degil"))
    @patch("src.telegram.requests.post")
    def test_telegram_sadece_basari_mesaj_id_dondurur(self, post, kimlik):
        post.return_value = Mock(ok=True)
        post.return_value.json.return_value = {"ok": True, "result": {"message_id": 42}}
        self.assertEqual(telegram.gonder("deneme"), 42)
        post.return_value.json.return_value = {"ok": False}
        with self.assertRaises(RuntimeError):
            telegram.gonder("deneme")

if __name__ == "__main__":
    unittest.main()
