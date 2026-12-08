"""mogi.vn rental parser (list + ad page). Python 3 stdlib only.

Measured 8 Dec 2026 (see REPORT-muaban-mogi.md):
- Server-rendered HTML (AngularJS shell), 15 ads per page, ?cp=N, no page cap found
  (thue-can-ho: cp=2146 is the last page with 11 ads = 32.186 total, cp=2147 is empty).
- Coordinates only on the ad page: Google Maps embed iframe `...&q=<lat>,<lng>`.
- robots.txt disallows /api/, /template/, /MarketPrice/, /Property/, /trang-ca-nhan/:
  never fetch those (sidebar, similar ads and market price come from /template/).
"""
import datetime
import html as _html
import re

BASE = 'https://mogi.vn'

# residential list slugs; all three together = all rental homes (filterData.pid 1 / 3 / 7)
KINDS = ('thue-nha', 'thue-can-ho', 'thue-phong-tro-nha-tro')
# not wanted: thue-mat-bang-cua-hang-shop, thue-van-phong, thue-nha-xuong-kho-bai-dat

# type slug inside the ad URL (https://mogi.vn/<district>/<type-slug>/<title>-id<id>)
TYPE_KIND = {
    'thue-nha-mat-tien-pho': 'Haus', 'thue-nha-hem-ngo': 'Haus', 'thue-duong-noi-bo': 'Haus',
    'thue-nha-biet-thu-lien-ke': 'Villa',      # biệt thự / liền kề (villa, terraced villa)
    'thue-can-ho-chung-cu': 'Wohnung', 'thue-can-ho-dich-vu': 'Wohnung',
    'thue-can-ho-penthouse': 'Wohnung', 'thue-can-ho-tap-the-cu-xa': 'Wohnung',
    'thue-can-ho-officetel': 'Wohnung',        # listed under 'Căn hộ' by the portal
    'thue-phong-tro-khu-nha-tro': 'Zimmer', 'thue-phong-tro-loi-di-rieng': 'Zimmer',
    'thue-phong-tro-o-ghep': 'Zimmer',
}
_UNITS = {'tỷ': 10 ** 9, 'triệu': 10 ** 6, 'nghìn': 10 ** 3, 'ngàn': 10 ** 3}


def list_url(page=1, kind='thue-can-ho', prov=None, district=None):
    """kind: one of KINDS (or 'thue-nha-dat' = everything incl. shops/land, or a type
    slug like 'thue-can-ho-chung-cu'). prov: province slug ('ho-chi-minh', 'ha-noi',
    'da-nang', 'binh-duong'); district: 'quan-3' (needs prov)."""
    parts = [BASE]
    if prov:
        parts.append(prov)
        if district:
            parts.append(district)
    parts.append(kind)
    u = '/'.join(parts)
    return u + ('?cp=%d' % page if page and page > 1 else '')


def _txt(s):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', '', s or ''))).strip()


def _int(s):
    s = re.sub(r'[^\d]', '', s or '')
    return int(s) if s else None


def _price(text):
    """'3 triệu 300 nghìn' -> 3300000, '1 tỷ 200 triệu' -> 1200000000, else None."""
    total, found = 0, False
    for num, unit in re.findall(r'([\d.,]+)\s*(tỷ|triệu|nghìn|ngàn)', (text or '').lower()):
        total += float(num.replace('.', '').replace(',', '.')) * _UNITS[unit]
        found = True
    return int(round(total)) if found else None


def _date(text, today=None):
    text = (text or '').strip().lower()
    today = today or (datetime.datetime.utcnow() + datetime.timedelta(hours=7)).date()
    if text == 'hôm nay':
        return today.isoformat()
    if text == 'hôm qua':
        return (today - datetime.timedelta(days=1)).isoformat()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})$', text)
    if m:
        return '%s-%02d-%02d' % (m.group(3), int(m.group(2)), int(m.group(1)))
    return None        # other wordings not seen in the samples


def _kind_from_url(url):
    m = re.match(r'https?://mogi\.vn/(?:[^/]+/)+?((?:thue|mua)-[^/]+)/[^/]+-id\d+', url or '')
    slug = m.group(1) if m else None
    return TYPE_KIND.get(slug), slug


def full_image(url):
    """list thumbnail -> full size (same file without the thumb-* folder; compared on
    one ad only)."""
    return re.sub(r'/images/thumb-[a-z]+/', '/images/', url or '') or None


def parse_list(page_html, today=None):
    """-> (items, total). today: date used for 'Hôm nay' / 'Hôm qua' (default: now, UTC+7)."""
    m = re.search(r'<b>[\d.]+ - [\d.]+</b> trong <b>([\d.]+)</b>', page_html)
    total = _int(m.group(1)) if m else None
    s = page_html.find('<ul class="props"')
    e = page_html.find('class="paging"', s)
    block = page_html[s:e if e > 0 else len(page_html)] if s >= 0 else ''
    items = []
    for li in block.split('<div class="prop-img"')[1:]:
        m = re.search(r'<a class="link-overlay" href="([^"]+-id(\d+))"', li)
        if not m:
            continue
        url, pid = _html.unescape(m.group(1)), m.group(2)
        kind, slug = _kind_from_url(url)
        img = re.search(r'data-src="([^"]+)"', li) or re.search(r'srcset="[^"]*?(https://\S+/thumb-small/\S+)\s', li) \
            or re.search(r'srcset="(https://\S+)', li)
        addr = _txt((re.search(r'class="prop-addr">(.*?)</div>', li, re.S) or [None, ''])[1])
        area, _, prov = addr.rpartition(', ')
        attrs = [_txt(a) for a in re.findall(r'<li>(.*?)</li>', li, re.S)]
        size = beds = None
        for a in attrs:
            ms = re.match(r'([\d.,]+)\s*m2?', a)
            if ms and size is None and 'm' in a:
                size = float(ms.group(1).replace('.', '').replace(',', '.'))
            mb = re.match(r'(\d+)\s*PN', a)
            if mb:
                beds = int(mb.group(1)) or None          # '0 PN' = not given
        price_text = _txt((re.search(r'class="price">(.*?)</div>', li, re.S) or [None, ''])[1])
        items.append({
            'id': 'mg-' + pid,
            'url': url,
            'title': _txt((re.search(r'class="prop-title">(.*?)</h2>', li, re.S) or [None, ''])[1]),
            'price': _price(price_text),
            'size': size,
            'beds': beds,
            'lat': None, 'lng': None,                    # not in the list
            'img': img.group(1) if img else None,
            'posted': _date((re.search(r'class="prop-created">(.*?)</div>', li, re.S) or [None, ''])[1], today),
            'kind': kind,
            'prov': prov or None,
            'area': area or None,
            # extras
            'residential': kind is not None,
            'type_slug': slug,
            'price_text': price_text,
            'n_images': _int((re.search(r'class="total">.*?<span>(\d+)</span>', li, re.S) or [None, ''])[1]),
            'promoted': 'up-item' in li,                 # pinned ads: repeat on later pages
        })
    return items, total


def parse_detail(page_html):
    def one(rx, flags=re.S):
        m = re.search(rx, page_html, flags)
        return m.group(1) if m else None

    url = _html.unescape(one(r'<link rel="canonical" href="([^"]+)"') or one(r'property="og:url" content="([^"]+)"') or '')
    info = {_txt(k): _txt(v) for k, v in re.findall(
        r'<div class="info-attr clearfix">\s*<span>(.*?)</span>\s*<span>(.*?)</span>', page_html, re.S)}
    pid = info.get('Mã BĐS') or (re.search(r'-id(\d+)$', url) or [None, None])[1]
    kind, slug = _kind_from_url(url)
    gal = one(r'<div id="top-media"[^>]*>(.*?)<div class="gallery-counter"') or ''
    images = [_html.unescape(u) for u in re.findall(r'<img[^>]*?(?:data-src|src)="(https?://[^"]+)"', gal)]
    crumbs = re.findall(r'property="item" typeof="WebPage" href="([^"]+)" title="([^"]*)"', page_html)
    addr = _txt(one(r'<div class="address">(.*?)</div>'))
    prov = _html.unescape(crumbs[2][1]) if len(crumbs) > 2 else (addr.rpartition(', ')[2] or None)
    area = _html.unescape(crumbs[3][1]) if len(crumbs) > 3 else None
    m = re.search(r'google\.com/maps/embed/v1/place\?[^"]*?[?&;]q=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)', page_html)
    lat, lng = (float(m.group(1)), float(m.group(2))) if m else (None, None)
    if lat == 0 and lng == 0:
        lat = lng = None
    num = one(r'Data:\{"price":([\d.]+)')
    price_text = _txt(one(r'<div class="main-info">.*?<div class="price">(.*?)</div>'))
    price = int(float(num)) if num else _price(price_text)

    def m2(key):
        ms = re.match(r'([\d.,]+)\s*m', info.get(key, ''))
        return float(ms.group(1).replace('.', '').replace(',', '.')) if ms else None

    body = one(r'<div class="info-content-body">(.*?)</div>') or ''
    desc = _html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', '\n', body)))
    desc = re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+\n', '\n', desc)).strip()
    return {
        'id': 'mg-%s' % pid,
        'url': url,
        'title': _txt(one(r'<div class="title">.*?<h1>(.*?)</h1>')),   # a sticker <span> may precede the h1
        'price': price or None,
        'size': m2('Diện tích sử dụng') or m2('Diện tích đất'),
        'beds': _int(info.get('Phòng ngủ')),
        'lat': lat, 'lng': lng,
        'img': images[0] if images else None,
        'images': images,
        'desc': desc,
        'posted': _date(info.get('Ngày đăng')),
        'kind': kind,
        'prov': prov,
        'area': area,
        # extras
        'residential': kind is not None,
        'type_slug': slug,
        'addr': addr,
        'price_text': price_text,
        'land_size': m2('Diện tích đất'),
        'baths': _int(info.get('Nhà tắm')),
    }


if __name__ == '__main__':
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))

    def load(name):
        with open(os.path.join(here, name), encoding='utf-8') as f:
            return f.read()

    day = datetime.date(2026, 12, 8)      # the samples were fetched on this day
    print('list_url:', list_url(1), '|', list_url(3, kind='thue-nha'), '|',
          list_url(2, kind='thue-can-ho', prov='ho-chi-minh', district='quan-3'))
    keys = ('id', 'kind', 'price', 'size', 'beds', 'posted', 'prov', 'area', 'residential', 'promoted')
    for name in ('mogi-list-1.html', 'mogi-list-2.html'):
        items, total = parse_list(load(name), today=day)
        print('\n== %s: %d items, total %s, residential %d' % (
            name, len(items), total, sum(i['residential'] for i in items)))
        for i in items:
            print('  ' + ' | '.join(str(i[k]) for k in keys))
        print('  first item full:', json.dumps(items[0], ensure_ascii=False))
        assert len(items) == 15 and total and all(
            i['id'].startswith('mg-') and i['price'] and i['size'] and i['img'] and i['posted'] and i['prov'] for i in items)
    for name in ('mogi-detail-1.html', 'mogi-detail-2.html', 'mogi-detail-3.html'):
        d = parse_detail(load(name))
        show = dict(d, desc=d['desc'][:160] + ' …[%d chars]' % len(d['desc']))
        print('\n== %s\n%s' % (name, json.dumps(show, ensure_ascii=False, indent=1)))
        assert d['id'].startswith('mg-') and d['title'] and d['price'] and d['size'] and d['lat'] and d['lng'] \
            and d['images'] and d['desc'] and d['posted'] and d['prov'] and d['kind']
    print('\nself-test ok')
