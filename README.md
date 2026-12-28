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
- İŞKUR Kurumdışı ve e-Şube otomatik taramaya ve bildirimlere dahil değildir.
  Bu kaynaklar uçtan uca doğrulanana kadar canlıda kapalı kalır.
- Sağlık Bakanlığı YHGM'nin resmî alım/istihdam duyuruları okunur; henüz
  il ve başvuru bilgisi olmayan planlamalar bildirilmez.
- Kamu İlan Takip'in herkese açık Trabzon sayfası yalnızca keşif içindir.
  Toplayıcının özetinden puan, il ya da uygunluk kararı verilmez; sitedeki
  resmî asıl belge bağlantıları varsa belgeye gidilir.

### KPSS şartı olmayan kamu işçisi ilanları
- YHGM sürekli işçi ilanlarında resmî başvuru şartları ve il/meslek tablosu birlikte okunur. Trabzon kadroları kontenjanlarıyla ayrı değerlendirilir; başka mesleğin şartı aktarılmaz.
- Diğer resmî kaynaklardaki kamu işçisi ilanlarında açık KPSS'siz alım usulü, Trabzon görev yeri, açık son başvuru ve uygun kadro şartları aranır. İŞKUR doğrudan taraması hâlâ kapalıdır.
- Her akşam 20.13 civarında (Türkiye saati) Telegram'a tek özet gönderilir; boş tarama ve kaynak hataları ayrıdır. 20.47 ve 21.31 yedek çalışmaları vardır; başarılı teslim kaydından sonra tekrar gönderilmez. GitHub zamanlanmış işleri gecikebilir.
