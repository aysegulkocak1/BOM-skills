# Ajan görevleri (Claude Code: Agent aracı; claude.ai: aynı adımları sırayla kendin yap)

Alt ajanlar sohbet geçmişini görmez. Gereken her şeyi isteme (prompt) koy: proje özeti, ilgili kalemler, dosya yolları ve hangi referansı okuyacakları. Skill dizinini `S`, çalışma klasörünü `W` ile gösteriyoruz. İstemde ikisinin de **mutlak yolunu** ver.

## 1. Alt sistem tasarımcısı (adım 1; büyük projede, alt sistem başına bir ajan, paralel)
```
Sen bir elektronik tasarım mühendisisin. Proje: <kullanıcının anlatımı + netleşen gereksinimler>.
Alt sistemin: <ör. "güç ve batarya">. Diğer alt sistemlerle arayüz: <gerilim hatları, haberleşme, konnektör>.
Önce <S>/references/project-design.md dosyasının B bölümünü oku.
Görev: bu alt sistem için gereken parçaları seç; hesapları sayılarla yap (akım, gerilim, tork, ısınma);
Türkiye'de yaygın satılan modülleri tercih et; her parçaya gerekçe ve bir muadil yaz.
Unutulan bağlantı parçalarını (kablo, konnektör, sigorta) ekle.
Dönüş: JSON {"subsystem", "calculations": [...], "lines": [bom.json satırları: name, category, subsystem,
qty_total, priority, search_terms, must_match, specs, why, alternatives]}. Fiyat araştırma yapma.
```

## 2. Tasarım gözden geçiricisi (adım 1, alt sistemler birleştikten sonra)
```
Aşağıdaki birleşik parça listesini ve güç bütçesini uyumluluk açısından denetle: <liste>.
Kontrol: gerilim seviyeleri (3,3/5/12 V), besleme akımı ≥ 1,3 × tepe, sürücü akımı ≥ motor akımı,
MCU pin sayısı ve çakışmaları (I2C adresleri, boot pinleri, ADC2+Wi-Fi), eksik bağlantı parçaları,
adetler (kart sayısı + yedek). Dönüş: bulunan sorunlar ve önerilen düzeltmeler listesi (yoksa "sorun yok").
```

## 3. Fiyat araştırmacısı (adım 2; kalem başına bir ajan, paralel)
```
Görev: Türkiye içinden şu parça için teklif bul ve <W>/offers/<line_id>.json dosyasına yaz.
Kalem: <bom.json'daki satırın tamamı: line_id, name, qty_total, specs, must_match, why, alternatives>.
Proje bağlamı (uyum kontrolü için): <design.summary + ilgili gerilim/arayüz bilgisi>.
Önce şunları oku: <S>/references/price-research.md, <S>/references/matching-rules.md,
<S>/assets/known_stores.yaml (bilinen mağazalar ve ipuçları; SINIR DEĞİL).
Tek sınır Türkiye içi tedarik: web aramasıyla kayıtta olmayan Türk satıcılara da bak.
Fiyatı satıcının sayfasından oku; arama özetindeki fiyata güvenme. Uyumsuz ürünleri yazma.
Kullanabiliyorsan Claude in Chrome ile sayfaları aç; yoksa web_fetch kullan ve açamadıklarını not et.
Dönüş: kaç teklif, en ucuz 2-3'ü (mağaza, TL, uyum), bakılamayan mağazalar ve nedeni.
```

**Paralellik:**
- Kalem sayısı fazlaysa ajanlara 2-4 kalemlik gruplar ver. Örnek: "pasifler" bir ajan, her kritik kalem ayrı ajan. 30 kalem için 8-12 ajan makul.
- **Chrome tek tarayıcıdır.** Paralel ajanlar web araması ve web_fetch'i aynı anda yapabilir, ama Chrome'u aynı anda kullanmamalıdır. Seçenekler:
  - (a) Araştırmacılar Chrome'suz çalışsın. JS sitelerinde "bakılamadı" diye not düşsünler; ana ajan sonra Chrome ile bu boşlukları sırayla doldursun.
  - (b) Chrome'u yalnızca tek bir "Chrome araştırmacısı" kullansın.

  Varsayılan (a).

## 4. Doğrulama (adım 3, birleştirmeden sonra; ana ajan)
`merge_offers.py` uyarılarını oku:
- **Teklifi olmayan kalem** için tasarıma dön (`project-design.md` E).
- **`unverified_offers` çoksa** en ucuz teklifleri ürün sayfasında doğrula.
- **Yeni mağazalar:** Claude Code'daysan `--update-known` ile kayda eklenir.
