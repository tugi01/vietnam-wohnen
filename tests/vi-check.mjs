// Übersetzung der Titel (site/vi.js) und Anzeige in der App (Chromium + WebKit).
// Vorher: python3 -m http.server 8770 -d site, gebaute Kacheln unter site/data/vn, vn-status.json {"ready":true}
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { viTitle } = require('../site/vi.js');
const { webkit, chromium } = createRequire(process.env.PW_FROM || '/Users/tugrulcinkaya/Projects/fashion-id/package.json')('playwright');
const URL = process.env.URL || 'http://127.0.0.1:8770/', OUT = process.env.OUT || '/tmp';
let fails = 0; const ok = (c, m) => { console.log((c ? '✓ ' : '✗ ') + m); if(!c) fails++; };

// 1. feste Beispiele: Begriffe übersetzt, Namen und Zahlen unverändert, nichts erfunden
const cases = [
  ['Cho thuê căn hộ 2PN full nội thất Q7, giá 12tr/tháng', /^Zu vermieten: Wohnung 2 Schlafzimmer voll möbliert Bezirk 7, Preis 12 Mio ₫ im Monat$/],
  ['Chung cư Harmona, Tân BÌnh:75m2, 2p ngủ, 2wc, Nội thất, 12,5tr/th', /Harmona, Tân BÌnh:75m2, 2 Schlafzimmer, 2 Bäder, Möbel, 12,5 Mio ₫ im Monat/],
  ['Cho thuê nhà mặt phố Cầu Giấy, DT 65m2, MT 4m, Giá 60tr', /Haus an der Straße Cầu Giấy, Fläche 65m2, Front 4m, Preis 60 Mio ₫/],
  ['Duplex ban công mới 100% ngay trung tâm Bình Thạnh', /Maisonette Balkon neu 100% direkt im Zentrum Bình Thạnh/],
  ['Siêu Phẩm Căn Hộ Full Nội Thất - Trường Chinh', /Trường Chinh$/],
  ['Căn hộ Q7, TP Hồ Chí Minh giá 8tr', /Ho-Chi-Minh-Stadt Preis 8 Mio ₫/],
  ['Ký Tú Xá Cao Cấp Điện Biên Phủ, giá từ 1tr8', /Điện Biên Phủ, Preis ab 1,8 Mio ₫/],
];
for(const [vi, rx] of cases){ const de = viTitle(vi); ok(rx.test(de || ''), `„${vi}“ wird „${de}“`); }
ok(viTitle('3 Bedroom Apartment for rent in The River Thủ Thiêm') === null, 'englischer Titel bleibt unübersetzt');
ok(viTitle('Studio apartment in District 1') === null, 'Titel ohne vietnamesische Zeichen bleibt unübersetzt');
ok(viTitle('Cho thuê căn hộ'.normalize('NFD')) === 'Zu vermieten: Wohnung', 'zerlegte Schriftzeichen (NFD) werden erkannt');
const bad = /Dollar|\$|Tunnel|Frieden|Papierbrücke|Neue Funk|See Chí/;
ok(!cases.some(([vi]) => bad.test(viTitle(vi) || '')), 'keine erfundenen Wörter');

// 2. in der App
for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]]) {
  const b = await bt.launch(); const ctx = await b.newContext({viewport:{width:393,height:852},deviceScaleFactor:2,isMobile:true,hasTouch:true,locale:'de-DE'});
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(URL); await p.waitForSelector('.provs button[data-prov], .card', {timeout: 20000});
  if(await p.$('.provs button[data-prov="ho-chi-minh"]')) await p.click('.provs button[data-prov="ho-chi-minh"]');
  await p.waitForSelector('.card'); await p.waitForTimeout(2500);
  const s = await p.evaluate(() => { const cs = [...document.querySelectorAll('.card')];
    const tr = cs.filter(c => c.querySelector('.otitle'));
    return {n: cs.length, tr: tr.length, ex: tr.slice(0, 3).map(c => c.querySelector('.title').textContent + ' ‹' + c.querySelector('.otitle').textContent + '›'),
      rows: listRows.length, all: listRows.filter(l => deTitle(l)).length,
      clip: tr.every(c => { const o = c.querySelector('.otitle'); return o.getBoundingClientRect().height < 22; })}; });
  ok(s.tr > 0 && s.ex.every(x => /Wohnung|Zimmer|Haus|Villa|Studio|Schlafzimmer|vermieten|Maisonette|Balkon/.test(x)), `${name}: ${s.tr} von ${s.n} Karten übersetzt, z. B. ${s.ex.join(' | ')}`);
  ok(s.clip, `${name}: Originaltitel einzeilig unter dem deutschen Titel`);
  console.log(`  ${name}: ${s.all} von ${s.rows} Inseraten im Ausschnitt haben einen deutschen Titel`);
  await p.screenshot({path: `${OUT}/vi-list-${name}.png`});
  const i = await p.evaluate(() => [...document.querySelectorAll('.card')].findIndex(c => c.querySelector('.otitle')));
  await p.locator('.card').nth(i).locator('.body').click(); await p.waitForSelector('#detail:not([hidden]) #dTitle');
  await p.waitForTimeout(3000);
  const d = await p.evaluate(() => ({h: document.querySelector('#dTitle').textContent, o: document.querySelector('#detail .otitle')?.textContent, oh: document.querySelector('#detail .otitle')?.getBoundingClientRect().height || 0, ow: document.querySelector('#detail .otitle')?.getBoundingClientRect().width || 0,
    g: document.querySelector('#detail .trl a')?.href || '', desc: !!document.querySelector('#detail p.desc')}));
  ok(d.oh >= 12 && d.ow > 200, `${name}: Originaltitel im Inserat sichtbar (${Math.round(d.ow)} × ${Math.round(d.oh)} px)`);
  ok(d.o && /^Originaltitel: /.test(d.o), `${name}: Inserat „${d.h}“ mit „${(d.o || '').slice(0, 80)}“`);
  ok(!d.desc || /^https:\/\/translate\.google\.com\/\?sl=vi&tl=de&op=translate&text=/.test(d.g), `${name}: Beschreibung ${d.g ? 'mit Knopf „Beschreibung mit Google übersetzen“' : 'ohne vietnamesischen Text'}`);
  await p.screenshot({path: `${OUT}/vi-detail-${name}.png`});
  ok(!errs.length, `${name}: keine Skriptfehler ${JSON.stringify(errs.slice(0, 3))}`);
  await b.close();
}
console.log(fails ? `${fails} FEHLER` : 'ALLES GRÜN'); process.exit(fails ? 1 : 0);
