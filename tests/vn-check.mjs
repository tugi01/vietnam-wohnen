// Vietnam Wohnen – Gesamtprüfung im Browser (Chromium + WebKit, iPhone-Größe).
// Vorher: python3 -m http.server 8770 -d site   und   site/data/vn-status.json = {"ready":true} mit gebauten Kacheln.
// PROV=da-nang wählt die Provinz, in der geprüft wird (Standard: die erste in der Liste).
import { createRequire } from 'module';
const { webkit, chromium } = createRequire(process.env.PW_FROM || '/Users/tugrulcinkaya/Projects/fashion-id/package.json')('playwright');
const URL = process.env.URL || 'http://127.0.0.1:8770/', OUT = process.env.OUT || '/tmp', PROV = process.env.PROV || '';
let fails = 0; const ok = (c, m) => { console.log((c ? '✓ ' : '✗ ') + m); if(!c) fails++; };
// eigene Texte der App: kein Strich als Satzzeichen, kein Semikolon. Fremde Inhalte (Titel, Beschreibung, Ortsnamen) bleiben unberührt.
const punct = () => { const skip = '.title,.cdesc,.csights,.dchip,#dTitle,.ddesc,p.desc,.otitle,.leaflet-container,.plhits,dd,.srcline,.tag.area,.regionbar b,.provs,.placebar,.plrow,.plmine,table';
  const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for(let n; (n = w.nextNode());){ const el = n.parentElement; if(!el || el.closest(skip) || el.closest('script,style') || !el.getClientRects().length) continue;
    const t = n.textContent; if(/[–—;]| - /.test(t)) out.push(t.trim().slice(0, 80)); }
  return out; };

for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]]) {
  const b = await bt.launch(); const ctx = await b.newContext({viewport:{width:393,height:852},deviceScaleFactor:2,isMobile:true,hasTouch:true,locale:'de-DE'});
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(URL); await p.waitForSelector('.provs button[data-prov]', {timeout: 15000});
  // --- Start
  const st = await p.evaluate(() => ({title: document.title, h1: document.querySelector('#appTitle').textContent, stand: document.querySelector('#stand').textContent,
    provs: document.querySelectorAll('.provs button').length, chips: [...document.querySelectorAll('#placebar .pl')].map(x => x.textContent), sum: document.querySelector('#summary').textContent,
    thai: /Thailand|Krabi|Pattaya|฿|Baht/.test(document.body.innerText)}));
  ok(st.title === 'Vietnam Wohnen' && st.h1 === 'Vietnam Wohnen', `${name}: Titel „${st.title}“`);
  ok(/ganz Vietnam · [\d.]+ Inserate · Stand .* 1\s€\s=\s[\d.]+\s₫/.test(st.stand), `${name}: Kopfzeile „${st.stand}“`);
  ok(st.provs > 0 && st.chips[0] === 'Ganz Vietnam' && st.chips.includes('＋ Ort'), `${name}: ${st.provs} Provinzen zur Auswahl, Ortsknöpfe ${st.chips.join(' | ')}`);
  ok(!st.thai, `${name}: kein Thailand, Krabi, Pattaya oder Baht auf der Startseite`);
  let bad = await p.evaluate(punct); ok(!bad.length, `${name}: Start ohne Strich oder Semikolon in eigenen Texten ${JSON.stringify(bad)}`);
  // --- Liste
  await p.click(PROV ? `.provs button[data-prov="${PROV}"]` : '.provs button[data-prov]'); await p.waitForSelector('.card');
  const c0 = await p.evaluate(() => { const c = document.querySelector('.card'); return {price: c.querySelector('.price').textContent.replace(/\s+/g,' '), src: c.querySelector('.srcline').textContent, n: document.querySelectorAll('.card').length, sum: document.querySelector('#summary').textContent}; });
  ok(/^(ab )?[\d.]+ ₫ \/ Monat · ≈ [\d.]+ €/.test(c0.price), `${name}: Preis auf der Karte „${c0.price}“`);
  ok(c0.n > 0 && /im Ausschnitt/.test(c0.sum), `${name}: ${c0.n} Karten, „${c0.sum}“, Quelle „${c0.src}“`);
  const sorted = await p.evaluate(() => listRows.slice(0, 30).map(l => l.price)); ok(sorted.every((x, i) => !i || sorted[i-1] <= x), `${name}: Liste nach Preis aufsteigend`);
  // Fotos und Beschreibung kommen von der Originalseite, sobald die Karte sichtbar ist
  await p.waitForFunction(() => [...document.querySelectorAll('.card')].slice(0, 3).some(c => c.querySelectorAll('[data-gal] img').length > 1), null, {timeout: 30000}).catch(() => {});
  const g = await p.evaluate(() => { const cs = [...document.querySelectorAll('.card')].slice(0, 6); return {multi: cs.filter(c => c.querySelectorAll('[data-gal] img').length > 1).length, desc: cs.filter(c => c.querySelector('.cdesc')).length, broken: [...document.querySelectorAll('.card [data-gal] img[src]')].filter(i => i.complete && !i.naturalWidth).length}; });
  ok(g.multi >= 1, `${name}: ${g.multi} der ersten 6 Karten mit mehreren Fotos zum Wischen`);
  ok(g.desc >= 1, `${name}: ${g.desc} der ersten 6 Karten mit Beschreibung`);
  ok(g.broken === 0, `${name}: kein defektes Foto (${g.broken})`);
  // Preis der Karte = Preis der Originalseite (über den Detaildienst)
  const pc = await p.evaluate(async () => { const out = []; for(const l of listRows.slice(0, 4)){ const d = await TH.loadDetail(l) || l; const r = TH.detail.get(l.url); out.push([l.price, r && r.price, !!l.price_list]); } return out; });
  ok(pc.every(x => !x[1] || x[0] === x[1]), `${name}: Preis der Karte gleich Preis der Inseratseite ${JSON.stringify(pc)}`);
  // Mehr lesen
  await p.waitForTimeout(2500);   // Karten werden beim Nachladen ersetzt: erst zur Ruhe kommen lassen
  if(await p.$('.card .morebtn')){ await p.click('.card .morebtn'); await p.waitForTimeout(700); ok(await p.$eval('.cdesc.open', () => true).catch(() => false) && await p.$eval('#detail', d => d.hidden), `${name}: „Mehr lesen“ klappt den Text auf, Inserat bleibt zu`); }
  // Vollbild
  const gsel = '.card:has([data-gal] img + img) [data-gal] img';
  if(await p.$(gsel)){ await p.$eval(gsel, i => i.click()); await p.waitForTimeout(700);
    const lb = await p.evaluate(() => { const l = document.querySelector('#lightbox'); return l && !l.hidden ? {n: l.querySelectorAll('.lbslide').length, detail: !document.querySelector('#detail').hidden} : null; });
    ok(lb && lb.n > 1 && !lb.detail, `${name}: Foto antippen öffnet Vollbild mit ${lb?.n} Fotos`);
    await p.goBack(); await p.waitForTimeout(500); ok(await p.$eval('#lightbox', l => l.hidden), `${name}: Zurück schließt das Vollbild`); }
  // --- Inserat öffnen
  await p.click('.card .body'); await p.waitForFunction(() => !document.querySelector('#detail').hidden); await p.waitForTimeout(2500);
  const d = await p.evaluate(() => { const s = document.querySelector('#detail'); return {t: s.innerText, link: [...s.querySelectorAll('a')].map(a => a.href).find(h => /dotproperty|muaban|mogi|alonhadat|homedy|rever/.test(h)) || ''}; });
  ok(/₫ \/ Monat/.test(d.t) && /Portal/.test(d.t), `${name}: Inserat zeigt Miete und Portal`);
  ok(!!d.link, `${name}: Link zum Original ${d.link.slice(0, 60)}`);
  ok(!/undefined|NaN|\[object/.test(d.t), `${name}: keine „undefined“ oder „NaN“ im Inserat`);
  bad = await p.evaluate(punct); ok(!bad.length, `${name}: Inserat ohne Strich oder Semikolon in eigenen Texten ${JSON.stringify(bad)}`);
  await p.screenshot({path: `${OUT}/vn-detail-${name}.png`});
  await p.evaluate(() => closeSheets()); await p.waitForFunction(() => document.querySelector('#detail').hidden); await p.waitForTimeout(300);
  // --- Merken
  await p.click('.card .fav'); await p.waitForTimeout(300); ok(/\(1\)/.test(await p.$eval('#tabFav', e => e.textContent)), `${name}: Merken zählt 1`);
  await p.click('#tabFav'); await p.waitForTimeout(400); ok(await p.$$eval('.card', c => c.length) === 1, `${name}: Merkliste zeigt 1 Inserat`);
  await p.click('.card .fav'); await p.click('#tabList'); await p.waitForSelector('.card');
  // --- Filter
  await p.click('#filterBtn'); await p.waitForTimeout(400);
  const before = await p.evaluate(() => listRows.length);
  await p.$eval('#fPrice', (e) => { const m = listRows[Math.floor(listRows.length / 2)].price; e.value = Math.max(+e.min, Math.floor(m / 1e6) * 1e6); e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); });
  await p.waitForTimeout(500);
  const f = await p.evaluate(() => ({o: document.querySelector('#oPrice').textContent, n: listRows.length, max: Math.max(...listRows.map(l => l.price)), lim: +document.querySelector('#fPrice').value}));
  ok(/₫ \(≈ [\d.]+ €\)/.test(f.o) && f.n <= before && f.max <= f.lim, `${name}: Filter „Miete bis ${f.o}“: ${f.n} von ${before}, teuerstes ${f.max.toLocaleString('de-DE')} ₫`);
  bad = await p.evaluate(punct); ok(!bad.length, `${name}: Filter ohne Strich oder Semikolon ${JSON.stringify(bad)}`);
  await p.click('#fReset'); await p.evaluate(() => closeSheets()); await p.waitForFunction(() => document.querySelector('#filters').hidden); await p.waitForTimeout(300);
  // --- Karte
  await p.click('#tabMap'); await p.waitForTimeout(3000);
  const m = await p.evaluate(() => ({pins: document.querySelectorAll('.pin').length, txt: [...document.querySelectorAll('.pin')].slice(0, 3).map(x => x.textContent), tiles: document.querySelectorAll('.leaflet-tile-loaded').length, hint: document.querySelector('#mapHint').textContent,
    dots: (typeof layer !== 'undefined' && layer ? layer.getLayers().length : 0) + document.querySelectorAll('.bubble').length}));
  // weit herausgezoomt zeigt die Karte Punkte oder Blasen, nah dran Preisschilder
  ok(m.pins > 0 ? m.txt.every(t => /(Mio|Tsd) ₫/.test(t)) : m.dots > 0, `${name}: Karte mit ${m.pins} Preisschildern${m.pins ? `, z. B. „${m.txt[0]}“` : ` und ${m.dots} Punkten`} („${m.hint}“)`);
  ok(m.tiles > 0, `${name}: Kartenbild geladen (${m.tiles} Kacheln)`);
  await p.screenshot({path: `${OUT}/vn-map-${name}.png`});
  // --- Infos
  await p.click('#tabInfo'); await p.waitForTimeout(800);
  const inf = await p.$eval('#info', e => e.innerText);
  ok(/Vietnam: was in der App steckt/.test(inf) && /Inserate je Provinz/.test(inf) && /Lage genau bekannt/.test(inf), `${name}: Infos mit Zahlen und Provinztabelle`);
  ok(/Wetter/.test(inf) && /Da Nang/.test(inf), `${name}: Wettervergleich für Vietnam`);
  ok(/Impressum/.test(inf) && /Datenschutz/.test(inf), `${name}: Impressum und Datenschutz verlinkt`);
  bad = await p.evaluate(punct); ok(!bad.length, `${name}: Infos ohne Strich oder Semikolon ${JSON.stringify(bad)}`);
  // --- Meine Orte
  await p.click('#tabList'); await p.click('#placebar [data-pl="__add"]'); await p.waitForTimeout(400);
  const sug = await p.$$eval('#plSugg .pl', x => x.map(y => y.textContent)); ok(sug.length > 20 && sug.some(t => /Hoi An/.test(t)) && !sug.some(t => /Pattaya|Krabi|Phuket/.test(t)), `${name}: ${sug.length} vietnamesische Ortsvorschläge`);
  await p.evaluate(() => closeSheets());
  await p.click('#placebar [data-pl="0"]'); await p.waitForTimeout(2500);
  ok(await p.$eval('#placebar [data-pl="0"]', e => e.classList.contains('on')), `${name}: Ortsknopf „${await p.$eval('#placebar [data-pl="0"]', e => e.textContent)}“ öffnet die Gegend`);
  // --- Datenschutz
  await p.goto(URL + 'datenschutz.html'); const ds = await p.evaluate(() => document.body.innerText);
  ok(/Vietnam Wohnen/.test(ds) && /vietnam-wohnen-img\.tugrulc\.workers\.dev/.test(ds) && !/Thailand|krabi|FazWaz/i.test(ds), `${name}: Datenschutzseite nennt die richtige App und den richtigen Dienst`);
  ok(!/[–—;]/.test(ds), `${name}: Datenschutzseite ohne Strich oder Semikolon`);
  ok(!errs.length, `${name}: keine Skriptfehler ${JSON.stringify(errs.slice(0, 3))}`);
  await b.close();
}
console.log(fails ? `\n${fails} FEHLER` : '\nAlles in Ordnung');
process.exit(fails ? 1 : 0);
