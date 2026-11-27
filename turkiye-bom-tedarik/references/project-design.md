# Proje tasarımı ve malzeme seçimi

Kullanıcı hazır bir parça listesi **vermez**; projeyi anlatır. Hangi parçaların kullanılacağına sen karar verirsin ve BOM'u bu tasarımdan üretirsin. Seçimlerin mühendislik gerekçesi olmalı ve Türkiye'de kolay bulunan parçalara öncelik vermelisin.

## A. Gereksinimleri netleştir (soru sor, tahmin etme)
Kullanıcının anlatımında eksik olanları **tek seferde, kısa bir soru listesiyle** sor. Cevabı tasarımı değiştirmeyecek soruları sorma.

| Konu | Örnek soru |
|---|---|
| Amaç ve başarı ölçütü | Ne yapacak? Ne kadar hızlı, hassas, uzun süre? |
| Adet | Kaç tane yapılacak? Prototip mi, seri mi? |
| Güç | Prize mi bağlı, pille mi çalışacak? Kaç saat çalışmalı? |
| Ortam | İç/dış mekân, su, toz, sıcaklık, titreşim? |
| Boyut ve ağırlık sınırı | Kutu veya şase ölçüsü, taşınabilirlik |
| Arayüz | Ekran, buton, telefon/Wi-Fi/Bluetooth kontrolü? |
| Beceri ve araç | Lehim yapabiliyor mu? SMD mi, modül mü? 3D yazıcı var mı? |
| Bütçe ve kalite | Toplam bütçe? Orijinal mi, klon kabul mü? |
| Elde olanlar | Elinde hangi kart, sensör, adaptör var? |

Kullanıcı "sen karar ver" derse makul varsayımı seç ve `design.assumptions` alanına yaz.

## B. Sistemi tasarla
1. **Blok diyagram:** güç → kontrol → sürüş/eyleyici → algılama → arayüz → bağlantı. Her blok için gereken işlevi yaz.
2. **Hesaplar (yazılı ve sayılarla):**
   - **Güç bütçesi:** her tüketicinin gerilim ve akımı (tepe ve ortalama). Besleme kaynağının akımı ≥ 1,3 × tepe toplam. Pilde çalışma süresi = kapasite × 0,8 / ortalama akım.
   - **Gerilim seviyeleri:** 3,3 V / 5 V lojik uyumu. Seviye dönüştürücü gerekiyor mu? Regülatörde ısınma: (Vin − Vout) × I.
   - **Motor:** gereken tork veya hız (kaldırılan yük, sürtünme, ivme) × 1,5–2 güvenlik payı. Sürücü akımı ≥ motor faz akımı.
   - **MCU:** gereken pin sayısı (dijital, ADC, PWM, I2C/SPI/UART), bellek ve kablosuz ihtiyacı. Pin tablosu çıkar ve çakışmaları kontrol et (aynı I2C adresi, boot pinleri).
   - **Bağlantı:** kablo kesiti akıma göre; konnektör tipi ve sayısı.
3. **Parça seçimi kuralları:**
   - Türkiye'de yaygın satılan **modül ve standart parçaları** tercih et (Arduino/ESP32 kartları, A4988/TMC2209, LM2596/MP1584 buck, NEMA17, SG90/MG996R, HC-SR04, MPU6050, BME280…). Egzotik parça seçersen bulunamama riski yüksek.
   - Kullanıcı lehim yapamıyorsa SMD çıplak entegre değil, hazır modül seç.
   - Her parçada bir **alternatif** düşün (`alternatives`). Fiyat toplamada asıl parça bulunamazsa ona geçilir.
   - Unutulanları ekle: güç anahtarı, sigorta, DC jak, kablolar ve konnektörler, header, pull-up dirençleri, decoupling kondansatörleri, montaj vidaları (kullanıcı isterse), programlama kablosu.
4. **Çapraz kontrol:** her parçanın gerilim ve akımı güç bloğuyla, lojik seviyesi MCU ile, fiziksel boyutu mekanikle uyumlu mu? Uyumsuzluk varsa düzelt.

**Claude Code'da çok ajanlı çalışma:** proje büyükse (≥ 4 alt sistem veya ≥ 25 kalem) her alt sistem için paralel bir alt ajan başlat. Örnek: "güç ve batarya", "motor ve sürücü", "algılama", "kontrol ve haberleşme". Her ajana A'daki gereksinimleri ve diğer blokların arayüzünü (gerilim, haberleşme) ver; kendi bloğunun parçalarını, hesaplarını ve gerekçelerini JSON olarak döndürsün. Ardından ayrı bir **gözden geçirme ajanı** birleşik listeyi uyumluluk açısından denetlesin: gerilim, akım, pin ve I2C adresi çakışması, eksik bağlantı parçası. Birleştirme ve son karar sende.

## C. Kullanıcıya sun ve onay al
Kısa bir tasarım özeti göster:
- blok diyagram (metin),
- ana parçalar ve **neden seçildikleri** (1 cümle),
- güç bütçesi tablosu,
- varsayımlar ve açık sorular.

Kullanıcı onaylayınca fiyat toplamaya geç. Değişiklik isterse tasarımı güncelle.

## D. bom.json yaz
```json
{
  "project": "2 eksenli çizim robotu",
  "boards": 1,
  "design": {
    "summary": "ESP32 + 2× NEMA17 (A4988) + SG90 kalem servosu, 12 V 3 A adaptör",
    "requirements": ["A4 alan", "±0,2 mm tekrarlanabilirlik", "Wi-Fi ile G-code"],
    "assumptions": ["prizden beslenir", "kullanıcı lehim yapabiliyor"],
    "power_budget": [{"load": "2× NEMA17", "v": 12, "a_peak": 3.4, "a_avg": 1.5}, {"load": "ESP32", "v": 5, "a_peak": 0.5}],
    "notes": "Motor akımı sürücüde 1,2 A'e ayarlanmalı (ısınma)."
  },
  "lines": [
    {"line_id": "L01", "name": "Step motor NEMA17 40 mm 1.7 A", "category": "motor", "subsystem": "sürüş",
     "qty_total": 2, "priority": "critical", "search_terms": ["nema17", "17hs4401"],
     "must_match": ["nema ?17|17hs"], "specs": {"govde": "40 mm", "akim": "1.7 A", "kablo": "dahil"},
     "why": "kayış tahrikli eksen için ~0,4 Nm yeterli; 40 mm gövde 0,42 Nm verir",
     "alternatives": ["NEMA17 48 mm (daha fazla tork, daha pahalı)"]}
  ]
}
```

| Alan | Anlamı |
|---|---|
| `unit` | Ölçü birimi: `adet` (varsayılan), `m` (kablo, hortum, şerit LED), `g`/`kg` (filament, lehim). |
| `qty_total` | `unit` cinsinden toplam ihtiyaç: kart sayısı × adet + yedek. Metreyle satılan malzemede metre (ör. 2 m hortum → `unit: "m"`, `qty_total: 2`). Kolay bozulanlara (sürücü, IMU, buck, MOSFET) +1, kuruşluk pasiflere +%20. Pasifleri paket olarak düşün. |
| `priority` | `critical`: pahalı veya kritik kalemler (motor, MCU, sürücü, sensör, güç). Tüm mağazalarda aranır. `normal`: orta fiyatlı. `cheap`: pasif, header, jumper; yalnızca ana sepet mağazalarında aranır. |
| `search_terms` | **İlk terim kısa ve ayırt edici:** model kodu veya 1-2 kelime (`"a4988"`, `"nema17"`, `"10k direnç"`). Mağaza içi aramalar uzun sorgularda sık sık 0 sonuç döndürür. |
| `must_match` | Başlıkta geçmesi gereken regex parçaları. Fazla dar tutma (`"nema ?17|17hs"` iyi). Sayılarda önüne rakam gelmesini engelle: `"(?<![0-9.])10 ?k"` (yoksa 910K'yı da yakalar). |
| `why` | Seçim gerekçesi. Excel'de kullanıcıya gösterilir. |
| `alternatives` | Asıl parça bulunamazsa veya pahalıysa kullanılabilecek muadiller |

`python S/scripts/schemas.py validate bom W/bom.json` hatasız geçmeli.

## E. Bulunabilirlik döngüsü
Fiyat toplamadan sonra (`lines_without_offers` veya yalnızca `caveat` teklifi olan kalemler) **tasarıma dön**:
1. `alternatives` listesindeki muadili dene: `search_terms` ve `must_match`'i güncelle, yalnızca o kalem için bir araştırma ajanı daha çalıştır.
2. Muadil tasarımı etkiliyorsa (farklı gerilim, pin, boyut) bağlı parçaları da güncelle ve kullanıcıya söyle.
3. Hiçbiri yoksa kullanıcıya yurt dışı sipariş veya tasarım değişikliği seçeneklerini sun.
