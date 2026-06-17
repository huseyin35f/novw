# Nova Sesli Asistan

Nova, Python ile geliştirilmiş gelişmiş bir sesli ev asistanıdır. Groq API, Edge TTS ve SpeechRecognition kütüphanelerini kullanarak doğal dil işleme, konuşma tanıma ve metin-okuma (TTS) özellikleri sunar.

## Özellikler

- Sesli komutlarla etkileşim
- Türkçe dil desteği ve otomatik yazım düzeltme
- Uyanma kelimesi algılama ("hey nova", "ey nova", "nova")
- Metin-okuma (TTS) özelliği ve önbellekleme
- Hatırlatıcı yönetimi (ekleme, listeleme, iptal)
- Yapılacaklar listesi (todo) yönetimi
- Hafıza sistemi (bilgi kaydetme ve getirme)
- Işık kontrolü entegrasyonu
- Web araması yapma yeteneği
- Telegram bot entegrasyonu (mesaj gönderme, sesli mesaj işleme)
- Arka plan müziği çalma desteği
- Kullanıcı konuşurken araya girip kesme özelliği
- Detaylı hata ayıklama günlükleri

## Gereksinimler

- Python 3.x
- groq
- edge-tts
- SpeechRecognition
- pygame

Bağımlılıklar çalıştırma sırasında otomatik olarak yüklenir.

## Kurulum

1. Depoyu klonlayın:
   git clone <repo-url>
   cd <repo-dizini>

2. Ayarlar dosyasını yapılandırın:
   Proje ilk çalıştırıldığında ayarlar.json dosyası otomatik oluşturulur. Bu dosyadan API anahtarları, ses ayarları, Telegram yapılandırması ve diğer parametreleri düzenleyebilirsiniz.

3. Ortam değişkenlerini ayarlayın:
   GROQ_API_KEY ortam değişkenini ayarlamanız gerekmektedir.

## Kullanım

Programı başlatmak için:

python nova_fixed.py

Asistan uyanma kelimelerinden birini duyduğunda aktif hale gelir ve komutlarınızı bekler.

## Yapılandırma

Ayarlar ayarlar.json dosyasında tutulur:

- model: Kullanılan LLM modeli
- max_tokens: Maksimum token sayısı
- temperature: Cevap çeşitliliği
- tts_ses: TTS ses seçimi
- tts_rate: Konuşma hızı
- uyandirma: Uyanma kelimeleri listesi
- pi_host, pi_port: Işık kontrolü için Raspberry Pi bağlantı bilgileri
- telegram_bot_token, telegram_chat_id: Telegram bot yapılandırması
- debug_log: Hata ayıklama log dosyası

## Araçlar ve Komutlar

Nova aşağıdaki işlevleri yerine getirebilir:

- Saat ve tarih sorma
- Işık kontrolü
- Hatırlatıcı ekleme, listeleme, iptal etme
- Yapılacaklar listesine öğe ekleme, tamamlama, silme
- Bilgi hafızaya kaydetme ve getirme
- Güncel bilgi için web araması
- Telegram mesajı gönderme

## Log Dosyaları

Hata ayıklama bilgileri debug.log dosyasına kaydedilir. Log dosyası boyutu aşıldığında otomatik olarak yedeklenir.

## Lisans

Bu proje açık kaynak kodludur.