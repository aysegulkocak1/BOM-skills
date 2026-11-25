# Kargo ücretlerini öğrenmek

Kargo, optimizasyonun bir parçasıdır. Bir mağazanın eşik altı kargo ücreti bilinmiyorsa optimizer varsayılan ücreti kullanır (`known_stores.yaml` → `defaults.shipping_fee_assumed`). Bu varsayım yalnızca o mağaza planda **kargo ödeyerek** kullanılıyorsa sonucu etkiler. Optimizer bu mağazaları `probe_stores` olarak listeler; **yalnızca onların** ücretini öğren.

## Nereden öğrenilir (sırayla)
1. **`assets/known_stores.yaml`:** önceki çalışmalarda öğrenilenler. `shipping_fee_source` ve `last_verified` alanlarına bak.
2. **Mağazanın "teslimat koşulları", "kargo", "SSS" sayfası:** az sayıda mağaza ücreti yazar (ör. Robo90: sabit 100 TL).
3. **Sepet yoklaması (Chrome ile):**
   1. Kendi açtığın sekmede, o mağazanın planda yer alan ucuz bir ürününün sayfasını aç.
   2. "Sepete Ekle"ye tıkla. İstersen `assets/collector.js` içeriğini çalıştırıp `__tbt.addToCart()` çağır.
   3. Sepet sayfasına git: sayfadaki sepet simgesi/linki ya da `__tbt.cartUrls("<platform>")` adresleri.
   4. "Kargo Ücreti" satırını oku (`__tbt.cartShipping()` → `hits[0].fee`). "1.500 TL üzeri ücretsiz", "X TL daha ekle" gibi banner metinleri ücret **değildir**.
   5. **Eklediğin ürünü sepetten çıkar.** Kullanıcının tarayıcısı ve sepeti bulduğun gibi kalmalı. Ödeme ve adres adımına geçme, bilgi girme.
4. **Kullanıcıya sor:** "Sipariş verirken sepette gördüğün kargo ücretini yazarsan kayda ekleyeyim."

Bazı mağazalar kargoyu yalnızca adres girildikten sonra gösterir (2026-11 canlı testinde Elektronikport ve SAMM). Bunlarda ücret varsayım kalır; `known_stores.yaml`'ın `notes` alanında yazar.

## Bulunan ücreti uygulama
- Çalışmayı yeniden çöz: `optimize_cart.py ... --fee robotistan.com=149`. Mağaza kimliği alan adıdır.
- Kayda işle:
  - **Claude Code:** `assets/known_stores.yaml`'da `shipping_fee`, `shipping_fee_source` ("sepet sayfası <tarih>") ve `last_verified` alanlarını güncelle. Ya da ajanın teklif dosyasındaki `stores` bölümüne yazıp `merge_offers.py --update-known` çalıştır.
  - **claude.ai:** skill dosyaları salt okunurdur. `--fee` ile çalış ve kullanıcıya kayda eklenecek satırı söyle.

## Raporlama
Optimizer, ücreti varsayım olan her mağaza için başa baş ücreti verir (`sensitivity`). Örnek: "X'in kargosu 160 TL'yi geçerse B planı daha ucuz." Gerçek ücret bu eşikten uzaksa karar değişmez; bunu kullanıcıya açıkça söyle.

2026-11-25 sepet yoklamasında görülen ücretler: Robotistan 149, Direnc 144, Motorobit 137, Robolink 119, Robo90 100 TL.
