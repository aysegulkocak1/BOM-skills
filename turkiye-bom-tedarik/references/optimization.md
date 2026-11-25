# Sepet optimizasyonu: model ve yorum

Problem literatürde **Internet Shopping Optimization Problem (ISOP)** olarak bilinir: kargo ücretli ve ücretsiz kargo eşikli çok mağazalı alışveriş (Błażewicz vd. 2010; Lopez-Loces vd. 2016). NP-zordur, ama 50 kalem × 50 mağaza boyutunda HiGHS MILP çözücüsü saniyeler içinde kesin optimumu bulur.

## Kullanıcıya anlatırken
"Her parçayı en ucuz yerden almak" ile "kargo dahil en ucuz" farklı şeylerdir. Kısa bir örnek:

| | Mağaza A | Mağaza B |
|---|---|---|
| 2× motor | 1000 | 1100 |
| Nano | 300 | 250 |
| Sürücü | 200 | 180 |

İki mağazada da eşik 1500 TL, kargo 100 TL.
- Her kalem en ucuzundan: A 1000 + kargo 100, B 430 + kargo 100 = **1630 TL**.
- Her şey A'dan: 1500 TL, eşik geçildi, kargo 0 = **1500 TL**.

## Model (optimize_cart.py)
- **Ön hesap:** her (kalem, mağaza) çifti için `cost = ceil(adet / paket) × paket fiyatı`. O mağazada birden fazla uygun teklif varsa en ucuzu alınır. Stok adedi biliniyor ve yetmiyorsa o teklif kullanılmaz.
- **Değişkenler (0/1):**
  - `x[i,s]`: kalem i, mağaza s'den alınır.
  - `y[s]`: mağaza s'den sipariş verilir.
  - `f[s]`: mağaza s'de ücretsiz kargo eşiği aşılır.
  - `u[i]`: kalem i karşılanamaz (büyük ceza).
- **Amaç:** `Σ cost·x + Σ fee·(y − f) + 0,01·Σ y + 10⁶·Σ u`. Küçük terim, eşit maliyette daha az mağazayı tercih ettirir.
- **Kısıtlar:**
  - Her kalem tek mağazadan: `Σ_s x[i,s] + u[i] = 1`.
  - `x ≤ y`, `f ≤ y`.
  - Eşik: `threshold·f ≤ Σ cost·x`.
- **Senaryolar:** her çözümden sonra o mağaza kümesi yasaklanır ve yeniden çözülür. Optimumdan daha çok kalemi karşılıksız bırakan senaryolar gösterilmez.
- **Test:** küçük rastgele örneklerde MILP sonucu kaba kuvvetle (tüm atamalar) karşılaştırılır (`tests/test_optimizer.py`).

## Bilinmeyen kargo ücreti
Mağazaların çoğu eşik altı kargo ücretini yayımlamıyor. Ne ajan bulabildiyse ne de `known_stores.yaml`'da varsa ücret bilinmiyor sayılır. Bu durumda:
- Optimizer varsayılan ücreti kullanır: `known_stores.yaml` → `defaults.shipping_fee_assumed` (130 TL) veya `--default-fee`.
- Optimumda kargo ödeyen ve ücreti varsayılan olan her mağaza için **başa baş ücret** hesaplanır: o mağaza kargo ödemeyecek şekilde yeniden çözülür ve iki plan karşılaştırılır. Örnek çıktı: "Elektronikport kargo ücreti 113 TL'yi aşarsa alternatif plan daha ucuz." Bunu kullanıcıya aynen aktar.
- Ücreti öğrenmenin yolları `references/shipping-fees.md`'de. Bulununca `--fee alanadi=TL` ile yeniden çalıştır (Claude Code'da `known_stores.yaml`'ı da güncelle).

## Çıktıyı yorumlama (plan.json)
| Alan | Anlamı |
|---|---|
| `scenarios[0]` | Önerilen plan. `stores[].gap_to_threshold`: eşiğe kalan tutar. |
| `baselines.cheapest_each` | "Her parça en ucuz yerden" planının kargo dahil toplamı. Kazancı göstermek için kullan. |
| `baselines.best_single_store` | Tüm kalemleri karşılayan en ucuz tek mağaza (varsa). |
| `tips` | Eşiğe az kalmışsa öneri: zaten lazım olacak bir ürünü eklemek veya ekip siparişiyle birleştirmek. Optimizer kendi başına "dolgu ürünü" eklemez; kullanıcının ihtiyaç listesi olmadan ürün uydurma. |
| `lines_without_offers` | Hiçbir uygun teklifi olmayan kalemler. Arama terimini değiştir veya kullanıcıya söyle. |

## Kısıtlar ve seçenekler
| Seçenek | Ne işe yarar |
|---|---|
| `--exclude a.com,b.com` | Bu mağazalardan alma (güvenmiyor, hesabı yok…) |
| `--force L01=robotistan.com` | Bu kalemi bu mağazadan al (zaten sipariş verilecek, garanti…) |
| `--require-known-stock` | Stok durumu bilinmeyen teklifleri kullanma |
| `--fee robotistan.com=149`, `--threshold market.samm.com=1000` | Sepette görülen gerçek değerleri kullan (mağaza kimliği = alan adı) |
| `--top N` | Gösterilecek senaryo sayısı |

## Bilinen sınırlar
- Bir kalem iki mağazaya bölünmez. Tek mağazanın stoğu yetmiyorsa o teklif elenir ve kalem stoğu yeten mağazaya gider.
- Havale/EFT indirimi modelde yok. Varsa özette not olarak belirt (ör. Robo90 %3).
- Pazaryerlerinde (n11, Hepsiburada, Trendyol) her satıcı ayrı mağaza sayılır (`n11.com:satici`). Kargo ücreti ajan bulmadıysa varsayımdır.
