---
name: "turkiye-komponent-tedarik"
description: "Türkiye'deki elektronik mağazalarında bir proje için gereken komponentlerin en ucuz kaynağını bulur ve kargo dahil en ucuz sepeti kurup BOM sayfası hazırlar."
---

# Türkiye komponent tedariki: en ucuzu nerede?

Esat bir proje için parça listesi (BOM) veya "en ucuza nereden alırım" istediğinde bu süreci uygula. Amaç tek tek parça fiyatı değil, **kargo dahil en düşük toplam**.

## Temel kurallar (geçmişte yapılan hatalardan)

- **Sadece 2-3 büyük mağazaya bakıp durma.** Aşağıdaki listedeki tüm çekirdek mağazalarda ana kalemleri ara. Esat daha önce iki kez "şuna da bakmadın" diye düzeltti; Robo90'daki NEMA17 diğerlerinin yarı fiyatıydı.
- **Hangi mağazaya baktığını, hangisine bakmadığını açıkça söyle.** "Baktım" deme, emin değilsen "sadece X sayfasına baktım" de.
- **Liste sayfasındaki stok bilgisine güvenme.** Seçtiğin her ürünün kendi sayfasını açıp stokta olduğunu doğrula (Komponentci ve Elektronikport listede stokta yok ürünleri de gösteriyor).
- **Tüm fiyatları KDV dahil karşılaştır.** "+ KDV" / "+ VAT" yazanları 1,20 ile çarp.
- **Teknik uyumu kontrol et:** motor gövde boyu (ör. NEMA17 40 mm mi), kablo dahil mi, kılıf DIP mi SMD mi, buck ayarlanabilir mi sabit mi, paket mi tek adet mi ("10'lu paket" fiyatı vs adet fiyatı).
- Fiyat ve stokun tarihini yaz; Komponentci fiyatları dolara bağlı, kurla değişir.

## Mağazalar ve arama yöntemleri

Tarayıcı olarak Claude in Chrome kullan (WebFetch bu siteler için fiyat getirmiyor, sayfalar çoğunlukla JS ile çiziliyor). Aynı sitedeyken `fetch()` + `DOMParser` ile çok sayıda aramayı tek JS çağrısında yapmak en hızlısı (sadece sunucu tarafında render eden sitelerde). JS çıktısında URL query string döndürme, araç bunu engelliyor; href'lerden `?` sonrasını kes. Birden fazla adımı `browser_batch` ile birleştir. Seçiciler zamanla değişebilir; çalışmazsa önce sayfa yapısını incele.

### Çekirdek mağazalar (her seferinde bak)

| Mağaza | Arama | Render | Fiyat | Stok işareti | Ücretsiz kargo |
|---|---|---|---|---|---|
| Komponentci (komponentci.net) | `/arama?tip=1&kat=0&search=&word=Q` | SSR, fetch olur | `div.urun` içinde `.urun_kdvdahil_fiyati` (KDV dahil, USD bazlı) | Listede yok; ürün sayfasında "temin edilememektedir" / "Gelince Haber Ver" | 2.000 TL |
| Robo90 (robo90.com) | `/arama?q=Q` | SSR, fetch olur | `.productItem`, isim `a.listProductName`, KDV dahil | "STOKTA YOK" | 1.500 TL; havale/EFT %3 indirim |
| Elektronikport (elektronikport.com) | `/arama/Q` (yol olarak) | JS; sayfaya git, bekle, oku | "X TL + KDV" → ×1,20; ürün linkleri `/urun/...` | Ürün sayfasında "Gelince Haber Ver" | 2.000 TL |
| Robotistan (robotistan.com) | `/arama?q=Q` | JS; sayfaya git, ~1,5 sn bekle | `.product-detail-card` → `parentElement.parentElement`, fiyat `.current-price`, KDV dahil | "TÜKENDİ" | 1.500 TL |
| Direnc.net | `/arama?q=Q` | SSR, fetch olur | `.cardItem`, KDV dahil | "Tükendi" | 1.500 TL |
| Motorobit (motorobit.com) | `/arama?q=Q` | JS | "X TL + VAT" → ×1,20 | ürün sayfası | genelde pahalı, yine de kontrol et |
| SAMM Market (market.samm.com) | `/arama` 404 veriyor; ürün slug'ı ile (`/17hs4401-nema17-step-motor`) veya web aramasıyla bul | JS | KDV dahil ve hariç ikisi yazıyor | "Stok: N" | 1.500 TL |
| Özdisan (ozdisan.com) | `/c?search=Q` → çıkan kategori linki → `/ps/<kategori>?s=Q` tablosu | JS | Tabloda "1: ₺..." (büyük ihtimalle KDV hariç) | "Stokta yok" / "Fiyat ve Stok Talep Et" | Orijinal entegre/pasifte güçlü, hobi modülünde zayıf |

### Yardımcı kaynaklar

- **Hepsiburada:** `/ara?q=Q&siralama=artanfiyat`, kartlar `li[class*="productListContent"]`. "Premium ile" fiyatını değil normal fiyatı kullan. Kargo satıcıya göre değişir.
- **Trendyol, Akakçe:** komponentte işe yaramıyor, atla.

Esat yeni bir mağaza söylerse onu da tabloya ekleyip aynı şekilde tara.

## Süreç

1. **Kalem listesini netleştir:** her kalem için teknik özellik, adet ve yedek (sürücü, IMU, buck gibi bozulabilenlere +1). Projenin dokümanlarındaki isterleri ve daha önce alınan kararları kullan; ekip arkadaşlarının sorumluluğundaki parçaları (ör. ELM'nin batarya/BMS'i) ayrı tut.
2. **Her kalemi çekirdek mağazaların hepsinde ara.** Pahalı kalemlerde (motor, MCU kartı, sürücü, sensör) mutlaka hepsine bak; kuruşluk pasiflerde ana sepetin mağazasında olması yeterli.
3. **Seçilenlerin stok ve özelliğini ürün sayfasında doğrula.** Stokta yoksa bir sonraki en ucuza geç ve bunu not et.
4. **Sepeti kargo dahil optimize et:**
   - Ücretsiz kargo eşiklerini kullan (Komponentci ve Elektronikport 2.000 TL, Robo90/Robotistan/Direnc/SAMM 1.500 TL).
   - En az mağazada toplamaya çalış; ama bir mağazada çok ucuz olan ağır kalemi (ör. motor) ayırmak bir kargo ücretinden fazla kazandırıyorsa ayır.
   - 2-3 senaryoyu sayılarla karşılaştır (ör. "her şey A + motorlar B" vs "modüller B + pasifler A"). Kargo ücreti bilinmiyorsa "sepette görünür" de ve hangi ücretin üstünde diğer senaryonun kazandığını yaz.
   - Eşiğe az kalmışsa ekip arkadaşlarının siparişiyle birleştirmeyi öner.
5. **Hesapları kodla yap** (Python), elle toplama.
6. **Teslim:** gruplu bir BOM sayfasını artifact olarak yayınla:
   - Kalem, özellik, adet (düzenlenebilir), birim fiyat, tutar, mağaza linki, not; "alındı" kutucuğu (localStorage, try/catch ile).
   - Üstte her mağazanın sepet toplamı ve ücretsiz kargo durumu, genel toplam.
   - Notlar: neden bu mağazalar, stokta olmayanlar, alternatifler (ör. daha sessiz/serin sürücü ve fiyat farkı), parça değişikliğinin devreye etkisi (pin bağlantısı vb.).
   - Karşılaştırılan mağazaların listesi ve fiyat tarihi.
7. **Yanıtta:** toplam, mağaza başına sepet, önceki listeye göre fark, dikkat edilecekler (stok, kılıf, kur) ve Sources listesi. Daha önce bakılmayan mağaza varsa söyle.

## Teknik ipuçları

- SSR sitelerde örnek tarama (Robo90):
```js
const pp=s=>parseFloat(s.replace(/\./g,'').replace(',','.'));
const rs=async(q,re)=>{const h=await fetch('/arama?q='+encodeURIComponent(q)).then(r=>r.text());
 const d=new DOMParser().parseFromString(h,'text/html');
 return [...d.querySelectorAll('.productItem')].map(c=>{const a=c.querySelector('a.listProductName');
  const t=c.textContent.replace(/\s+/g,' '); const pr=(t.match(/[\d\.]+,\d\d(?= TL)/g)||[]).map(pp);
  return {ok:!/STOKTA YOK/i.test(t), n:a?.textContent.trim(), p:Math.min(...pr), u:a?.getAttribute('href')}})
  .filter(x=>x.ok&&re.test(x.n)).sort((a,b)=>a.p-b.p)};
```
- Komponentci stok doğrulama: seçilen ürün URL'lerini `Promise.all` ile fetch et, HTML'de `temin edilememektedir|Gelince Haber Ver` geçenleri işaretle.
- JS ile çizilen sitelerde: `navigate` → `await new Promise(r=>setTimeout(r,2000))` → `document.body.innerText` veya kart seçicisiyle oku.
- Arama kutusu URL'si bilinmiyorsa sayfadaki `form` action/input adlarına bak ya da arama kutusuna yazıp Enter'a bas ve oluşan URL'yi kullan.
- İşin sonunda açtığın sekmeleri kapat.