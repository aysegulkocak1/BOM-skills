// collector.js'in cartShipping()'ini bir sepet sayfasının görünen metni üzerinde çalıştırır
import { parseHTML } from 'linkedom';
import fs from 'fs';
const [col, txtFile] = process.argv.slice(2);
const { document } = parseHTML('<html><body></body></html>');
const text = fs.readFileSync(txtFile, 'utf8');
Object.defineProperty(document.body, 'innerText', { get: () => text });
Object.assign(globalThis, { window: globalThis, document, location: new URL('https://magaza.example/sepet'), NodeFilter: { SHOW_TEXT: 4 } });
eval(fs.readFileSync(col, 'utf8'));
process.stdout.write(window.__tbt.cartShipping());
