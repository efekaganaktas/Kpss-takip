# KPSS Memur Alım Takip

Kamu ilanlarını tarar, profiline uyanları Telegram'dan bildirir.
Kurulum adımları sohbette anlatıldı. Gerekli Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, PROFIL_YAML.

Telegram yalnızca görev yeri Trabzon olarak belirtilen ve botun temel profil
eşleşmesini doğruladığı kadroları gönderir. Belirsiz ilanlar kayıtta kalır;
şehir doğrulanmadığı sürece genel ÖSYM duyuruları da bildirilmez.
Kariyer Kapısı alt kadroları ve kontenjan illeri ayrı değerlendirilir.

### Kaynak kapsamı
- Kariyer Kapısı ve ilan.gov.tr kurum ilanlarını okumaya devam eder.
- ÖSYM'nin merkezî yerleştirme duyurularından resmî ön lisans tablosu okunur:
  Trabzon satırları, kadro kodları, nitelik kodları ve tercih kapanış saati ayrı
  tutulur. Doğrulanmamış özel kodlar varsa bildirim gönderilmez.
- İŞKUR'un Trabzon filtreli Kurumdışı Kamu İşçi Alım İlanları bölümündeki
  resmî belgeler okunur. Ayrı e-Şube kamu listesi ve görüntü tabanlı PDF'ler
  için eksiksiz otomatik kapsama garantisi yoktur.
- Sağlık Bakanlığı YHGM'nin resmî alım/istihdam duyuruları okunur; henüz
  il ve başvuru bilgisi olmayan planlamalar bildirilmez.
- Kamu İlan Takip'in herkese açık Trabzon sayfası yalnızca keşif içindir.
  Toplayıcının özetinden puan, il ya da uygunluk kararı verilmez; sitedeki
  resmî asıl belge bağlantıları varsa belgeye gidilir.
