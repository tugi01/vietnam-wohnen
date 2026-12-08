// Vietnam Wohnen – Detail-Dienst.
// GET /detail?u=<Inserat-URL>: lädt die öffentliche Inseratseite eines der unten genannten Portale und liefert
// Preis, Fläche, Lage, Fotos und Beschreibung als JSON. Kein offener Proxy: nur die Adressmuster in PORTALS.
// Antworten liegen 7 Tage im Cloudflare-Cache (gelöschte Inserate 1 Tag), damit die Portale geschont werden.
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 ' +
  '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

// je Portal: Adressmuster, Cache-Präfix (bei geänderter Ausgabe hochzählen), Parser
const PORTALS = [
  { re: /^https:\/\/www\.dotproperty\.com\.vn\/en\/ads\/[^?#]+$/, key: 'dv1', parse: parseDotProperty },
  { re: /^https:\/\/mogi\.vn\/[^?#]+-id\d+$/, key: 'mg1', parse: parseMogi },
  { re: /^https:\/\/homedy\.com\/[^?#]+-es\d+$/, key: 'hd1', parse: parseHomedy },
  { re: /^https:\/\/rever\.vn\/thue\/[^?#]+$/, key: 'rv1', parse: parseRever },
  { re: /^https:\/\/alonhadat\.com\.vn\/[^?#]+-\d+\.html$/, key: 'al1', parse: parseAlonhadat },
  { re: /^https:\/\/muaban\.net\/bat-dong-san\/[^?#]+$/, key: 'mb1', parse: parseMuaban },
];

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (request.method !== 'GET') return new Response('Method not allowed', { status: 405 });
    if (url.pathname === '/detail') return detail(url, ctx);
    return new Response('Not found', { status: 404 });
  },
};

function json(obj, status = 200, maxAge = 86400) {
  return new Response(JSON.stringify(obj), { status, headers: {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
    'Cache-Control': `public, max-age=${maxAge}`,
    'X-Content-Type-Options': 'nosniff',
  } });
}

// caches.default richtet sich nach Cache-Control der gespeicherten Antwort; der Browser bekommt immer 1 Tag.
function withMaxAge(res, maxAge) {
  const h = new Headers(res.headers);
  h.set('Cache-Control', `public, max-age=${maxAge}`);
  return new Response(res.body, { status: res.status, headers: h });
}

async function detail(url, ctx) {
  const u = url.searchParams.get('u') || '';
  const portal = u.length < 600 ? PORTALS.find(p => p.re.test(u)) : null;
  if (!portal) return json({ ok: false, error: 'bad url' }, 400);
  const cache = caches.default;
  const key = new Request(`https://detail-cache.local/${portal.key}/${encodeURIComponent(u)}`);
  const hit = await cache.match(key);
  if (hit) return withMaxAge(hit, 86400);
  let r;
  try {
    r = await fetch(u, { headers: { 'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en' } });
  } catch {
    return json({ ok: false }, 502, 300);
  }
  if (r.status === 404 || r.status === 410) {
    const out = { ok: false, gone: true };
    ctx.waitUntil(cache.put(key, json(out, 200, 86400)));
    return json(out);
  }
  if (!r.ok) return json({ ok: false, status: r.status }, 502, 300);     // auch 403/429: nichts umgehen, nur kurz merken
  let d;
  try { d = portal.parse(await r.text(), u); } catch { return json({ ok: false }, 502, 300); }
  if (d === null) {                                    // Seite ohne Inserat (gelöscht/umgeleitet)
    const out = { ok: false, gone: true };
    ctx.waitUntil(cache.put(key, json(out, 200, 86400)));
    return json(out);
  }
  const out = { ok: true, ...d };
  ctx.waitUntil(cache.put(key, json(out, 200, 604800)));
  return json(out);
}

// ---------- Helfer ----------
const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0', ndash: '\u2013', mdash: '\u2014',
  hellip: '\u2026', rsquo: '\u2019', lsquo: '\u2018', rdquo: '\u201d', ldquo: '\u201c', bull: '\u2022',
  middot: '\u00b7', sup2: '\u00b2', deg: '\u00b0', times: '\u00d7', copy: '\u00a9', reg: '\u00ae',
  trade: '\u2122', euro: '\u20ac' };
function unescapeHtml(s) {
  return s.replace(/&(#[xX][0-9a-fA-F]+|#\d+|[a-zA-Z][a-zA-Z0-9]*);?/g, (m, e) => {
    if (e[0] === '#') {
      const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : m;
    }
    return Object.prototype.hasOwnProperty.call(ENT, e) ? ENT[e] : m;
  });
}
function visibleText(page) {
  const t = page.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<svg[\s\S]*?<\/svg>/g, '');
  return unescapeHtml(t.replace(/<[^>]+>/g, '|')).replace(/\s*\|[\s|]*/g, '|');
}
const htmlText = h => unescapeHtml(String(h || '').replace(/<br\s*\/?>|<\/p>|<\/li>/gi, '\n').replace(/<li[^>]*>/gi, '• ')
  .replace(/<[^>]+>/g, '')).replace(/[ \t]+\n/g, '\n').replace(/\n[ \t]+/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
const cut = (s, n) => [...s].slice(0, n).join('');
const num = s => { const x = parseFloat(String(s).replace(/,/g, '')); return x > 0 ? x : null; };
function poolOf(text, hasPool) {
  const t = text.toLowerCase();
  if (t.includes('private pool') || t.includes('pool villa') || t.includes('hồ bơi riêng')) return 'privat';
  if (hasPool || t.includes('swimming pool') || t.includes('communal pool') || t.includes('hồ bơi') || t.includes('bể bơi')) return 'gemeinschaft';
  return null;
}
function inVietnam(lat, lng) { return lat >= 8 && lat <= 23.6 && lng >= 102 && lng <= 110; }

// ---------- DotProperty Vietnam ----------
function parseDotProperty(page) {
  const vis = visibleText(page);
  if (!/var gps_lat|Full description|Key features/.test(page)) return null;
  const d = { price: null, size: null, beds: null, baths: null, built: null, built_src: null, pool: null,
    furniture: null, images: [], description: '', available: null, pets: null, updated: null, lat: null, lng: null };
  // Preis: nur als Monatsmiete übernehmen
  const pm = vis.match(/\|Rent:\s*₫\s*([\d,]+)\|\s*\/\s*([a-z]+)/i);
  if (pm && /month/i.test(pm[2])) d.price = Math.round(num(pm[1]));
  const f = label => { const m = vis.match(new RegExp('\\|' + label + ':\\s*([\\d.,]+)')); return m ? num(m[1]) : null; };
  d.beds = f('Beds'); d.baths = f('Baths');
  d.size = f('Usable area') || f('Living area') || f('Floor area') || f('Area') || f('Land area');
  const la = page.match(/var gps_lat\s*=\s*"(-?[\d.]+)"/), lo = page.match(/var gps_lon\s*=\s*"(-?[\d.]+)"/);
  if (la && lo && inVietnam(+la[1], +lo[1])) { d.lat = +(+la[1]).toFixed(6); d.lng = +(+lo[1]).toFixed(6); }
  // Fotos: je Bild die größte angebotene Fassung
  const byKey = new Map();
  for (const m of page.matchAll(/https:\/\/pix\.dotproperty\.co\.th\/([A-Za-z0-9=_-]+)/g)) {
    try {
      const j = JSON.parse(atob(m[1].replace(/-/g, '+').replace(/_/g, '/')));
      if (!j.key || !/^properties\//.test(j.key)) continue;
      const w = j.edits?.resize?.width || 0, old = byKey.get(j.key);
      if (!old || (w > old.w && w <= 1200)) byKey.set(j.key, { w, url: m[0] });
    } catch { /* keine Bildadresse */ }
  }
  d.images = [...byKey.values()].map(x => x.url).slice(0, 12);
  const dm = page.match(/Full description[\s\S]*?<h2[^>]*>[\s\S]*?<\/h2>\s*<div[^>]*>([\s\S]*?)(?:<div[^>]*>\s*Telephone number|<form|<\/div>)/);
  d.description = cut(htmlText(dm ? dm[1] : ''), 1500);
  const fac = (vis.match(/\|Facilities\|(.*?)\|Listing provided by/) || [, ''])[1];
  d.pool = poolOf(d.description, /Swimming pool/i.test(fac));
  const low = (d.description + ' ' + fac).toLowerCase();
  d.furniture = /fully[- ]furnished|full furniture|đầy đủ nội thất|full nội thất/.test(low) ? 'Fully furnished'
    : /partly furnished|partially furnished/.test(low) ? 'Partly furnished' : /unfurnished/.test(low) ? 'Unfurnished' : null;
  if (/pets? (?:are )?(?:allowed|friendly|welcome)|pet[- ]friendly/.test(low)) d.pets = 'allowed';
  const seller = vis.match(/\|Listing provided by :\|([^|]{2,80})\|/);
  if (seller) d.seller = seller[1].trim();
  return d;
}

// ---------- gemeinsame Helfer der vietnamesischen Portale ----------
const txt = s => unescapeHtml(String(s || '').replace(/<[^>]+>/g, ' ')).replace(/\s+/g, ' ').trim();
const one = (page, re) => { const m = page.match(re); return m ? m[1] : null; };
const vnNum = s => { const x = parseFloat(String(s).replace(/\./g, '').replace(',', '.')); return x > 0 ? x : null; };   // '1.550' -> 1550, '12,5' -> 12.5
// '12,5 Triệu/tháng', '3 triệu 300 nghìn', '1 tỷ' -> ₫ je Monat. Spannen: der untere Wert. 'Thỏa thuận' -> null
function vnPrice(text) {
  let t = String(text || '').toLowerCase();
  const rg = t.match(/^\s*([\d.,]+)\s*[-–]\s*[\d.,]+\s*(tỷ|triệu|tr\b|nghìn|ngàn)/);
  if (rg) t = rg[1] + ' ' + rg[2];
  let sum = 0, hit = false;
  for (const m of t.matchAll(/([\d.,]+)\s*(tỷ|triệu|tr\b|nghìn|ngàn)/g)) {
    const v = vnNum(m[1]); if (v == null) continue;
    sum += v * ({ 'tỷ': 1e9, 'triệu': 1e6, 'tr': 1e6, 'nghìn': 1e3, 'ngàn': 1e3 })[m[2]]; hit = true;
  }
  return hit && sum > 0 ? Math.round(sum) : null;
}
const geo = (lat, lng) => (lat && lng && inVietnam(+lat, +lng)) ? { lat: +(+lat).toFixed(6), lng: +(+lng).toFixed(6) } : { lat: null, lng: null };
const uniq = a => [...new Set(a.filter(Boolean))];
const furnitureOf = low => /đầy đủ nội thất|full nội thất|nội thất đầy đủ|fully[- ]furnished|full furniture/.test(low) ? 'Fully furnished'
  : /không nội thất|nhà trống|unfurnished/.test(low) ? 'Unfurnished' : null;
function base(d) {
  const desc = cut(d.description || '', 1500);
  return { price: d.price || null, size: d.size || null, beds: d.beds ?? null, baths: d.baths ?? null, built: null, built_src: null,
    pool: poolOf(desc, false), furniture: furnitureOf(desc.toLowerCase()), images: uniq(d.images || []).slice(0, 12), description: desc,
    available: null, pets: null, updated: d.updated || null, posted: d.posted || null, ...geo(d.lat, d.lng) };
}
const dmy = s => { const m = String(s || '').match(/(\d{2})\/(\d{2})\/(\d{4})/); return m ? `${m[3]}-${m[2]}-${m[1]}` : null; };

// ---------- Mogi ----------
function parseMogi(page) {
  if (!/info-content-body|id="top-media"/.test(page)) return null;
  const info = {};
  for (const m of page.matchAll(/<div class="info-attr clearfix">\s*<span>([\s\S]*?)<\/span>\s*<span>([\s\S]*?)<\/span>/g)) info[txt(m[1])] = txt(m[2]);
  const images = [...page.matchAll(/<div class="media-item">\s*<img[^>]*?(?:data-src|src)="(https?:\/\/[^"]+)"/g)].map(m => unescapeHtml(m[1]));
  const g = page.match(/google\.com\/maps\/embed\/v1\/place\?[^"]*?[?&;]q=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/);
  const n = one(page, /Data:\{"price":([\d.]+)/);
  const m2 = k => { const m = (info[k] || '').match(/^([\d.,]+)\s*m/); return m ? vnNum(m[1]) : null; };
  return base({ price: n ? Math.round(parseFloat(n)) : vnPrice(txt(one(page, /<div class="main-info">[\s\S]*?<div class="price">([\s\S]*?)<\/div>/))),
    size: m2('Diện tích sử dụng') || m2('Diện tích đất'), beds: parseInt(info['Phòng ngủ'], 10) || null, baths: parseInt(info['Nhà tắm'], 10) || null,
    images, description: htmlText(one(page, /<div class="info-content-body">([\s\S]*?)<\/div>/)), posted: dmy(info['Ngày đăng']),
    lat: g && g[1], lng: g && g[2] });
}

// ---------- Homedy ----------
function parseHomedy(page) {
  const body = page.slice(Math.max(0, page.indexOf('<body')));
  if (!/class="short-item"|description readmore/.test(body)) return null;
  const pairs = re => { const o = {}; for (const m of body.matchAll(re)) o[txt(m[1])] = txt(m[2]); return o; };
  const short = pairs(/<div class="short-item">\s*<span>([\s\S]*?)<\/span>\s*<strong>([\s\S]*?)<\/strong>/g);
  const info = pairs(/class="lb-code">([\s\S]*?)<\/p>\s*<p class="code">([\s\S]*?)<\/p>/g);
  const sz = (short['Diện tích'] || '').match(/([\d.,]+)/);
  const g = page.match(/_latitude\s*=\s*Number\((-?[\d.]+)\);\s*var _longtitude\s*=\s*Number\((-?[\d.]+)\)/);
  const title = txt(one(body, /<h1>([\s\S]*?)<\/h1>/));
  const bm = title.match(/(\d+)\s*(?:pn|p\.? ?ngủ|phòng ngủ)/i);
  return base({ price: vnPrice(short['Giá']), size: sz ? vnNum(sz[1]) : null, beds: bm ? +bm[1] : null,
    images: [...body.matchAll(/<a href="(https:\/\/img\.homedy\.com\/store\/images\/[^"]+)"/g)].map(m => m[1]),
    description: htmlText(one(body, /<div class="description readmore"[^>]*>([\s\S]*?)<\/div>/)), posted: dmy(info['Ngày đăng']),
    lat: g && g[1], lng: g && g[2] });
}

// ---------- Rever ----------
function parseRever(page) {
  const i = page.indexOf('<input name="lat" type="hidden"');
  if (i < 0) return null;
  const f = {};
  for (const m of page.slice(Math.max(0, i - 6000), i + 1500).matchAll(/<input name="([^"]+)" type="hidden" value="([^"]*)"/g)) f[m[1]] = unescapeHtml(m[2]);
  return base({ price: /^\d+$/.test(f.price || '') && +f.price > 0 ? +f.price : vnPrice(f['price-format']), size: parseFloat(f.area) || null,
    beds: /^\d+$/.test(f['num-bed-room'] || '') ? +f['num-bed-room'] : null,
    images: [...page.matchAll(/data-fancybox="listing-gallery"\s+data-src="(https:\/\/photo\.rever\.vn\/[^"]+)"/g)].map(m => m[1]),
    description: htmlText(one(page, /<p class="summary">([\s\S]*?)<\/p>/)),
    updated: dmy(one(page, /listing-date-updated">[\s\S]*?<strong>(\d{2}\/\d{2}\/\d{4})<\/strong>/)), lat: f.lat, lng: f.lon });
}

// ---------- Alonhadat ----------
function parseAlonhadat(page) {
  const a = page.indexOf('<article class="property"');
  if (a < 0) return null;
  const art = page.slice(a);
  const rows = {};
  for (const m of page.matchAll(/<td>([^<]{2,30})<\/td><td>([\s\S]*?)<\/td>/g)) rows[txt(m[1])] = txt(m[2]);
  const sz = art.match(/itemprop='floorSize'[\s\S]*?itemprop='value'>([\d.,]+)</);
  const pr = art.match(/itemprop='price' value='(\d*)'/);
  const sec = one(art, /<section class='images'>([\s\S]*?)<\/section>/) || '';
  const g = page.match(/ViewPropertyInFrame\(\s*["']?(-?\d+\.\d+)["']?\s*,\s*["']?(-?\d+\.\d+)/);
  return base({ price: pr && +pr[1] > 0 ? +pr[1] : null, size: sz ? vnNum(sz[1]) : null, beds: /^\d+$/.test(rows['Số phòng ngủ'] || '') ? +rows['Số phòng ngủ'] : null,
    images: [...sec.matchAll(/<img class='limage'[^>]*src='([^']+)'/g)].map(m => m[1].startsWith('http') ? m[1] : 'https://alonhadat.com.vn' + m[1]),
    description: htmlText(one(art, /<p itemprop='description'>([\s\S]*?)<\/p>/)),
    posted: one(art, /itemprop='datePosted' datetime='(\d{4}-\d{2}-\d{2})'/), lat: g && g[1], lng: g && g[2] });
}

// ---------- Muaban ----------
function parseMuaban(page) {
  const m = page.match(/<script id="__NEXT_DATA__"[^>]*>([\s\S]*?)<\/script>/);
  const c = m ? JSON.parse(m[1])?.props?.pageProps?.classified : null;
  if (!c || !c.id || c.is_expired) return null;
  let size = null, beds = null;
  for (const a of c.attributes || []) {
    const v = a.value || ''; let x;
    if (size == null && (x = v.match(/^\s*([\d.,]+)\s*m²/))) size = vnNum(x[1]);
    if (beds == null && (x = v.match(/^\s*(\d+)\s*PN\b/))) beds = +x[1];
  }
  const ll = String(c.lat_lng || '').match(/^\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$/);
  return base({ price: c.price || null, size, beds, images: (c.images || []).map(i => i && i.url),
    description: htmlText(String(c.body || '').replace(/<div class="phone-wrapper">[\s\S]*?<\/div>/g, '')),
    posted: (c.created_at || '').slice(0, 10) || null, updated: (c.publish_at || '').slice(0, 10) || null, lat: ll && ll[1], lng: ll && ll[2] });
}

export { parseDotProperty, parseMogi, parseHomedy, parseRever, parseAlonhadat, parseMuaban, vnPrice };   // für Tests
