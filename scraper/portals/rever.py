"""rever.vn - rental list + ad page parser (Python 3 stdlib only).

Measured 8 Dec 2026, see REPORT-alonhadat-homedy-rever.md.

List URLs (all verified with HTTP 200):
  https://rever.vn/s/<province>/thue[/<type>][?page=<n>]
There is NO nationwide list (/s/viet-nam/thue = 0 results): one list per province slug.
24 ads per page, no page cap found (page 148 of 148 answered, page 149 is empty).
The list carries coordinates for every ad. robots.txt allows everything.
"""
import datetime as _dt
import html as _html
import json
import re

BASE = 'https://rever.vn'
PAGE_SIZE = 24

# type slug in the list URL -> (German kind, residential?)
KINDS = {
    'can-ho': ('Wohnung', True),
    'can-ho-dich-vu': ('Wohnung', True),        # serviced apartment
    'studio-flat': ('Wohnung', True),
    'nha-pho': ('Haus', True),
    'biet-thu': ('Villa', True),
    'office-tel': ('Buero', False),             # office/apartment hybrid, treated as non-residential
    'van-phong': ('Buero', False),
    'shop-house': ('Laden', False),
    'building-business': ('Gewerbe', False),
    'land-business': ('Gewerbeflaeche', False),
    'dat-nen': ('Grundstueck', False),
}
RESIDENTIAL_KINDS = ['can-ho', 'can-ho-dich-vu', 'studio-flat', 'nha-pho', 'biet-thu']
# 'Loại hình' text on the ad page -> type slug (seen on ad pages: 'Căn hộ', 'Nhà phố'; rest = menu names)
KIND_BY_NAME = {
    'căn hộ': 'can-ho', 'căn hộ dịch vụ': 'can-ho-dich-vu', 'căn hộ studio': 'studio-flat', 'studio': 'studio-flat',
    'nhà phố': 'nha-pho', 'biệt thự': 'biet-thu', 'officetel': 'office-tel', 'office-tel': 'office-tel',
    'văn phòng': 'van-phong', 'shophouse': 'shop-house', 'toà nhà kd': 'building-business',
    'mặt bằng kd': 'land-business', 'đất nền': 'dat-nen',
}
# rental counts measured on the probe day; every other province slug is untested
PROVINCES = {'ho-chi-minh': 3549, 'binh-duong': 39, 'dong-nai': 2, 'ha-noi': 1, 'long-an': 1,
             'ba-ria-vung-tau': 0, 'da-nang': 0, 'khanh-hoa': 0}


def list_url(page=1, prov='ho-chi-minh', kind=None):
    """prov: province slug (also district slugs such as 'quan-7' exist); kind: key of KINDS or None."""
    u = '%s/s/%s/thue' % (BASE, prov)
    if kind:
        u += '/' + kind
    if page and int(page) > 1:
        u += '?page=%d' % int(page)
    return u


def _txt(s):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def _price(label):
    """'13.5 tr/tháng' -> 13500000 (dot = decimal on rever). 'tỷ' = 1e9."""
    m = re.search(r'([\d.,]+)\s*(tỷ|tr|triệu|nghìn|ngàn|k)\s*/\s*tháng', (label or '').lower())
    if not m:
        return None
    mult = {'tỷ': 1e9, 'tr': 1e6, 'triệu': 1e6, 'nghìn': 1e3, 'ngàn': 1e3, 'k': 1e3}[m.group(2)]
    return int(round(float(m.group(1).replace(',', '')) * mult))


def _created(internal_id):
    """The internal id is '<13 digit number>_<n>'. The number reads as a Unix time in ms
    (1593056650312 -> 2020-06-25). That this is the creation time is an inference, not stated by rever."""
    m = re.match(r'(\d{13})_', internal_id or '')
    if not m:
        return None
    return _dt.datetime.fromtimestamp(int(m.group(1)) / 1000, _dt.timezone.utc).date().isoformat()


def _page_kind(html):
    m = re.search(r'<link rel="canonical" href="https://rever\.vn/s/[^/"]+/thue/([a-z-]+)"', html)
    return m.group(1) if m and m.group(1) in KINDS else None


def parse_list(html):
    """-> (items, total). kind is taken from the list URL (canonical link), the card itself has no type."""
    slug = _page_kind(html)
    items = []
    for c in html.split('<div id="property-rever-')[1:]:
        iid = c[:c.find('"')]
        rv = re.search(r'rv-id="([^"]+)"', c)
        a = re.search(r'<a class="listing-name" href="([^"]+)" title="([^"]*)"', c)
        if not (rv and a):
            continue
        it = {'id': 'rv-' + rv.group(1), 'url': a.group(1), 'title': _txt(a.group(2)), 'iid': iid}
        lat = lng = label = None
        m = re.search(r'setActiveMarker\((\{.*?\})\)', c)
        if m:
            try:
                j = json.loads(_html.unescape(m.group(1)))
                lat, lng, label = j.get('lat'), j.get('lon'), j.get('label')
            except ValueError:
                pass
        p = re.search(r'class="listing-price-link">(.*?)<i', c, re.S)
        it['price_text'] = _txt(p.group(1)) if p else label
        it['price'] = _price(it['price_text'])
        s = re.search(r'zmdi-photo-size-select-small"></i>\s*([\d.,]+)\s*m', c)
        it['size'] = float(s.group(1).replace(',', '')) if s else None
        b = re.search(r'zmdi-airline-seat-individual-suite"></i>\s*(\d+)', c)
        it['beds'] = int(b.group(1)) if b else None
        it['lat'] = lat if lat else None
        it['lng'] = lng if lng else None
        imgs = re.findall(r'data-src="(https://photo\.rever\.vn/[^"]+)"', c)
        it['img'] = imgs[0] if imgs else None
        it['n_images'] = len(imgs)
        it['posted'] = None                       # no date on the card (ad page has 'Cập nhật')
        it['created'] = _created(iid)             # inferred from the id, see _created
        blk = re.search(r'<div class="listing-address">(.*?)</div>', c, re.S)
        parts = [_txt(x).rstrip(',') for x in re.findall(r'<a [^>]*>(.*?)</a>', blk.group(1), re.S)] if blk else []
        it['prov'] = parts[-1] if parts else None
        it['area'] = parts[-2] if len(parts) >= 2 else None
        it['address'] = ', '.join(parts) or None
        it['kind_slug'] = slug
        it['kind'] = KINDS[slug][0] if slug else None
        it['res'] = KINDS[slug][1] if slug else None
        items.append(it)
    total = None
    m = re.search(r'<strong v-if="isFirstLoad">\s*\d+ trong số (\d+)', html)
    if m:
        total = int(m.group(1))
    return items, total


def parse_detail(html):
    i = html.find('<input name="lat" type="hidden"')
    f = dict(re.findall(r'<input name="([^"]+)" type="hidden" value="([^"]*)"', html[max(0, i - 6000):i + 1500])) if i > 0 else {}
    f = dict((k, _html.unescape(v)) for k, v in f.items())
    d = {}
    d['id'] = 'rv-' + f['rvid'] if f.get('rvid') else None
    d['iid'] = f.get('id')
    m = re.search(r'<link rel="canonical" href="([^"]+)"', html) or re.search(r'property="og:url" content="([^"]+)"', html)
    d['url'] = m.group(1) if m else None
    d['title'] = f.get('title') or None
    d['price'] = int(f['price']) if f.get('price', '').isdigit() and int(f['price']) > 0 else _price(f.get('price-format'))
    d['price_text'] = f.get('price-format')
    try:
        d['size'] = float(f['area']) if f.get('area') else None
    except ValueError:
        d['size'] = None
    d['beds'] = int(f['num-bed-room']) if f.get('num-bed-room', '').isdigit() else None
    try:
        d['lat'], d['lng'] = float(f['lat']), float(f['lon'])
    except (KeyError, ValueError):
        d['lat'] = d['lng'] = None
    if not d['lat'] or not d['lng']:
        d['lat'] = d['lng'] = None
    imgs = []
    for u in re.findall(r'data-fancybox="listing-gallery"\s+data-src="(https://photo\.rever\.vn/[^"]+)"', html):
        if u not in imgs:
            imgs.append(u)                          # .../1200x800/image.jpg ; /750x500/ also exists
    d['images'] = imgs
    d['img'] = imgs[0] if imgs else (f.get('thumbnail') or None)
    s = re.search(r'<p class="summary">(.*?)</p>', html, re.S)
    d['desc'] = _html.unescape(re.sub(r'<br\s*/?>', '\n', s.group(1))).strip() if s else None
    m = re.search(r'listing-date-updated">.*?<strong>(\d{2})/(\d{2})/(\d{4})</strong>', html, re.S)
    # rever shows only 'Cập nhật' (last update), no posting date
    d['posted'] = '%s-%s-%s' % (m.group(3), m.group(2), m.group(1)) if m else None
    d['created'] = _created(d['iid'])
    rows = dict((_txt(k), _txt(v)) for k, v in re.findall(
        r'<p class="left">(.*?)</p>\s*<p class="right[^"]*">(.*?)</p>', html, re.S))
    name = rows.get('Loại hình')
    slug = KIND_BY_NAME.get((name or '').lower())
    d['kind_slug'], d['kind_text'] = slug, name
    d['kind'] = KINDS[slug][0] if slug else None
    d['res'] = KINDS[slug][1] if slug else None
    d['prov'] = f.get('city') or None
    d['area'] = f.get('district') or None
    d['address'] = ', '.join(x for x in (f.get('street'), f.get('ward'), f.get('district'), f.get('city')) if x) or None
    return d


if __name__ == '__main__':
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    print('list_url(1) =', list_url(1))
    print('list_url(3) =', list_url(3))
    print("list_url(2, prov='binh-duong', kind='can-ho') =", list_url(2, prov='binh-duong', kind='can-ho'))
    for fn in ('rever_list1.html', 'rever_list2.html'):
        items, total = parse_list(open(os.path.join(here, fn), encoding='utf-8').read())
        n = len(items)
        print('\n== %s: %d items, total=%s' % (fn, n, total))
        for k in ('id', 'url', 'title', 'price', 'size', 'beds', 'lat', 'img', 'posted', 'kind', 'prov', 'area'):
            print('   %-7s filled in %2d/%d' % (k, sum(1 for x in items if x.get(k) is not None), n))
        for it in items[:2]:
            print(json.dumps(it, ensure_ascii=False, indent=1))
    for fn in ('rever_detail1.html', 'rever_detail2.html'):
        d = parse_detail(open(os.path.join(here, fn), encoding='utf-8').read())
        d['desc'] = (d['desc'] or '')[:160] + ' ... (%d chars)' % len(d['desc'] or '')
        d['images'] = d['images'][:2] + ['... %d images in total' % len(d['images'])]
        print('\n== %s' % fn)
        print(json.dumps(d, ensure_ascii=False, indent=1))
