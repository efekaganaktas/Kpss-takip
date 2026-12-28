import hashlib
from dataclasses import dataclass, field


METIN_SURUMU = 4   # ilan metninin nasıl alındığı değişince artır: eski kayıtların metni yeniden çekilir


def make_id(kaynak: str, anahtar: str) -> str:
    return hashlib.sha1(f"{kaynak}|{anahtar}".encode("utf-8")).hexdigest()[:16]


@dataclass
class Ilan:
    id: str
    kaynak: str
    baslik: str
    url: str
    kurum: str = ""
    il: str = ""
    son_basvuru: str = ""          # ISO: YYYY-MM-DD
    basvuru_kanali: str = ""
    basvuru_url: str = ""
    kategori: str = ""
    yayin_tarihi: str = ""
    ozet: str = ""
    metin: str = ""                # ilanın tam metni (şart ayrıştırma için)
    metin_surumu: int = 0
    resmi_kadro: str = ""
    kadro_kodu: str = ""
    nitelik_kodlari: list = field(default_factory=list)
    kpss_yontemi: str = ""  # osym_siralama | aranmiyor | varsayılan puan eşiği
    son_basvuru_saati: str = ""  # Türkiye saati, yalnızca resmî kaynak belirtiyorsa
    alt_kadrolar: list = field(default_factory=list)  # Kariyer Kapısı: (unvan, şart metni, iller)
    kamu_isci_belgeli: bool = False  # Resmî ve ayrı kadro satırından doğrulandı
    kontenjan: int | None = None
    notlar: list = field(default_factory=list)
    telegram_gonderim: str = ""
    gorsel: str = ""               # ilan metni görselse görsel adresi
    tekrar_of: str = ""            # başka kaynakta aynı ilan varsa onun id'si
    durum: str = "kontrol"         # uygun | kontrol | uygun_degil
    karsilanan: list = field(default_factory=list)
    kontrol: list = field(default_factory=list)
    karsilanmayan: list = field(default_factory=list)
    ilk_gorulme: str = ""
    bildirildi: bool = False
    telegram_mesaj_id: int | None = None  # Yalnızca doğrudan gönderim başarılıysa
    hatirlatma_3: bool = False
    hatirlatma_1: bool = False
