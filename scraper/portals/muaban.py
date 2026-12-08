"""muaban.net rental parser (list + ad page). Python 3 stdlib only.

Measured 8 Dec 2026 (see REPORT-muaban-mogi.md):
- Next.js page, data in <script id="__NEXT_DATA__">, props.pageProps.classified.
- List: 20 items per page, ?page=N. Pages above 50 do NOT advance (cap 1000 items
  per list) -> split with `loc` (city / district slug) and/or `price=(lo, hi)`.
- classified.total counts live AND expired ads; expired ones (is_expired) come last.
- No coordinates: list has none, ad page has `lat_lng` but it was "" in 4 of 4 samples.
"""
import html as _html
import json
import re

BASE = 'https://muaban.net'

# residential list slugs (property_type id) -> all three together = all rental homes
KINDS = {'nha': 2811, 'can-ho': 2812, 'nha-tro-phong-tro': 1614}
# not wanted: 2814 'Văn phòng, mặt bằng' (offices, shops), 2815 'Nhà xưởng, kho, đất'
TYPE_KIND = {2811: 'Haus', 2812: 'Wohnung', 1614: 'Zimmer'}
SUBTYPE_KIND = {2582: 'Villa'}          # Biệt thự (child of 2811)
NON_RESIDENTIAL_TYPES = {2814, 2815}

# city id -> (name as the portal writes it, url slug); from the nationwide quicklink
# block on 8 Dec 2026 (only cities that had rental ads that day)
CITIES = {
    30: ('TP.HCM', 'ho-chi-minh'), 24: ('Hà Nội', 'ha-noi'), 15: ('Đà Nẵng', 'da-nang'),
    28: ('Hải Phòng', 'hai-phong'), 13: ('Cần Thơ', 'can-tho'), 19: ('Đồng Nai', 'dong-nai'),
    9: ('Bình Dương', 'binh-duong'), 40: ('Long An', 'long-an'), 37: ('Lâm Đồng', 'lam-dong'),
    2: ('Bà Rịa - Vũng Tàu', 'ba-ria-vung-tau'), 16: ('Đắk Lắk', 'dak-lak'),
    59: ('Tiền Giang', 'tien-giang'), 6: ('Bắc Ninh', 'bac-ninh'), 48: ('Quảng Nam', 'quang-nam'),
    33: ('Khánh Hòa', 'khanh-hoa'), 42: ('Nghệ An', 'nghe-an'), 1: ('An Giang', 'an-giang'),
    3: ('Bắc Giang', 'bac-giang'), 7: ('Bến Tre', 'ben-tre'), 8: ('Bình Định', 'binh-dinh'),
    10: ('Bình Phước', 'binh-phuoc'), 11: ('Bình Thuận', 'binh-thuan'), 20: ('Đồng Tháp', 'dong-thap'),
    21: ('Gia Lai', 'gia-lai'), 23: ('Hà Nam', 'ha-nam'), 27: ('Hải Dương', 'hai-duong'),
    29: ('Hậu Giang', 'hau-giang'), 31: ('Hòa Bình', 'hoa-binh'), 32: ('Hưng Yên', 'hung-yen'),
    34: ('Kiên Giang', 'kien-giang'), 41: ('Nam Định', 'nam-dinh'), 43: ('Ninh Bình', 'ninh-binh'),
    49: ('Quảng Ngãi', 'quang-ngai'), 50: ('Quảng Ninh', 'quang-ninh'), 52: ('Sóc Trăng', 'soc-trang'),
    54: ('Tây Ninh', 'tay-ninh'), 55: ('Thái Bình', 'thai-binh'), 57: ('Thanh Hóa', 'thanh-hoa'),
    58: ('Thừa Thiên Huế', 'thua-thien-hue'), 60: ('Trà Vinh', 'tra-vinh'),
    62: ('Vĩnh Long', 'vinh-long'), 63: ('Vĩnh Phúc', 'vinh-phuc'),
}
# price bands the site itself offers (VND / month); ?price=lo-hi includes both ends
PRICE_BANDS = [(0, 3000000), (3000000, 5000000), (5000000, 10000000), (10000000, 20000000),
               (20000000, 50000000), (50000000, 100000000), (100000000, 1000000000)]
MAX_PAGE = 50   # page 51+ returns a clamped window (measured)


def list_url(page=1, kind='can-ho', loc=None, price=None, sort=None):
    """kind: 'nha' | 'can-ho' | 'nha-tro-phong-tro' (or 'nha-dat' = everything incl.
    offices/land). loc: city slug ('ho-chi-minh') or district slug
    ('quan-tan-binh-ho-chi-minh'). price: (lo, hi) in VND. sort: 1 newest, 2 price up,
    3 price down."""
    u = '%s/bat-dong-san/cho-thue-%s' % (BASE, kind)
    if loc:
        u += '-' + loc
    q = []
    if price:
        q.append('price=%d-%d' % (int(price[0]), int(price[1])))
    if sort:
        q.append('sort=%d' % sort)
    if page and page > 1:
        q.append('page=%d' % page)
    return u + ('?' + '&'.join(q) if q else '')


def _next_data(page_html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page_html, re.S)
    if not m:
        raise ValueError('no __NEXT_DATA__ (blocked or layout changed)')
    return json.loads(m.group(1))


def _num(s):
    """'123,7' -> 123.7, '1.550' -> 1550.0 (Vietnamese number format)."""
    try:
        return float(s.replace('.', '').replace(',', '.'))
    except ValueError:
        return None


def _attrs(attributes):
    size = beds = None
    for a in attributes or []:
        v = a.get('value') or ''
        m = re.match(r'\s*([\d.,]+)\s*m²', v)
        if m and size is None:
            size = _num(m.group(1))
        m = re.match(r'\s*(\d+)\s*PN\b', v)
        if m and beds is None:
            beds = int(m.group(1))
    return size, beds


def _kind(ptype, psub):
    return SUBTYPE_KIND.get(psub) or TYPE_KIND.get(ptype)


def _latlng(s):
    # format when filled is UNVERIFIED (always "" in the samples); accept "lat,lng"
    m = re.match(r'\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$', s or '')
    if not m:
        return None, None
    return float(m.group(1)), float(m.group(2))


def _text(body):
    body = re.sub(r'<div class="phone-wrapper">.*?</div>', '', body or '', flags=re.S)
    body = re.sub(r'<br\s*/?>', '\n', body)
    body = _html.unescape(re.sub(r'<[^>]+>', '', body))
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+\n', '\n', body)).strip()


def parse_list(page_html):
    """-> (items, total). total = classified.total (live + expired ads of this list)."""
    c = _next_data(page_html)['props']['pageProps'].get('classified') or {}
    items = []
    for it in c.get('items') or []:
        size, beds = _attrs(it.get('attributes'))
        prov = area = None
        for l in it.get('locations_display') or []:
            if l.get('id') == it.get('city_id'):
                prov = l.get('name')
            elif l.get('id') == it.get('district_id'):
                area = l.get('name')
        if prov is None and it.get('city_id') in CITIES:
            prov = CITIES[it['city_id']][0]
        covers = it.get('covers') or []
        ptype = it.get('property_type')
        items.append({
            'id': 'mb-%d' % it['id'],
            'url': BASE + it['url'],
            'title': (it.get('title') or '').strip(),
            'price': it.get('price') or None,          # 0 = 'Thỏa thuận' (negotiable)
            'size': size,
            'beds': beds,
            'lat': None, 'lng': None,                  # not in the list
            'img': covers[0] if covers else None,
            'posted': (it.get('publish_at') or '')[:10] or None,
            'kind': _kind(ptype, it.get('property_subtype')),
            'prov': prov,
            'area': area,
            # extras
            'residential': ptype in TYPE_KIND,
            'expired': bool(it.get('is_expired')),
            'price_text': it.get('price_display'),
            'type_name': it.get('category_name'),
            'addr': it.get('location'),
            'n_images': it.get('total_images'),
            'summary': it.get('summary'),
        })
    return items, c.get('total')


def parse_detail(page_html):
    c = _next_data(page_html)['props']['pageProps']['classified']
    size, beds = _attrs(c.get('attributes'))
    locs = [b['name'] for b in c.get('breadcrumbs') or [] if b.get('loc')]
    prov = locs[0] if locs else (CITIES.get(c.get('city_id')) or (None,))[0]
    area = locs[1] if len(locs) > 1 else None
    images = [i.get('url') for i in c.get('images') or [] if i.get('url')]
    covers = c.get('covers') or []
    lat, lng = _latlng(c.get('lat_lng'))
    ptype = c.get('property_type')
    return {
        'id': 'mb-%d' % c['id'],
        'url': BASE + c['url'],
        'title': (c.get('title') or '').strip(),
        'price': c.get('price') or None,
        'size': size,
        'beds': beds,
        'lat': lat, 'lng': lng,
        'img': images[0] if images else (covers[0] if covers else None),
        'images': images,
        'desc': _text(c.get('body')),
        'posted': (c.get('publish_at') or '')[:10] or None,   # last bump/renewal
        'kind': _kind(ptype, c.get('property_subtype')),
        'prov': prov,
        'area': area,
        # extras
        'residential': ptype in TYPE_KIND,
        'rent': c.get('subcategory_id') == 46,
        'expired': bool(c.get('is_expired')),
        'created': (c.get('created_at') or '')[:10] or None,  # first publication
        'addr': c.get('address'),
        'price_text': c.get('price_display'),
        'params': {p.get('label'): re.sub(r'<[^>]+>', ' ', p.get('value') or '').strip()
                   for p in c.get('parameters') or []},
    }


if __name__ == '__main__':
    import os
    here = os.path.dirname(os.path.abspath(__file__))

    def load(name):
        with open(os.path.join(here, name), encoding='utf-8') as f:
            return f.read()

    print('list_url:', list_url(1), '|', list_url(3, kind='nha'), '|',
          list_url(2, kind='can-ho', loc='quan-tan-binh-ho-chi-minh', price=(5000000, 10000000), sort=2))
    keys = ('id', 'kind', 'price', 'size', 'beds', 'posted', 'prov', 'area', 'residential', 'expired')
    for name in ('muaban-list-1.html', 'muaban-list-2.html'):
        items, total = parse_list(load(name))
        print('\n== %s: %d items, total %s, residential %d, expired %d' % (
            name, len(items), total, sum(i['residential'] for i in items), sum(i['expired'] for i in items)))
        for i in items:
            print('  ' + ' | '.join(str(i[k]) for k in keys))
        print('  first item full:', json.dumps(items[0], ensure_ascii=False))
        assert len(items) == 20 and total and all(i['id'].startswith('mb-') and i['url'].startswith(BASE) for i in items)
    for name in ('muaban-detail-1.html', 'muaban-detail-2.html', 'muaban-detail-3.html'):
        d = parse_detail(load(name))
        show = dict(d, desc=d['desc'][:160] + ' …[%d chars]' % len(d['desc']))
        print('\n== %s\n%s' % (name, json.dumps(show, ensure_ascii=False, indent=1)))
        assert d['id'].startswith('mb-') and d['title'] and d['price'] and d['size'] and d['images'] and d['desc'] and d['prov']
    print('\nself-test ok')
