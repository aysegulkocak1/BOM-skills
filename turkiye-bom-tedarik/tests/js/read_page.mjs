// assets/collector.js'i kaydedilmiş bir sayfa üzerinde çalıştırır: node read_page.mjs <collector> <html> <url> <vat-json>
import { parseHTML, DOMParser } from 'linkedom';
import fs from 'fs';
const [col, file, url, vat] = process.argv.slice(2);
const { document } = parseHTML(fs.readFileSync(file, 'utf8'));
Object.assign(globalThis, { window: globalThis, document, location: new URL(url), NodeFilter: { SHOW_TEXT: 4 }, DOMParser });
eval(fs.readFileSync(col, 'utf8'));
process.stdout.write(window.__tbt.readPage({ vat: JSON.parse(vat), max: 100 }));
