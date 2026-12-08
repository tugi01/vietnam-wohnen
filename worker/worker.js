// Vietnam Wohnen – Detail-Dienst.
// GET /detail?u=<Inserat-URL>: lädt die öffentliche Inseratseite eines der unten genannten Portale und liefert
// Preis, Fläche, Lage, Fotos und Beschreibung als JSON. Kein offener Proxy: nur die Adressmuster in PORTALS.
// Antworten liegen 7 Tage im Cloudflare-Cache (gelöschte Inserate 1 Tag), damit die Portale geschont werden.
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 ' +
  '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

// je Portal: Adressmuster, Cache-Präfix (bei geänderter Ausgabe hochzählen), Parser
const PORTALS = [
  { re: /^https:\/\/www\.dotproperty\.com\.vn\/en\/ads\/[^?#]+$/, key: 'dv1', parse: parseDotProperty },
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
  if (!r.ok) return json({ ok: false }, 502, 300);     // auch 403/429: nichts umgehen, nur kurz merken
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

export { parseDotProperty };   // für tests/worker-check.mjs
