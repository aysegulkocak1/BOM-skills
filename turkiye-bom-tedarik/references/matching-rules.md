# Teknik uyum (eşleştirme) kuralları

Araştırma ajanı her ürünü sayfasını okurken sınıflandırır ve teklif dosyasında `match` + `reason` alanlarına yazar (`references/price-research.md`). Uyumsuz ürünler dosyaya **yazılmaz**.

```json
{"match": "exact", "reason": "başlık: '17HS4401 NEMA17 1.7A 40mm' — gövde 40 mm, akım 1.7 A, kablo dahil yazıyor"}
{"match": "equivalent", "pack_qty": 10, "reason": "'10 Adet 10K 1/4W' — paket 10'lu, THT"}
{"match": "caveat", "reason": "gövde 34 mm (daha düşük tork); kablo ayrı satılıyor"}
```

## Sınıflar
- **exact**: Aynı parça; model veya MPN aynı, kritik özellikler aynı.
- **equivalent**: Farklı marka veya klon, ama BOM'daki `specs`'i karşılıyor ya da aşıyor. Örnekler: Arduino Nano klon (kullanıcı orijinal istemediyse), aynı değer ve güçte direnç.
- **caveat**: İşe yarar ama kullanıcının bilmesi gereken bir fark var. Optimizasyona girmez, Excel'deki "Alternatifler" sayfasında gösterilir.
- **(yazma)**: Farklı parça, aksesuar (kablo, braket, shield) veya kit içinde parça. Bunlar teklif dosyasına girmez.

## Sert kurallar
Bunlardan biri tutmuyorsa `exact`/`equivalent` verilemez (`caveat` ya da hiç yazma):

| Konu | Kural |
|---|---|
| Kılıf | DIP ≠ SMD; 0805 ≠ 1206; TO-220 ≠ TO-92 |
| Gerilim | Röle ve modül besleme gerilimi aynı olmalı (5 V röle ≠ 12 V röle). Kondansatörde gerilim değeri ≥ BOM. |
| Lojik seviye | 3.3 V MCU ile 5 V'luk sensör, seviye dönüştürücü yoksa `caveat` |
| Akım/güç | Sürücü akımı ≥ motor akımı. Direnç gücü ≥ BOM (1/2 W, 1/4 W yerine kabul edilir; tersi kabul edilmez). |
| Motor | NEMA boyutu aynı; gövde boyu farklıysa (34/40/48 mm) `caveat`; mil çapı aynı |
| Arayüz | I2C ≠ SPI ≠ UART modül versiyonları (aynı sensörün farklı kartları) |
| Ayarlı/sabit | "Ayarlanabilir buck" ile "5 V sabit buck" farklıdır |
| Kit/set | "... kiti", "set", "x adet + y" başlıkları: içerik BOM'dan fazlaysa `caveat` ve fark kadar değer |

## Paket adedi
- `pack_qty`'yi sen yaz. Yazmazsan `merge_offers.py` başlıktan tahmin eder; bu tahmin yanılabilir.
- "40'lı header", "8'li röle", "10'lu klemens" **pin veya kanal sayısıdır**, paket değildir. Paket adedi 1'dir.
- "100 adet", "10'lu paket", "5'li set" pakettir. Fiyat paketin fiyatıdır; optimizer gereken paket sayısını kendisi hesaplar.

## Belirsizlikte
Başlık özelliği göstermiyorsa (ör. motor gövde boyu yazmıyor) ürün sayfasındaki teknik özellikleri oku. Hâlâ belirsizse `caveat` ver ve gerekçeye "sayfada belirtilmemiş" yaz. Tahminle `exact` verme.

## Gerekçe yazımı
Gerekçede başlıktan veya sayfadan **alıntı** olsun ve hangi kritik özelliği kontrol ettiğini söyle. Bu gerekçeler Excel'deki "Teklifler" sayfasında kullanıcıya gösterilir.
