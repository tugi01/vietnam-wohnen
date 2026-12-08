"""homedy.com - rental list + ad page parser (Python 3 stdlib only).

Measured 8 Dec 2026, see REPORT-alonhadat-homedy-rever.md.

List URLs (verified with HTTP 200 unless marked):
  https://homedy.com/cho-thue-nha-dat[/p<n>]                 all rentals nationwide
  https://homedy.com/cho-thue-<category>[/p<n>]              one category nationwide
  https://homedy.com/cho-thue-nha-dat-<province>[/p<n>]      one province
  https://homedy.com/cho-thue-can-ho-<province|district>[/p<n>]   category + place
18 ads per page. HARD CAP: page 200 is the last one that answers (3.600 ads per list);
p201 and above silently return page 1 again -> always compare the active page with the one asked
(page_index()). Lists above 3.600 ads must be split by category + province (+ district).
robots.txt: Disallow /*amp*, /*-bg*, /js/ -> never build URLs containing 'amp' or '-bg'.
"""
import datetime as _dt
import html as _html
import re

BASE = 'https://homedy.com'
PAGE_SIZE = 18
MAX_PAGE = 200

# list slug -> (short slug used in item URLs and in category+place URLs, German kind, residential?)
CATEGORIES = {
    'can-ho-chung-cu': ('can-ho', 'Wohnung', True),
    'nha-rieng': ('nha-rieng', 'Haus', True),
    'nha-biet-thu-lien-ke': ('nha-biet-thu-lien-ke', 'Villa', True),
    'nha-tro-phong-tro': ('nha-tro-phong-tro', 'Zimmer', True),
    'nha-mat-pho': ('nha-mat-pho', 'Haus', None),          # street-front house: living or business, check text
    'nha-pho-thuong-mai-shophouse': ('nha-pho-thuong-mai-shophouse', 'Laden', False),
    'van-phong': ('van-phong', 'Buero', False),
    'co-working-space': ('co-working-space', 'Buero', False),
    'cua-hang-mat-bang-ban-le': ('cua-hang-mat-bang-ban-le', 'Laden', False),
    'dat-nha-xuong-kho-bai': ('dat-nha-xuong-kho-bai', 'Lager', False),
    'bat-dong-san-khac': ('bat-dong-san-khac', 'Sonstiges', False),
}
RESIDENTIAL = ['can-ho-chung-cu', 'nha-rieng', 'nha-biet-thu-lien-ke', 'nha-tro-phong-tro']
# 'Loại hình' on the ad page (seen: 'Căn hộ', 'Nhà trọ, phòng trọ'; the others are the menu names, unverified there)
KIND_BY_NAME = {
    'căn hộ': 'can-ho-chung-cu', 'căn hộ chung cư': 'can-ho-chung-cu', 'nhà riêng': 'nha-rieng',
    'nhà biệt thự, liền kề': 'nha-biet-thu-lien-ke', 'biệt thự': 'nha-biet-thu-lien-ke',
    'nhà liền kề': 'nha-biet-thu-lien-ke', 'nhà trọ, phòng trọ': 'nha-tro-phong-tro',
    'nhà mặt phố': 'nha-mat-pho', 'nhà phố thương mại': 'nha-pho-thuong-mai-shophouse',
    'văn phòng': 'van-phong', 'co-working space': 'co-working-space',
    'cửa hàng, mặt bằng bán lẻ': 'cua-hang-mat-bang-ban-le', 'đất, nhà xưởng, kho bãi': 'dat-nha-xuong-kho-bai',
    'bất động sản khác': 'bat-dong-san-khac',
}
# province slugs linked on the nationwide list on the probe day (only provinces that had rentals are linked)
PROVINCES = ['tp-ho-chi-minh', 'ha-noi', 'binh-duong', 'da-nang', 'dong-nai', 'hung-yen', 'can-tho',
             'ba-ria-vung-tau', 'khanh-hoa', 'lam-dong', 'hai-phong', 'long-an', 'quang-ninh', 'bac-ninh',
             'binh-dinh', 'binh-thuan', 'vinh-phuc', 'thua-thien-hue', 'bac-giang', 'phu-tho']
# extra province slugs linked on the apartment list: an-giang, ha-nam, ha-tinh, hai-duong, phu-yen


def list_url(page=1, cat='nha-dat', loc=None):
    """cat: 'nha-dat' (all) or key of CATEGORIES; loc: province or district slug such as 'ha-noi',
    'tp-ho-chi-minh', 'quan-tan-binh-tp-ho-chi-minh'. Verified combinations: cat only, loc only,
    can-ho-chung-cu + loc. Other category + loc combinations follow the item URL pattern (unverified)."""
    if loc:
        short = 'nha-dat' if cat == 'nha-dat' else CATEGORIES[cat][0]
        u = '%s/cho-thue-%s-%s' % (BASE, short, loc)
    else:
        u = '%s/cho-thue-%s' % (BASE, cat)
    if page and int(page) > 1:
        if int(page) > MAX_PAGE:
            raise ValueError('homedy answers page 1 for p%d (cap %d), split the list instead' % (page, MAX_PAGE))
        u += '/p%d' % int(page)
    return u


def page_index(html):
    """page number the server really delivered (p201+ fall back to 1)."""
    m = re.search(r'"PageIndex":(\d+),"PageSize":\d+', html)
    return int(m.group(1)) if m else None


def _txt(s):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def _num(s):
    """'12,5' -> 12.5 ; '1.250' -> 1250 (Vietnamese format)."""
    try:
        return float(str(s).strip().replace('.', '').replace(',', '.'))
    except (TypeError, ValueError):
        return None


_UNIT = {'tỷ': 1e9, 'triệu': 1e6, 'nghìn': 1e3, 'ngàn': 1e3}


def _price(text):
    """'8 Triệu/tháng' -> 8000000 ; '8 - 10 Triệu/tháng' -> lower bound ; 'Thỏa thuận' -> None."""
    t = _txt(text).lower()
    m = re.search(r'([\d.,]+)(?:\s*-\s*[\d.,]+)?\s*(tỷ|triệu|nghìn|ngàn)\s*/\s*tháng', t)
    if not m:
        return None
    v = _num(m.group(1))
    return int(round(v * _UNIT[m.group(2)])) if v is not None else None


def _size(text):
    m = re.search(r'([\d.,]+)', _txt(text))
    return _num(m.group(1)) if m else None


def _beds_guess(text):
    """Bedrooms are NOT a structured field on homedy (list or ad page). Guess from the title,
    e.g. '2PN', '2 phòng ngủ', '3p ngủ'. Returns None when nothing is written."""
    m = re.search(r'(?<![\d.,])(\d{1,2})\s*(?:pn\b|phòng ngủ|p\.?\s*ngủ|ngủ\b)', (text or '').lower())
    if m and 0 < int(m.group(1)) <= 20:
        return int(m.group(1))
    return None


def _posted(text, today):
    """'Hôm nay', 'Hôm qua', '3 giờ trước', '6 ngày trước', '2 tuần trước' -> ISO date (approximate
    for weeks). Old ads show no time at all -> None."""
    t = _txt(text).lower()
    if not t:
        return None
    if 'hôm nay' in t or 'giờ' in t or 'phút' in t or 'vừa' in t:
        d = 0
    elif 'hôm qua' in t:
        d = 1
    else:
        m = re.search(r'(\d+)\s*(ngày|tuần|tháng|năm)', t)
        if not m:
            return None
        d = int(m.group(1)) * {'ngày': 1, 'tuần': 7, 'tháng': 30, 'năm': 365}[m.group(2)]
    return (today - _dt.timedelta(days=d)).isoformat()


def _kind_from_url(path):
    seg = path.strip('/').split('/')[0]
    best = None
    for slug, (short, kind, res) in CATEGORIES.items():
        if seg.startswith('cho-thue-' + short) and (best is None or len(short) > len(CATEGORIES[best][0])):
            best = slug
    return best


def parse_list(html, today=None):
    """-> (items, total). today (datetime.date) is the crawl day, needed for the relative dates."""
    today = today or _dt.date.today()
    body = html[html.find('<body'):]
    items = []
    for b in body.split('<div class="product-item-top">')[1:]:
        m = re.search(r'<h3><a href="(/[^"]*-es(\d+))"[^>]*title="([^"]*)"', b)
        if not m:
            continue
        it = {'id': 'hd-' + m.group(2), 'url': BASE + m.group(1), 'title': _txt(m.group(3))}
        p = re.search(r'<span class="price">(.*?)</span>', b, re.S)
        it['price_text'] = _txt(p.group(1)) if p else None
        it['price'] = _price(p.group(1)) if p else None
        s = re.search(r'<span class="acreage">(.*?)</span>', b, re.S)
        it['size'] = _size(s.group(1)) if s else None
        it['beds'] = _beds_guess(it['title'])                 # guess from title, see _beds_guess
        it['lat'] = it['lng'] = None                          # the list carries no coordinates
        im = re.search(r"data-src='(https://img\.homedy\.com/[^']+)'", b)
        it['img'] = im.group(1) if im else None               # ..._200x200.jpg ; _480x320.jpg and no suffix = larger
        t = re.search(r'<div class="time">(.*?)</div>', b, re.S)
        it['posted'] = _posted(t.group(1), today) if t else None
        it['posted_text'] = _txt(t.group(1)) if t else None
        a = re.search(r'<li class="address" title="([^"]*)">(.*?)</li>', b, re.S)
        if a:
            it['address'] = _txt(a.group(1))
            parts = [x.strip() for x in _txt(a.group(2)).split(',') if x.strip()]
            it['prov'] = parts[-1] if parts else None
            it['area'] = parts[-2] if len(parts) >= 2 else None
        else:
            it['address'] = it['prov'] = it['area'] = None
        slug = _kind_from_url(m.group(1))
        it['kind_slug'] = slug
        it['kind'] = CATEGORIES[slug][1] if slug else None
        it['res'] = CATEGORIES[slug][2] if slug else None
        items.append(it)
    total = None
    m = re.search(r'class="relate-new">\s*Có ([\d.]+)', _html.unescape(body))
    if m:
        total = int(m.group(1).replace('.', ''))
    return items, total


def parse_detail(html):
    body = html[html.find('<body'):]
    d = {}
    info = dict((_txt(k), _txt(v)) for k, v in re.findall(
        r'class="lb-code">(.*?)</p>\s*<p class="code">(.*?)</p>', body, re.S))
    m = re.search(r'<meta property="og:url" content="([^"]+)"', html)
    d['url'] = m.group(1) if m else None
    pid = info.get('ID tin') or (re.search(r'-es(\d+)$', d['url'] or '') or [None, None])[1]
    d['id'] = 'hd-' + pid if pid else None
    t = re.search(r'<h1>(.*?)</h1>', body, re.S)
    d['title'] = _txt(t.group(1)) if t else None
    short = dict((_txt(k), _txt(v)) for k, v in re.findall(
        r'<div class="short-item">\s*<span>(.*?)</span>\s*<strong>(.*?)</strong>', body, re.S))
    d['price_text'] = short.get('Giá')
    d['price'] = _price(short.get('Giá', ''))
    d['size'] = _size(short['Diện tích']) if short.get('Diện tích') else None
    attrs = dict((_txt(k), _txt(v)) for k, v in re.findall(
        r'product-attributes--item">\s*<span>(.*?)</span>\s*<span>(.*?)</span>', body, re.S))
    beds = next((v for k, v in attrs.items() if 'phòng ngủ' in k.lower()), None)   # not seen in the samples
    ds = re.search(r'<div class="description readmore"[^>]*>(.*?)</div>', body, re.S)
    desc = None
    if ds:
        x = re.sub(r'</p>|<br\s*/?>', '\n', ds.group(1))
        desc = '\n'.join(l for l in (_txt(l) for l in x.split('\n')) if l)
    d['desc'] = desc
    d['beds'] = int(beds) if beds and beds.isdigit() else (_beds_guess(d['title']) or _beds_guess(desc))
    # coordinates: inline script  var _latitude = Number(10.80...); var _longtitude = Number(106.66...);
    m = re.search(r'_latitude\s*=\s*Number\((-?[\d.]+)\);\s*var _longtitude\s*=\s*Number\((-?[\d.]+)\)', html)
    d['lat'], d['lng'] = (float(m.group(1)), float(m.group(2))) if m else (None, None)
    if d['lat'] == 0 and d['lng'] == 0:
        d['lat'] = d['lng'] = None
    imgs = []
    for u in re.findall(r'<a href="(https://img\.homedy\.com/store/images/[^"]+)"', body):
        if u not in imgs:
            imgs.append(u)                                    # full size (no _WxH suffix)
    d['images'] = imgs
    d['img'] = imgs[0] if imgs else None
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', info.get('Ngày đăng', ''))
    d['posted'] = '%s-%s-%s' % (m.group(3), m.group(2), m.group(1)) if m else None
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', info.get('Ngày hết hạn', ''))
    d['expires'] = '%s-%s-%s' % (m.group(3), m.group(2), m.group(1)) if m else None
    name = attrs.get('Loại hình')
    slug = KIND_BY_NAME.get((name or '').lower()) or _kind_from_url(re.sub(r'^https?://[^/]+', '', d['url'] or ''))
    d['kind_slug'], d['kind_text'] = slug, name
    d['kind'] = CATEGORIES[slug][1] if slug else None
    d['res'] = CATEGORIES[slug][2] if slug else None
    a = re.search(r'<div class="address">(.*?)</div>', body, re.S)
    spans = [_txt(x) for x in re.findall(r'<span[^>]*>(.*?)</span>', a.group(1), re.S)] if a else []
    d['prov'] = spans[-1] if spans else None
    d['area'] = spans[-2] if len(spans) >= 2 else None
    d['address'] = ', '.join(spans[-3:]) if spans else None
    return d


if __name__ == '__main__':
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    day = _dt.date(2026, 12, 8)                    # day the samples were fetched
    print('list_url(1) =', list_url(1))
    print('list_url(2) =', list_url(2))
    print("list_url(2, cat='can-ho-chung-cu', loc='ha-noi') =", list_url(2, cat='can-ho-chung-cu', loc='ha-noi'))
    for f in ('homedy_list1.html', 'homedy_list2.html'):
        h = open(os.path.join(here, f), encoding='utf-8').read()
        items, total = parse_list(h, today=day)
        n = len(items)
        print('\n== %s: %d items, total=%s, page_index=%s' % (f, n, total, page_index(h)))
        for k in ('id', 'url', 'title', 'price', 'size', 'beds', 'lat', 'img', 'posted', 'kind', 'prov', 'area'):
            print('   %-7s filled in %2d/%d' % (k, sum(1 for i in items if i.get(k) is not None), n))
        for it in items[:2]:
            print(json.dumps(it, ensure_ascii=False, indent=1))
    for f in ('homedy_detail1.html', 'homedy_detail2.html'):
        d = parse_detail(open(os.path.join(here, f), encoding='utf-8').read())
        d['desc'] = (d['desc'] or '')[:160] + ' ... (%d chars)' % len(d['desc'] or '')
        d['images'] = d['images'][:2] + ['... %d images in total' % len(d['images'])]
        print('\n== %s' % f)
        print(json.dumps(d, ensure_ascii=False, indent=1))
