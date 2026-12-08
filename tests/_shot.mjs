// Schnappschüsse der wichtigsten Ansichten (Hilfsmittel beim Entwickeln, kein Test)
import { createRequire } from 'module';
const { chromium } = createRequire(process.env.PW_FROM || '/Users/tugrulcinkaya/Projects/fashion-id/package.json')('playwright');
const URL = process.env.URL || 'http://127.0.0.1:8770/', OUT = process.env.OUT || '/tmp';
const b = await chromium.launch(); const ctx = await b.newContext({viewport:{width:393,height:852},deviceScaleFactor:2,isMobile:true,hasTouch:true,locale:'de-DE'});
const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type()==='error' && errs.push(m.text().slice(0,200)));
await p.goto(URL); await p.waitForTimeout(2500);
await p.screenshot({path: `${OUT}/1-start.png`});
console.log('stand:', await p.$eval('#stand', e => e.textContent), '| summary:', await p.$eval('#summary', e => e.textContent));
await p.click('[data-prov="da-nang"]'); await p.waitForSelector('.card'); await p.waitForTimeout(5000);
await p.screenshot({path: `${OUT}/2-list.png`});
console.log('cards', await p.$$eval('.card', c => c.length), await p.$eval('.card .price', e => e.textContent), '|', await p.$eval('#summary', e => e.textContent));
await p.click('#tabMap'); await p.waitForTimeout(3500); await p.screenshot({path: `${OUT}/3-map.png`});
await p.click('#tabInfo'); await p.waitForTimeout(800); await p.screenshot({path: `${OUT}/4-info.png`, fullPage:true});
await p.click('#tabList'); await p.waitForTimeout(500); await p.click('.card .body'); await p.waitForTimeout(3000); await p.screenshot({path: `${OUT}/5-detail.png`});
console.log('errors', errs);
await b.close();
