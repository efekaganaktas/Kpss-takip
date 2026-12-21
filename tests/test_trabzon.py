import datetime as dt
import os
import unittest
from unittest.mock import Mock, patch

from src.config import load_profile
from src.main import bildirimlik, degerlendir, hatirlatmalar
from src.models import Ilan
from src.sources.kariyerkapisi import KariyerKapisi

P = {"ogrenim": "onlisans", "kpss": {"tur": "P93", "puan": 66.61},
     "sertifikalar": [], "il_tercih": ["Trabzon"], "yalnizca_tercih_edilen_il": True,
     "unvan_anahtar_kelimeler": ["sözleşmeli personel", "büro"]}
GENEL = "Herhangi bir ön lisans programından mezun olmak."
GUVENLIK = (GENEL + " Geçerli özel güvenlik görevlisi kartına sahip olmak. "
            "2026 yılı KPSS Sınavından (P93) en az 70 (yetmiş) puan almış olmak. "
            "170 cm'den kısa olmamak.")
BURO = GENEL + " KPSS (P93) en az 60 (altmış) puan almış olmak."


class TrabzonTest(unittest.TestCase):
    def test_iki_kaynakta_trabzon_guvenlik_elendi(self):
        a = Ilan("a", "ilangov", "Trabzon Üniversitesi Sözleşmeli Personel Alım İlanı", "",
                 il="Trabzon", metin="2026TRÜ201 Koruma ve Güvenlik Görevlisi (Erkek) 4 Ön Lisans P93 " + GUVENLIK)
        b = Ilan("b", "kariyerkapisi", a.baslik, "", alt_kadrolar=[["Güvenlik", GUVENLIK, ["TÜRKİYE GENELİ"]]])
        for i in (a, b):
            degerlendir(i, P, {})
            self.assertEqual(i.durum, "uygun_degil")
            self.assertIn("Taban puan 70 > senin puanın 66.61", i.karsilanmayan)
            self.assertIn("Geçerli özel güvenlik görevlisi kartı zorunlu", i.karsilanmayan)
            self.assertFalse(bildirimlik(i, P))

    def test_alt_kadro_sehir_ve_puani_karistirilmaz(self):
        i = Ilan("x", "kariyerkapisi", "Sözleşmeli Personel İlanı", "", alt_kadrolar=[
            ["Büro", BURO, ["İzmir"]], ["Güvenlik", GUVENLIK, ["Trabzon"]]])
        degerlendir(i, P, {})
        self.assertFalse(bildirimlik(i, P))
        i.alt_kadrolar += [["Büro", BURO, ["TRABZON"]]]
        degerlendir(i, P, {})
        self.assertFalse(bildirimlik(i, P))
        i.son_basvuru = "2027-01-04"
        self.assertTrue(bildirimlik(i, P))
        self.assertEqual(i.il, "TRABZON")
        self.assertIn("Uygun kadro: Büro", i.karsilanan)

    def test_iskur_tarama_ve_bildirim_kapali(self):
        from src.sources import KAYNAKLAR
        for kaynak in ("iskur", "iskur_esube"):
            self.assertNotIn(kaynak, {x.ad for x in KAYNAKLAR})
            ilan = Ilan("x", kaynak, "Büro", "", il="Trabzon", durum="uygun", son_basvuru="2027-01-04")
            self.assertFalse(bildirimlik(ilan, P))

    def test_guvenlik_karti_puandan_bagimsiz_sart(self):
        i = Ilan("x", "kariyerkapisi", "Sözleşmeli Personel İlanı", "", alt_kadrolar=[
            ["Güvenlik", GUVENLIK.replace("70 (yetmiş)", "60 (altmış)"), ["Trabzon"]]])
        degerlendir(i, P, {})
        self.assertIn("Geçerli özel güvenlik görevlisi kartı zorunlu", i.karsilanmayan)

    def test_hatirlatmalar_yalniz_dogrulanmis_trabzon(self):
        def kayit(sehir, durum="uygun", kaynak="ilangov"):
            return Ilan(sehir, kaynak, "Büro", "", il=sehir, durum=durum, son_basvuru="2027-01-04")
        db = {j: i for j, i in enumerate([kayit("Trabzon"), kayit("Ankara"), kayit("Trabzon", "kontrol"),
                                        kayit(""), kayit("", kaynak="osym"), kayit("Trabzon/İzmir")])}
        self.assertEqual([i.il for i, *_ in hatirlatmalar(db, dt.date(2027, 1, 3), P)], ["Trabzon"])

    def test_kaynak_detayi_bicim_ve_tarih(self):
        kk = KariyerKapisi()
        kk._kamu_detayi = Mock(side_effect=[[
            {"unvan": "Büro", "ilanMetni": "[b]" + BURO + "[/b]",
             "kontenjanList": [{"il": "Trabzon", "kontenjan": 1}, {"il": "Ankara", "kontenjan": 0}]}
        ], {"bitTarih": "2027-01-04T13:00:00"}])
        i = Ilan("x", "kariyerkapisi", "Sözleşmeli Personel İlanı", "")
        kk._zenginlestir(i, "uuid")
        self.assertEqual(i.alt_kadrolar, [["Büro", BURO, ["Trabzon"]]])
        self.assertEqual(i.son_basvuru, "2027-01-04")

    @patch.dict(os.environ, {"PROFIL_YAML": "il_tercih: [Ankara]\nkpss: {puan: 66.61}"})
    def test_canli_profilde_sadece_il_filtrelenir(self):
        p = load_profile()
        self.assertEqual(p["il_tercih"], ["Trabzon"])
        self.assertTrue(p["yalnizca_tercih_edilen_il"])
        self.assertEqual(p["kpss"]["puan"], 66.61)


if __name__ == "__main__":
    unittest.main()
