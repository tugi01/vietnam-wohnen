// Gyms aus data/gyms.json mit Sportart (Chromium + WebKit, iPhone-Größe).
// Vorher: python3 -m http.server 8770 -d site   und   site/data/vn-status.json = {"ready":true} mit gebauten Kacheln.
import { createRequire } from 'module';
const { webkit, chromium } = createRequire(process.env.PW_FROM || '/Users/tugrulcinkaya/Projects/fashion-id/package.json')('playwright');
const URL = process.env.URL || 'http://127.0.0.1:8770/', OUT = process.env.OUT || '/tmp', PROV = process.env.PROV || 'ho-chi-minh';
let fails = 0; const ok = (c, m) => { console.log((c ? '✓ ' : '✗ ') + m); if(!c) fails++; };
const SPORT = /Muay Thai|Kickboxen|Boxen|MMA|Kampfsport/;
for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]]) {
  const b = await bt.launch(); const ctx = await b.newContext({viewport:{width:393,height:852},deviceScaleFactor:2,isMobile:true,hasTouch:true,locale:'de-DE'});
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(URL); await p.waitForSelector('.provs button[data-prov]', {timeout: 15000});
  await p.click(`.provs button[data-prov="${PROV}"]`); await p.waitForSelector('.card');
  const s = await p.evaluate(() => { const ls = listRows.filter(l => l.lat != null);
    return {gyms: GYMS.length, dtv: GYMS.filter(g => g.dtv).length, n: ls.length, withGym: ls.filter(l => l.dist?.['Muay Thai']).length,
      sports: [...new Set(ls.map(l => l.dist?.['Muay Thai']?.sport).filter(Boolean))].slice(0, 6),
      chips: [...document.querySelectorAll('.card .dchip')].filter(c => /🥊/.test(c.textContent)).slice(0, 4).map(c => c.textContent.trim() + ' [' + c.title + ']'),
      body: /DTV/.test(document.body.innerText), sort: [...document.querySelectorAll('option[value="gym"],[data-sort="gym"]')].map(x => x.textContent)}; });
  ok(s.gyms > 400 && s.dtv === 0, `${name}: ${s.gyms} Gyms geladen, kein DTV in Vietnam`);
  ok(s.withGym === s.n && s.n > 0, `${name}: ${s.withGym} von ${s.n} Inseraten mit Weg zum Gym, Sportarten z. B. ${s.sports.join(' | ')}`);
  ok(s.chips.length > 0 && s.chips.every(c => SPORT.test(c)), `${name}: Marke nennt die Sportart: ${s.chips.join(' · ')}`);
  ok(!s.body && s.sort.every(x => x === 'Nähe Kampfsport'), `${name}: kein „DTV“ in der Liste, Sortierung heißt „${s.sort[0]}“`);
  await p.waitForTimeout(2500); await p.click('.card .body'); await p.waitForSelector('#detail:not([hidden]) dl');
  const d = await p.evaluate(() => { const dt = [...document.querySelectorAll('#detail dt')].find(x => /Kampfsport/.test(x.textContent)); return {k: dt?.textContent, v: dt?.nextElementSibling.textContent.replace(/\s+/g, ' ')}; });
  ok(d.k && /\((?:[^)]*)(Muay Thai|Kickboxen|Boxen|MMA|Kampfsport)[^)]*\)/.test(d.v), `${name}: Inserat nennt „${d.k}: ${d.v}“`);
  await p.waitForTimeout(600); await p.screenshot({path: `${OUT}/vn-gyms-detail-${name}.png`});
  await p.evaluate(() => { history.back(); }); await p.waitForFunction(() => document.querySelector('#detail').hidden);
  await p.screenshot({path: `${OUT}/vn-gyms-list-${name}.png`});
  await p.click('#tabMap'); await p.waitForTimeout(1500);
  await p.evaluate(() => { const g = GYMS.find(g => g.lat > 10.7 && g.lat < 10.85 && g.lng > 106.6 && g.lng < 106.75) || GYMS[0]; map.setView([g.lat, g.lng], 15, {animate: false}); });
  await p.waitForSelector('.poi', {timeout: 15000}); await p.waitForLoadState('networkidle'); await p.waitForTimeout(2500);   // Orte laden nach, danach wird die Ebene neu gebaut
  const m = await p.evaluate(() => { const ps = poisForMap().filter(x => x.cat === 'Muay Thai'); let hit; poiLayers['Muay Thai'].eachLayer(l => { hit = hit || l; }); hit.openPopup(); return {n: ps.length, lbl: [...document.querySelectorAll('[data-layer]')].map(x => x.title)}; });
  await p.waitForSelector('.leaflet-popup-content'); await p.waitForTimeout(500);
  const pop = await p.evaluate(() => document.querySelector('.leaflet-popup-content').innerText.replace(/\s+/g, ' '));
  ok(m.n > 0 && /Kampfsport/.test(pop) && /Sportart: /.test(pop) && SPORT.test(pop.split('Sportart: ')[1]), `${name}: Karte mit ${m.n} Gyms im Ausschnitt, Hinweis „${pop.slice(0, 140)}“`);
  ok(m.lbl.includes('Kampfsport') && !m.lbl.includes('Muay Thai'), `${name}: Kartenschalter heißt „Kampfsport“`);
  await p.screenshot({path: `${OUT}/vn-gyms-map-${name}.png`});
  ok(!errs.length, `${name}: keine Skriptfehler ${JSON.stringify(errs.slice(0, 3))}`);
  await b.close();
}
console.log(fails ? `${fails} FEHLER` : 'ALLES GRÜN'); process.exit(fails ? 1 : 0);
