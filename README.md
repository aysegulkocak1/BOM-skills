# turkiye-bom-tedarik

Anlattığın projeye göre hangi parçaların kullanılacağını kendisi tasarlayıp seçen (hazır liste gerekmez), bu tasarımdan parça listesini (BOM) çıkaran, Türkiye'deki 50'den fazla elektronik mağazasında fiyat ve stok toplayan ve **kargo dahil en ucuz sepeti** bulan bir Claude skill'i. Sonuç, linkli ve formüllü bir Excel dosyası olarak gelir.

## Kurulum

Repo klasöründe tek komut:

```
python install.py
```

Bu komut iki iş yapar:
1. **Claude Code:** skill'i `~/.claude/skills/turkiye-bom-tedarik/` klasörüne kopyalar. Açık bir oturum varsa `/reload-skills` yaz.
2. **claude.ai:** yüklenecek `turkiye-bom-tedarik.zip` dosyasını bu klasörün köküne koyar.

### claude.ai'ye (web sitesi) yükleme
1. claude.ai → sol alttaki adın → **Ayarlar (Settings)** → **Yetenekler (Capabilities)**.
2. **Kod çalıştırma ve dosya oluşturma (Code execution and file creation)** açık olmalı. Skill'ler bu özellik olmadan çalışmaz.
3. Aynı sayfadaki **Skills** bölümünde **Skill yükle (Upload skill)** → `turkiye-bom-tedarik.zip` dosyasını seç.
4. Yeni bir sohbette "şu proje için parça listesi çıkar, en ucuza nereden alırım" gibi bir şey yaz; skill kendiliğinden devreye girer.

Güncelleme: `python install.py` komutunu yeniden çalıştır. claude.ai'de eski skill'i silip yeni zip'i yükle.

### Fiyat toplama için Chrome (önerilen)
Araştırmayı Claude ve ajanları yapar: web aramasıyla Türkiye'deki satıcıları bulup sayfaları okurlar (sabit mağaza listesi yok). Fiyatı JavaScript ile yükleyen siteleri okumak için **Claude in Chrome** eklentisi gerekir; eklenti hem Claude Code'da hem claude.ai'de çalışır.
- Chrome Web Mağazası'ndan "Claude" eklentisini kur ve aynı hesapla giriş yap.
- Claude Code'da `claude --chrome` ile başlat veya oturumda `/chrome` yaz. claude.ai'de eklenti açıkken sohbet et.

Chrome yoksa skill web araması ve sayfa okuma (web_fetch) ile devam eder; JS ile çalışan siteler okunamaz ve rapor bunları "bakılamadı" diye listeler.

## Geliştirme

| Klasör / dosya | İçerik |
|---|---|
| `turkiye-bom-tedarik/SKILL.md` | Claude'un izlediği iş akışı |
| `turkiye-bom-tedarik/assets/known_stores.yaml` | Bilinen mağaza notları (sınır değil): arama adresi, ücretsiz kargo eşiği, kargo ücreti. Ajanlar yeni mağaza ve kargo bilgisi öğrendikçe büyür. |
| `turkiye-bom-tedarik/assets/collector.js` | Chrome'da çalışan fiyat toplayıcı |
| `turkiye-bom-tedarik/scripts/` | Yalnızca hesap işleri: ajan tekliflerini birleştirme, optimizasyon (MILP), Excel |
| `turkiye-bom-tedarik/references/` | Claude'un ve ajanların okuduğu talimatlar (tasarım, fiyat araştırması, ajan istemleri, kargo) |
| `turkiye-bom-tedarik/tests/` | Testler; kurulum paketine girmez |

Testleri çalıştırmak için:

```
cd turkiye-bom-tedarik
uv run --no-project --with pytest --with pyyaml --with scipy --with openpyxl python -m pytest tests/ -q
```

Kargo ücretini öğrendiğin bir mağaza varsa `known_stores.yaml`'da o mağazanın `shipping_fee` değerini ve `last_verified` tarihini güncelle, sonra `python install.py` çalıştır.
