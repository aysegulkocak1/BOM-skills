// Türkiye BOM tedarik — tarayıcı içi toplayıcı (Claude in Chrome javascript aracı için)
// Kullanım (mağazanın kendi sekmesinde, aynı origin):
//   <bu dosyanın tamamı>
//   ;await __tbt.search({tpl:"https://site/arama?q={q}", queries:[["L1","nema17"],["L2","a4988"]], vat:true})
//   ;__tbt.readPage({vat:true})            // JS ile çizilen sitelerde: önce arama sayfasına git, bekle, sonra bunu çağır
//   ;await __tbt.product(["https://site/urun-1", ...], {vat:true})   // seçilenlerin stok/fiyat teyidi
// Döndürülen URL'lerden query string atılır (araç query string'li çıktıyı engelliyor).
// Ayrıştırma kuralları scripts/bomlib.py ile aynıdır; birini değiştirirsen diğerini de güncelle.
(() => {
  // Fiyat sayısı: TR (1.234,56) veya EN (1,234.56) biçimi; para birimi TL / ₺ / TRY (önde veya sonda)
  const NUM = String.raw`\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?`;
  const PRICE_RE = new RegExp(String.raw`(?:(${NUM})\s*(?:₺|(?:TL|TRY)(?![a-zçğıöşü])))|(?:(?:₺|TL)\s*(${NUM}))`, "gi");
  const PRICE_TEST = new RegExp(PRICE_RE.source, "i");  // durumsuz test (global regex'in lastIndex'i matchAll'ı bozar)
  const EX_AFTER = /^\s*(?:\+\s*(?:KDV|VAT)|\(?\s*KDV\s*hari[çc])/i, EX_BEFORE = /(?:KDV\s*hari[çc]|KDV'?siz)\s*:?\s*$/i;
  const INC_AFTER = /^\s*\(?\s*KDV\s*dahil/i, INC_BEFORE = /KDV\s*dahil\s*(?:fiyat[ıi])?\s*:?\s*$/i;
  const OOS = /t[üu]kendi|stokta\s*yok|stok\s*d[ıi][şs][ıi]|temin\s*edilememektedir|gelince\s*haber\s*ver|out\s*of\s*stock|sold\s*out|stokta\s*bulunmamaktad[ıi]r|t[üu]kenmi[şs]/i;
  const NOISE = /[üu]cretsiz\s*kargo|kargo\s*bedava|TL\s*(?:ve\s*)?[üu]zeri|sipari[şs]\s*takib|sepet(?:iniz|te)\s/i;
  const BAD_HREF = /^(?:#|javascript:|mailto:|tel:)|\/(?:sepet|cart|basket|uye|login|giris|hesab|account|kategori|category|marka|brand|favori|wishlist|compare|karsilastir)\b|add-to-cart=/i;

  const num = raw => { let s = raw.replace(/[\s ]/g, ""); const lc = s.lastIndexOf(","), ld = s.lastIndexOf(".");
    if (lc >= 0 && ld >= 0) { s = lc > ld ? s.replace(/\./g, "").replace(",", ".") : s.replace(/,/g, ""); }
    else if (lc >= 0) { s = /^\d{1,3}(?:,\d{3})+$/.test(s) ? s.replace(/,/g, "") : s.replace(",", "."); }
    else if (ld >= 0 && /^\d{1,3}(?:\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    const v = parseFloat(s); return isNaN(v) ? null : v; };
  // her fiyat için KDV durumu, fiyatın hemen önündeki/arkasındaki ifadeden okunur ("247,18 TL + KDV")
  const priceOcc = t => [...(t || "").matchAll(new RegExp(PRICE_RE.source, "gi"))].map(m => { const a = t.slice(m.index + m[0].length, m.index + m[0].length + 25),
    b = t.slice(Math.max(0, m.index - 25), m.index); return { v: num(m[1] || m[2]), ex: EX_AFTER.test(a) || EX_BEFORE.test(b),
    inc: INC_AFTER.test(a) || INC_BEFORE.test(b) }; }).filter(o => o.v > 0);
  const prices = t => priceOcc(t).map(o => o.v);
  // kartın fiyatı: KDV dahil işaretli varsa o; yoksa KDV hariç olmayanların en küçüğü (indirimli); hepsi hariçse en küçüğü
  const pickPrice = (t, d) => { const o = priceOcc(t); if (!o.length) return null;
    const inc = o.filter(x => x.inc), plain = o.filter(x => !x.ex && !x.inc), ex = o.filter(x => x.ex);
    if (inc.length) return { p: Math.min(...inc.map(x => x.v)), v: true };
    if (plain.length) return { p: Math.min(...plain.map(x => x.v)), v: d };
    return { p: Math.min(...ex.map(x => x.v)), v: false }; };
  const clean = u => { try { const x = new URL(u, location.href); return x.origin + x.pathname; } catch { return u; } };
  const host = h => h.toLowerCase().replace(/^www\./, "");
  const r2 = v => Math.round(v * 100) / 100;
  const norm = t => (t || "").replace(/\s+/g, " ").trim();
  // görünen metin: kart içine gömülü <style>/<script> içeriği başlık sanılmasın
  // metin parçaları boşlukla birleştirilir: "STM32F401CCU6" + "413,20 ₺" -> "...CCU6 413,20 ₺" (6413,20 değil);
  // <style>/<script> içeriği atlanır (bomlib.py'deki get_text(" ") ile aynı)
  const txt = e => { const parts = [], w = (e.ownerDocument || document).createTreeWalker(e, 4); let n;
    while ((n = w.nextNode())) { const p = n.parentElement; if (p && /^(STYLE|SCRIPT|NOSCRIPT)$/.test(p.tagName)) continue; parts.push(n.nodeValue); }
    return norm(parts.join(" ")); };
  const hasPrice = t => PRICE_TEST.test(t);

  function tsoft(html) {
    const out = [];
    for (const m of html.matchAll(/PRODUCT_DATA\.push\(JSON\.parse\('(.*?)'\)\)/gs)) {
      let d; try { d = JSON.parse(m[1].replace(/\\(.)/g, "$1")); } catch { continue; }
      const p = d.total_sale_price ?? d.total_base_price; if (p == null) continue;
      const q = typeof d.quantity === "number" ? d.quantity : null;
      // currency_target: fiyatın gösterildiği para birimi (Empa gibi bazı mağazalarda USD) -> merge_offers.py TL'ye çevirir
      const cur = String(d.currency_target || "TL").toUpperCase().replace("TRY", "TL");
      out.push({ t: (d.name || "").trim(), u: clean("/" + String(d.url || "").replace(/^\//, "")), p: r2(+p), v: true,
        s: q == null ? null : q > 0, q, sku: d.code || null, by: "tsoft", ...(cur !== "TL" ? { cur } : {}) });
    }
    return out;
  }

  function* ld(doc) {
    for (const sc of doc.querySelectorAll('script[type="application/ld+json"]')) {
      let data; try { data = JSON.parse(sc.textContent); } catch { continue; }
      const st = [data];
      while (st.length) { const x = st.pop(); if (Array.isArray(x)) st.push(...x);
        else if (x && typeof x === "object") { yield x; for (const k of ["@graph", "itemListElement", "item", "mainEntity"]) if (k in x) st.push(x[k]); } }
    }
  }
  function jsonld(doc, vat) {
    const out = [];
    for (const x of ld(doc)) {
      const ty = x["@type"]; if (ty !== "Product" && !(Array.isArray(ty) && ty.includes("Product"))) continue;
      let o = x.offers || {}; if (Array.isArray(o)) o = o[0] || {};
      const p = parseFloat(String(o.price ?? o.lowPrice ?? "").replace(",", ".")); if (isNaN(p)) continue;
      const av = String(o.availability || "");
      out.push({ t: (x.name || "").trim(), u: clean(x.url || o.url || ""), p: r2(p), v: vat,
        s: av ? /InStock|LimitedAvailability/.test(av) : null, q: null, sku: x.sku || null, mpn: x.mpn || null, by: "jsonld" });
    }
    return out;
  }

  function cards(doc, vat) {
    const H = host(location.hostname), out = new Map(), seen = new Set();
    const okLink = a => { const h = a.getAttribute("href"); if (!h || BAD_HREF.test(h)) return false;
      let u; try { u = new URL(h, location.href); } catch { return false; }
      const path = u.pathname.replace(/^\/|\/$/g, "");
      return host(u.hostname) === H && path.length >= 6 && !/arama|search/.test(path); };
    const linksIn = e => [...(e.tagName === "A" ? [e] : []), ...e.querySelectorAll("a[href]")].filter(okLink);
    // fiyat öğesi: kısa metninde fiyat geçen ve hiçbir alt öğesi tek başına fiyat içermeyen en derin öğe
    // (fiyat "144,00 <small>TL</small>" gibi parçalara bölünmüş olabilir)
    const priceEls = [...(doc.body || doc).querySelectorAll("*")].filter(e => {
      if (/^(SCRIPT|STYLE|NOSCRIPT|SVG|OPTION|SELECT)$/i.test(e.tagName)) return false;
      if ((e.textContent || "").length > 400) return false;  // büyük kapsayıcıları ucuzca ele
      const t = txt(e); if (t.length > 40 || !hasPrice(t)) return false;
      return ![...e.children].some(c => hasPrice(txt(c))); });
    for (const el of priceEls) {
      let cur = el, links = [];
      for (let i = 0; i < 9; i++) { if (!cur || /^(BODY|HTML)$/.test(cur.tagName)) { cur = null; break; }
        links = linksIn(cur); if (links.length) break; cur = cur.parentElement; }
      if (!cur || !links.length) continue;
      // kart linkin kendisiyse (fiyat <a> içinde), başlık/görsel için bir üst kapsayıcıya bak
      let card = cur;
      if (card.tagName === "A" && card.parentElement && new Set(linksIn(card.parentElement).map(a => clean(a.getAttribute("href")))).size === 1) card = card.parentElement;
      if (seen.has(card)) continue;
      const hrefs = new Set(linksIn(card).map(a => clean(a.getAttribute("href"))));
      if (hrefs.size > 2) continue;
      seen.add(card);
      const text = txt(card);
      if (NOISE.test(text)) continue;
      const pp = pickPrice(text, vat); if (!pp) continue;
      const strip = c => c.replace(PRICE_RE, " ").replace(/sepete\s*ekle|incele|t[üu]kendi|stokta|%\s*\d+|\d+\s*%/gi, " ").replace(/\s+/g, " ").trim();
      const GENERIC = /^(?:image|img|resim|g[öo]rsel|foto(?:ğraf)?|photo|product|[üu]r[üu]n(?: g[öo]rseli)?|thumbnail|logo)\s*\d*$/i;
      const good = c => { c = norm(c); return c.length >= 4 && c.length <= 200 && !hasPrice(c) && !/[{};]/.test(c) && !GENERIC.test(c) ? c : null; };
      const best = arr => arr.map(good).filter(Boolean).sort((a, b) => b.length - a.length)[0];
      const links_ = linksIn(card);
      // öncelik: link title > başlık öğesi > görsel alt > link metni (marka+ad yapışık olabilir)
      const title = best(links_.map(a => a.getAttribute("title") || "")) ||
        best([...card.querySelectorAll("h1,h2,h3,h4,h5,[class*=title],[class*=name]")].map(h => strip(txt(h)))) ||
        best([...card.querySelectorAll("img")].map(im => im.getAttribute("alt") || "")) ||
        best(links_.map(a => strip(txt(a))));
      if (!title) continue;
      // kartın ana linki: en uzun başlığı taşıyan link (kategori/marka linkleri kısa olur)
      const lbl = a => Math.max((a.getAttribute("title") || "").length, txt(a).length);
      const main = links_.length ? links_.reduce((x, y) => (lbl(y) > lbl(x) ? y : x)) : links[0];
      const u = clean(main.getAttribute("href"));
      if (out.has(u)) continue;
      out.set(u, { t: title, u, p: r2(pp.p), v: pp.v,
        s: OOS.test(text) ? false : null, q: null, by: "generic" });
    }
    return [...out.values()];
  }

  function parse(html, doc, vat) {
    let r = html ? tsoft(html) : []; if (r.length) return r;
    r = jsonld(doc, vat).filter(x => x.u); if (r.length >= 2) return r;
    return cards(doc, vat);
  }

  const limit = (arr, n) => arr.slice(0, n);
  window.__tbt = {
    // SSR siteler: aynı origin'de N aramayı paralel fetch eder (sayfa değiştirmeden)
    async search({ tpl, queries, vat = null, max = 8, conc = 4 }) {
      const res = {}, qs = queries.slice();
      // www'li / www'siz yönlendirmede fetch aynı origin dışına çıkmasın: şablonun origin'ini sekmeninkiyle değiştir
      try { const t = new URL(tpl.replace("{q}", "x")); if (host(t.hostname) === host(location.hostname)) tpl = location.origin + tpl.slice(t.origin.length); } catch {}
      const worker = async () => { while (qs.length) { const [id, q] = qs.shift();
        try { const r = await fetch(tpl.replace("{q}", encodeURIComponent(q)), { credentials: "include" });
          const html = await r.text(); const doc = new DOMParser().parseFromString(html, "text/html");
          res[id] = { q, st: r.status, items: limit(parse(html, doc, vat), max) };
        } catch (e) { res[id] = { q, err: String(e).slice(0, 120) }; } } };
      await Promise.all(Array.from({ length: conc }, worker));
      return JSON.stringify(res);
    },
    // JS ile çizilen siteler: canlı DOM'u oku
    readPage({ vat = null, max = 12 } = {}) {
      return JSON.stringify(limit(parse(document.documentElement.outerHTML, document, vat), max));
    },
    // ürün sayfası teyidi: fiyat + stok
    async product(urls, { vat = null } = {}) {
      const out = await Promise.all(urls.map(async u => {
        try { const r = await fetch(u, { credentials: "include" }); const html = await r.text();
          const doc = new DOMParser().parseFromString(html, "text/html");
          const ts = tsoft(html)[0], j = jsonld(doc, vat)[0];
          const body = (doc.body?.textContent || "").replace(/\s+/g, " ");
          const oos = body.match(OOS);
          // öncelik: T-Soft stok adedi > JSON-LD availability > görünen metin (gizli "Tükendi" şablonları yanıltıcı)
          let s = ts ? ts.s : (j && j.s != null) ? j.s : (oos ? false : null);
          return { u: clean(u), st: r.status, p: ts ? ts.p : j ? j.p : (prices(body)[0] ?? null),
            v: ts ? true : vat, s, q: ts ? ts.q : null, ev: [ts && "tsoft", j && "jsonld", oos && "metin:" + oos[0]].filter(Boolean) };
        } catch (e) { return { u: clean(u), err: String(e).slice(0, 120) }; }
      }));
      return JSON.stringify(out);
    },
  };
  // yeni mağaza: altyapı + arama URL'si + ücretsiz kargo eşiği (yeni bir mağazanın arama adresini bulmak için)
  window.__tbt.fingerprint = () => {
    const h = document.documentElement.outerHTML, base = location.origin;
    const FP = [["tsoft", /PRODUCT_DATA|witcdn|tsoft/i, "/arama?q={q}"], ["ideasoft", /myideasoft|ideasoft\.com\.tr\/e-ticaret|ideasoft\.dev/i, "/arama?q={q}"],
      ["platinmarket", /platincdn|platinmarket/i, "/arama?tip=1&word={q}"], ["ikas", /cdn\.myikas\.com|myikas/i, "/search?q={q}"],
      ["ticimax", /ticimax/i, "/Arama?1&kelime={q}"], ["qukasoft", /cdn\.qukasoft\.com|qukasoft/i, "/arama?k={q}"],
      ["shopify", /cdn\.shopify\.com|Shopify\.theme/i, "/search?q={q}"], ["woocommerce", /woocommerce|wp-content/i, "/?s={q}&post_type=product"],
      ["opencart", /catalog\/view\/|route=product\//i, "/index.php?route=product/search&search={q}"]];
    const f = FP.find(([, rx]) => rx.test(h)) || ["custom", null, null];
    const sa = h.match(/"target"\s*:\s*"([^"]*\{search_term_string\}[^"]*)"/);
    const fs = (document.body?.innerText || "").match(/(\d{1,3}(?:\.\d{3})*|\d+)\s*(?:TL|₺)\s*(?:ve\s*)?(?:[üu]zeri|[üu]st[üu])[^\n]{0,60}?kargo/i);
    // arama şablonu query string içerir; araç engellememesi için '?' yerine ' ? ' döndürülür
    const search = sa ? sa[1].replace(/\\\//g, "/").replace("{search_term_string}", "{q}") : f[2] ? base + f[2] : null;
    return JSON.stringify({ platform: f[0], search: search && search.replace("?", " ? "), from: sa ? "SearchAction" : "varsayılan",
      free_ship_threshold: fs ? num(fs[1]) : null });
  };
  // ürün sayfasında "Sepete Ekle" düğmesine tıkla (kargo yoklaması için; ödeme adımına geçilmez)
  window.__tbt.addToCart = () => {
    const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.disabled; };
    const label = e => (e.innerText || e.textContent || e.value || e.getAttribute("aria-label") || e.getAttribute("title") || "").trim();
    const all = [...document.querySelectorAll("button, a, input[type=submit], input[type=button], [role=button]")];
    // önce metne göre, sonra altyapıların kullandığı niteliklere göre (Robo90: data-toggle="add-to-cart")
    const byText = all.filter(e => /sepete\s*ekle|add\s*to\s*cart|sepete\s*at/i.test(label(e)));
    const byAttr = [...document.querySelectorAll('[data-toggle="add-to-cart"], [id*=add-to-cart], [class*=add-to-cart], [id*=addToCart], [class*=addToCart], [id*=AddToCart], [class*=AddToCart], [name=add-to-cart], .btnSepeteEkle, #btnSepeteEkle')];
    const cands = [...new Set([...byText, ...byAttr])].filter(e => !/favori|wish|kar[şs][ıi]la[şs]t[ıi]r/i.test(label(e)));
    const btn = cands.find(vis) || cands[0];
    if (!btn) return JSON.stringify({ ok: false, why: "Sepete Ekle düğmesi bulunamadı" });
    btn.scrollIntoView({ block: "center" }); btn.click();
    return JSON.stringify({ ok: true, clicked: label(btn).slice(0, 40) || btn.tagName, visible: vis(btn) });
  };
  // sepet adresleri: önce sayfadaki sepet linkleri (PlatinMarket: /alisveris-sepetim), sonra altyapı varsayılanları
  window.__tbt.cartUrls = platform => {
    const fromPage = [...document.querySelectorAll("a[href]")].map(a => a.getAttribute("href"))
      .filter(h => /sepet|cart|basket/i.test(h) && !/ekle|add|islem=|javascript:|#|\.svg/i.test(h))
      .map(h => { try { return new URL(h, location.href); } catch { return null; } })
      .filter(u => u && host(u.hostname) === host(location.hostname)).map(u => u.origin + u.pathname);
    const defaults = ({
      tsoft: ["/sepet"], ideasoft: ["/sepet"], qukasoft: ["/sepet"], platinmarket: ["/alisveris-sepetim", "/sepet"],
      ticimax: ["/sepetim", "/Sepetim"], ikas: ["/cart"], woocommerce: ["/sepet/", "/cart/"],
      opencart: ["/index.php?route=checkout/cart"], shopify: ["/cart"],
    }[platform] || ["/sepet", "/sepetim", "/cart", "/basket"]).map(p => location.origin + p);
    return [...new Set([...fromPage, ...defaults])].slice(0, 6);
  };
  // sepet sayfasında kargo ücretini "etiket: değer" olarak oku (references/shipping-fees.md).
  // Yalnızca "Kargo", "Kargo Ücreti", "Kargo Bedeli", "Teslimat/Gönderim Ücreti" ile BAŞLAYAN satırlar;
  // değer aynı satırda ya da sonraki 1-2 satırda (":" satırları atlanır). Banner ve "X TL daha ekle" metinleri yok sayılır.
  window.__tbt.cartShipping = () => {
    const lines = (document.body?.innerText || "").split(/\n+/).map(s => s.trim()).filter(Boolean);
    const LABEL = /^(?:kargo(?:\s*(?:[üu]creti|bedeli|tutar[ıi]))?|teslimat\s*[üu]creti|g[öo]nderim\s*[üu]creti|shipping)\s*:?\s*(.*)$/i;
    const BANNER = /[üu]zeri|kalan|kald[ıi]|daha\s*(?:ekle|harca|[üu]r[üu]n)|f[ıi]rsat|kazan|yapan|olmas[ıi]\s*i[çc]in|ayn[ıi]\s*g[üu]n|saat|taksit/i;
    const hits = [];
    lines.forEach((l, i) => {
      const m = l.length <= 60 && l.match(LABEL); if (!m) return;
      let val = m[1];
      for (let k = 1; !val && k <= 3 && lines[i + k]; k++) if (!/^[:\-–]$/.test(lines[i + k])) val = lines[i + k];
      if (!val || val.length > 60 || BANNER.test(val)) return;
      const ps = prices(val);
      if (ps.length) hits.push({ text: (l + " " + (m[1] ? "" : val)).trim().slice(0, 100), fee: ps[0] });
      else if (/^[üu]cretsiz|^bedava|^free/i.test(val)) hits.push({ text: (l + " " + val).slice(0, 100), fee: 0 });
    });
    const si = lines.findIndex(l => /ara\s*toplam|sepet\s*toplam/i.test(l));
    const sub = si < 0 ? null : lines.slice(si, si + 3).join(" ").slice(0, 80);
    const body = lines.join(" ");
    // kargo yalnızca adres/ödeme adımında hesaplanıyorsa veya sepet boşsa bunu ayrıca bildir
    const deferred = /kargo[^.]{0,50}(?:hesaplan|[öo]deme\s*ad[ıi]m|adres\s*se[çc])/i.test(body);
    const empty = /sepetiniz(?:de)?\s*(?:hen[üu]z\s*)?(?:[üu]r[üu]n\s*)?(?:bulunmamaktad[ıi]r|bo[şs])|sepetinizde\s*[üu]r[üu]n\s*yok|sayfa\s*bulunamad[ıi]|^404\b/i.test(body);
    return JSON.stringify({ hits: hits.slice(0, 6), subtotal_line: sub, deferred, empty, page: location.pathname });
  };
  return "tbt hazır";
})();
