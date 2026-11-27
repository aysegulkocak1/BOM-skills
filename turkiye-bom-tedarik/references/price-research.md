# Fiyat araştırması (araştırma ajanı için)

Görev: tek bir BOM kalemi için **Türkiye içinden** alınabilecek teklifleri bulmak, teknik uyumunu kontrol etmek ve sonucu `W/offers/<line_id>.json` dosyasına yazmak. Mağaza listesiyle sınırlı değilsin; tek sınır Türkiye içi tedarik.

## Türkiye içi tedarik ne demek
- **Kabul:** Türkiye'de yerleşik satıcı, TL fiyat, Türkiye'ye yurt içi kargo. Hobi ve komponent mağazaları (robotistan.com, direnc.net…), distribütörler (ozdisan.com, empa.com…), pazaryerleri (n11, hepsiburada, trendyol, amazon.com.tr). Pazaryerinde satıcı adını da yaz.
- **Hariç:** yurt dışından gönderim (AliExpress, Temu, amazon.com, eBay), "yurt dışından gelir / 15-30 gün" ibareli ilanlar, ikinci el ilanları (sahibinden, letgo), toptan ve teklif usulü ("Fiyat sorunuz") ürünler.

## Satıcı bulma (sırayla, gerektiği kadar)
1. **Bilinen mağazalar:** `assets/known_stores.yaml` kalemin türüne uygun mağazaları ve arama adreslerini verir (`focus`: hobby, passives, ics, motors, 3dprint…). Pahalı ve kritik kalemlerde en az 6-8 mağazaya bak.
2. **Web araması:** `"<model kodu> fiyat"`, `"<parça adı> satın al"`, `"<model> site:com.tr"`. Sonuçlarda kayıtta olmayan Türk satıcılar çıkarsa onlara da bak. Asıl amaç budur.
3. **Fiyat karşılaştırma siteleri:** akakce.com, cimri.com. Yalnızca hangi satıcıların sattığını görmek için kullan. Fiyatı satıcının kendi sayfasından oku.
4. Ucuz pasif kalemlerde (direnç, header, jumper) 3-4 büyük mağaza yeter. Sepet optimizasyonu zaten bu kalemleri pahalı kalemlerin gittiği mağazaya toplar; o mağazalarda da teklif olsun.

## Sayfayı okuma
- **Chrome varsa (Claude in Chrome, `mcp__claude-in-chrome__*`):**
  - Kendi açtığın sekmede mağazanın arama veya ürün sayfasını aç.
  - Fiyatlar çoğu sitede JavaScript ile yüklenir; sayfanın yüklenmesini bekle (~2 sn).
  - İstersen `assets/collector.js`'i kullan: içeriğini çalıştır, ardından `__tbt.readPage({vat:null})` (arama/liste sayfası: başlık, fiyat, KDV, stok, link) veya `await __tbt.product([url])` (ürün sayfası: fiyat, stok) çağır. Zorunlu değil; sayfa metnini kendin okuyabilirsin.
  - Kullanıcının açık sekmelerine dokunma, işin bitince açtığın sekmeleri kapat.
  - CAPTCHA veya giriş isteyen sitede dur, "bakılamadı" diye not et.
- **Chrome yoksa:** web_fetch. Fiyatı sunucu tarafında basan sitelerde çalışır (T-Soft altyapılı mağazalar: Robotistan, Direnc, Robo90, Motorobit, Robolink…). JS ile çizilen sitelerde (SAMM, Ticimax mağazaları, n11) fiyat görünmeyebilir. O zaman o mağazayı "bakılamadı (JS)" diye not et.
- **Arama sonucu özetindeki fiyata güvenme.** Fiyat ve stok satıcının sayfasından okunmalı. Mecburen yalnızca özetten gördüysen `seen_via: "search_snippet"` yaz; merge bu teklifleri eler.
- Tek fiyatlı sayfalarda ürün sayfası yeterli. Liste sayfasından aldıysan, en ucuz 2-3 teklifi ürün sayfasında doğrula: stok, varyant, paket içeriği. Bunu `verified: true` ile işaretle.

## Her teklifte dikkat
| Konu | Ne yap |
|---|---|
| KDV | "+ KDV", "KDV hariç" yazıyorsa `vat_included: false` (merge 1,20 ile çarpar). "KDV dahil" veya belirsizse `true`/`null`. |
| Para birimi | "$12,50 + KDV" gibi USD/EUR fiyatlarda `currency: "USD"`; merge TCMB kuruyla çevirir. Sayfada TL fiyat da varsa TL'yi kullan. |
| Paket / birim | `pack_qty` = bir ilanın içerdiği miktar, **kalemin `unit` biriminde**. "10'lu paket" → 10. "1 metre hortum" (unit m) → 1. "5 m rulo" → 5. "40'lı header", "8'li röle" pin/kanal sayısıdır, paket değil. Optimizer gereken ilan sayısını `ceil(qty_total / pack_qty)` ile kendisi hesaplar. |
| Stok | "Tükendi", "Stokta yok", "Gelince haber ver" → `in_stock: false`. Stok adedi görünüyorsa `stock_qty`. |
| İndirim | Liste fiyatı ve indirimli fiyat varsa indirimliyi al. "Havale ile %3" gibi koşullu fiyatı `reason`'a not et, `price`'a yazma. |
| Varyant | Aynı sayfada renk, gerilim veya model seçenekleri varsa BOM'a uyan varyantın fiyatını al. |

## Teknik uyum (match)
`references/matching-rules.md`'deki kurallarla her teklifi sınıflandır:
- `exact` veya `equivalent`: optimizasyona girer.
- `caveat`: kullanıcıya alternatif olarak gösterilir.
- Uyumsuzları dosyaya **yazma**.

`reason` alanına sayfadan veya başlıktan kısa bir **alıntı** koy ve hangi kritik özelliği kontrol ettiğini söyle.

## Mağaza kargo bilgisi
Baktığın mağazanın ücretsiz kargo eşiğini (banner, "teslimat koşulları") ve eşik altı kargo ücretini gördüysen dosyanın `stores` bölümüne yaz. `known_stores.yaml`'da zaten varsa tekrar arama. Eşik altı ücret çoğu sitede yalnızca sepette görünür. Sepet yoklamasını tek tek ajanlar değil, ana akış optimizasyondan sonra yapar (`references/shipping-fees.md`).

## Çıktı: `W/offers/<line_id>.json`
```json
{
  "line_id": "L02",
  "searched": ["known: robotistan, direnc, robo90, motorobit, robolink, elektronikport, samm",
               "web: 'kapasitif toprak nem sensörü fiyat'", "akakce: 'kapasitif nem sensörü'"],
  "offers": [
    {"store": "Robotistan", "url": "https://www.robotistan.com/kapasitif-toprak-nem-sensoru",
     "title": "Kapasitif Toprak Nem Sensörü v1.2", "price": 46.85, "vat_included": true, "currency": "TRY",
     "pack_qty": 1, "in_stock": true, "stock_qty": 212, "match": "exact",
     "reason": "başlık 'Kapasitif ... v1.2', 3.3-5 V besleme yazıyor", "seen_via": "chrome",
     "verified": true, "checked_at": "2026-11-25"},
    {"store": "n11", "seller": "ElektronikDünyası", "url": "https://www.n11.com/urun/...", "title": "...",
     "price": 39.9, "vat_included": true, "pack_qty": 1, "in_stock": true, "match": "equivalent",
     "reason": "...", "seen_via": "chrome", "verified": true, "checked_at": "2026-11-25"}
  ],
  "stores": [{"url": "https://www.robotistan.com", "name": "Robotistan", "free_ship_threshold": 1500,
              "shipping_fee": null, "source": "site bannerı"}],
  "notes": "SAMM sonuçları yüklenmedi (JS, Chrome yoktu); hepsiburada'da yalnızca yurt dışı satıcı vardı."
}
```
- `searched`: nerelere baktığını dürüstçe yaz. "Bakılamadı" olanları ve nedenini `notes`'a yaz; kullanıcıya bu rapor edilir.
- Her kalem için en az 3, kritik kalemlerde 5+ farklı mağazadan teklif hedefle. Bulunamazsa `offers` boş olabilir; `notes`'ta nedenini söyle (ör. "Türkiye'de yalnızca yurt dışı gönderimli ilanlar var").
- Dosyayı yazdıktan sonra ana ajana kısa bir özet dön: kaç teklif, en ucuz 2-3'ü, bakılamayanlar.
