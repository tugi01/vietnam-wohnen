"""alonhadat.com.vn - rental list + ad page parser (Python 3 stdlib only).

Measured 8 Dec 2026, see REPORT-alonhadat-homedy-rever.md.

List URLs (all verified with HTTP 200):
  https://alonhadat.com.vn/cho-thue-<kind>[/<province>][/trang-<n>]
  kind 'nha-dat' = everything. 20 ads per page, no page cap found (page 2520 and 2521 answered).
robots.txt (User-agent *) disallows /publish/handler/*, /publish/form/*, /can-mua*, /can-thue*,
/nha-dat/can-mua*, /nha-dat/can-thue*  -> never build such URLs ("cho-thue" is allowed, "can-thue" is not).
"""
import html as _html
import re

BASE = 'https://alonhadat.com.vn'
PAGE_SIZE = 20

# slug -> (German kind, residential?)   slugs are the <option value> of the portal's own type filter
KINDS = {
    'can-ho-chung-cu': ('Wohnung', True),
    'nha': ('Haus', True),                      # parent of the two below
    'nha-mat-tien': ('Haus', True),             # street-front houses, often let for business use
    'nha-trong-hem': ('Haus', True),            # houses in an alley
    'biet-thu-nha-lien-ke': ('Villa', True),    # villas and terraced houses
    'phong-tro-nha-tro': ('Zimmer', True),
    'van-phong': ('Buero', False),
    'kho-xuong': ('Lager', False),
    'nha-hang-khach-san': ('Gastgewerbe', False),
    'shop-kiot-quan': ('Laden', False),
    'trang-trai': ('Farm', False),
    'mat-bang': ('Gewerbeflaeche', False),
    'dat-tho-cu-dat-o': ('Grundstueck', False),
    'dat-nen-lien-ke-dat-du-an': ('Grundstueck', False),
    'dat-nong-lam-nghiep': ('Grundstueck', False),
    'cac-loai-khac': ('Sonstiges', False),
}
RESIDENTIAL_KINDS = ['can-ho-chung-cu', 'nha-mat-tien', 'nha-trong-hem', 'biet-thu-nha-lien-ke',
                     'phong-tro-nha-tro']
# 'Loại BDS' text on the ad page -> kind slug
KIND_BY_NAME = {
    'căn hộ chung cư': 'can-ho-chung-cu', 'nhà mặt tiền': 'nha-mat-tien', 'nhà trong hẻm': 'nha-trong-hem',
    'biệt thự, nhà liền kề': 'biet-thu-nha-lien-ke', 'phòng trọ, nhà trọ': 'phong-tro-nha-tro',
    'văn phòng': 'van-phong', 'kho, xưởng': 'kho-xuong', 'nhà hàng, khách sạn': 'nha-hang-khach-san',
    'shop, kiot, quán': 'shop-kiot-quan', 'trang trại': 'trang-trai', 'mặt bằng': 'mat-bang',
    'đất thổ cư, đất ở': 'dat-tho-cu-dat-o', 'đất nền, liền kề, đất dự án': 'dat-nen-lien-ke-dat-du-an',
    'đất nông, lâm nghiệp': 'dat-nong-lam-nghiep', 'các loại khác': 'cac-loai-khac',
}
# province slug -> name, read from the portal's own <select class="province"> (63 old provinces;
# the portal also shows the merged 2025 province in data-newlink, e.g. binh-duong -> ho-chi-minh)
PROVINCES = {
    'ha-noi': 'Hà Nội', 'hai-phong': 'Hải Phòng', 'hai-duong': 'Hải Dương', 'hue': 'Huế', 'da-nang': 'Đà Nẵng',
    'quang-nam': 'Quảng Nam', 'khanh-hoa': 'Khánh Hòa', 'ninh-thuan': 'Ninh Thuận', 'ho-chi-minh': 'Hồ Chí Minh',
    'ba-ria-vung-tau': 'Bà Rịa Vũng Tàu', 'binh-duong': 'Bình Dương', 'can-tho': 'Cần Thơ', 'hau-giang': 'Hậu Giang',
    'soc-trang': 'Sóc Trăng', 'an-giang': 'An Giang', 'kien-giang': 'Kiên Giang', 'bac-ninh': 'Bắc Ninh',
    'bac-giang': 'Bắc Giang', 'ca-mau': 'Cà Mau', 'bac-lieu': 'Bạc Liêu', 'cao-bang': 'Cao Bằng', 'dak-lak': 'Đắk Lắk',
    'phu-yen': 'Phú Yên', 'dien-bien': 'Điện Biên', 'dong-nai': 'Đồng Nai', 'binh-phuoc': 'Bình Phước',
    'dong-thap': 'Đồng Tháp', 'tien-giang': 'Tiền Giang', 'gia-lai': 'Gia Lai', 'binh-dinh': 'Bình Định',
    'ha-tinh': 'Hà Tĩnh', 'hung-yen': 'Hưng Yên', 'thai-binh': 'Thái Bình', 'lai-chau': 'Lai Châu',
    'lam-dong': 'Lâm Đồng', 'binh-thuan': 'Bình Thuận', 'dak-nong': 'Đăk Nông', 'lang-son': 'Lạng Sơn',
    'lao-cai': 'Lào Cai', 'yen-bai': 'Yên Bái', 'nghe-an': 'Nghệ An', 'ninh-binh': 'Ninh Bình', 'nam-dinh': 'Nam Định',
    'ha-nam': 'Hà Nam', 'phu-tho': 'Phú Thọ', 'hoa-binh': 'Hòa Bình', 'vinh-phuc': 'Vĩnh Phúc',
    'quang-ngai': 'Quảng Ngãi', 'kon-tum': 'Kon Tum', 'quang-ninh': 'Quảng Ninh', 'quang-tri': 'Quảng Trị',
    'quang-binh': 'Quảng Bình', 'son-la': 'Sơn La', 'tay-ninh': 'Tây Ninh', 'long-an': 'Long An',
    'thai-nguyen': 'Thái Nguyên', 'bac-kan': 'Bắc Kạn', 'thanh-hoa': 'Thanh Hóa', 'tuyen-quang': 'Tuyên Quang',
    'ha-giang': 'Hà Giang', 'vinh-long': 'Vĩnh Long', 'ben-tre': 'Bến Tre', 'tra-vinh': 'Trà Vinh',
}


def list_url(page=1, kind='nha-dat', prov=None):
    """kind: 'nha-dat' (all) or a key of KINDS; prov: key of PROVINCES or None (nationwide)."""
    u = '%s/cho-thue-%s' % (BASE, kind)
    if prov:
        u += '/' + prov
    if page and int(page) > 1:
        u += '/trang-%d' % int(page)
    return u


def _txt(s):
    return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def _num(s):
    """Vietnamese number: dot = thousands separator ('3.125' m² = 3125), comma = decimal ('12,5')."""
    try:
        return float(str(s).strip().replace('.', '').replace(',', '.'))
    except (TypeError, ValueError):
        return None


def _abs(u):
    if not u:
        return None
    return u if u.startswith('http') else BASE + u


def _kind_from_slug(text):
    """longest kind slug contained in a file name / link such as 'cho-thue-nha-mat-tien-quan-1'."""
    for slug in sorted(KINDS, key=len, reverse=True):
        if slug == 'nha':
            continue
        if 'cho-thue-' + slug in text:
            return slug
    return None


def _price(content, text, size):
    """VND per month. text e.g. '19 triệu / tháng', '250 ngàn / m² / tháng', '1,2 tỷ / tháng'."""
    text = _txt(text)
    v = int(content) if content and content.isdigit() and int(content) > 0 else None
    if v is None:
        m = re.search(r'([\d.,]+)\s*(tỷ|triệu|ngàn|nghìn)', text)
        if m:
            v = int(round(_num(m.group(1)) * {'tỷ': 1e9, 'triệu': 1e6, 'ngàn': 1e3, 'nghìn': 1e3}[m.group(2)]))
    if v is None or 'tháng' not in text:
        return None, text
    # '45 ngàn / m² / tháng': the content/value attribute already holds the monthly total
    # (measured: 45.000 x 2.000 m² -> content='90000000'), so nothing is multiplied here.
    if content and content.isdigit() and int(content) > 0:
        return v, text
    if 'm²' in text or 'm2' in text:
        return (int(round(v * size)) if size else None), text
    return v, text


def parse_list(html):
    """-> (items, total). total = stated page count * 20 (only page 1 states it; it is an estimate:
    the last page is not full and the stated count lagged one page behind on the probe day)."""
    items = []
    page_kind = None
    h1 = re.search(r'<h1>(.*?)</h1>', html, re.S)
    if h1:
        t = _txt(h1.group(1)).lower()
        for name, slug in (('căn hộ chung cư', 'can-ho-chung-cu'), ('biệt thự', 'biet-thu-nha-lien-ke'),
                           ('phòng trọ', 'phong-tro-nha-tro'), ('văn phòng', 'van-phong')):
            if t.startswith('cho thuê ' + name):
                page_kind = slug
        if page_kind is None and re.match(r'cho thuê nhà(?! đất)', t):
            page_kind = 'nha'
    for a in re.findall(r"<article class='property-item'.*?</article>", html, re.S):
        m = re.search(r"href='([^']*?-(\d+)\.html)' itemprop='url'", a)
        if not m:
            continue
        it = {'id': 'al-' + m.group(2), 'url': BASE + m.group(1)}
        t = re.search(r"itemprop='name'>(.*?)</h3>", a, re.S)
        it['title'] = _txt(t.group(1)) if t else None
        s = re.search(r"itemprop='floorSize'.*?itemprop='value'>([\d.,]+)<", a, re.S)
        it['size'] = _num(s.group(1)) if s else None
        p = re.search(r"itemprop='price' content='(\d*)'>(.*?)</span>", a, re.S)
        it['price'], it['price_text'] = _price(p.group(1), p.group(2), it['size']) if p else (None, None)
        b = re.search(r"itemprop='numberOfBedrooms'.*?itemprop='value'>(\d+)<", a, re.S)
        it['beds'] = int(b.group(1)) if b else None
        it['lat'] = it['lng'] = None                      # the list carries no coordinates
        im = re.search(r"class='thumbnail'><img src='([^']+)'", a)
        it['img'] = _abs(im.group(1)) if im else None
        d = re.search(r"<time class='created-date' datetime='(\d{4}-\d{2}-\d{2})'", a)
        it['posted'] = d.group(1) if d else None
        new = [_txt(x) for x in re.findall(r"itemprop='(?:streetAddress|addressLocality|addressRegion)'>(.*?)</span>", a, re.S)]
        reg = re.search(r"itemprop='addressRegion'>(.*?)</span>", a, re.S)
        it['prov'] = _txt(reg.group(1)) if reg else None
        old = re.search(r"class='old-address'>\s*<span>(.*?)</span>", a, re.S)
        parts = [x.strip() for x in _txt(old.group(1)).split(',')] if old else []
        # old address = street, ward, district, province (pre-2025 units); the new one has no district
        it['area'] = parts[-2] if len(parts) >= 3 else None
        it['prov_old'] = parts[-1] if len(parts) >= 2 else None
        it['address'] = ', '.join(x for x in new if x) or None
        # kind is only known from the list URL that was crawled (the h1 names it). The type slug inside
        # the thumbnail file name is NOT reliable (ad 19268976: file says nha-trong-hem, ad page says
        # Biệt thự), so it is only kept as a hint.
        it['kind_hint'] = _kind_from_slug(it['img'] or '')
        if it['img'] and it['img'].endswith('/default.jpg'):
            it['img'] = None                               # placeholder = ad without photo
        slug = page_kind
        it['kind_slug'] = slug
        it['kind'] = KINDS[slug][0] if slug else None
        it['res'] = KINDS[slug][1] if slug else None      # None = type unknown, ask the ad page
        items.append(it)
    total = None
    m = re.search(r'tổng số ([\d.]+) trang', html)
    if m:
        total = int(m.group(1).replace('.', '')) * PAGE_SIZE
    return items, total


def parse_detail(html):
    d = {}
    rows = dict((_txt(k), _txt(v)) for k, v in re.findall(
        r"<td>([^<]{2,30})</td><td>(.*?)</td>", html[html.find("class='moreinfor1'"):html.find("class='image-tab'")], re.S))
    m = re.search(r"id='hddPropertyId' value='(\d+)'", html)
    pid = m.group(1) if m else rows.get('Mã tin')
    d['id'] = 'al-' + pid if pid else None
    m = re.search(r'<link rel="canonical" href="([^"]+)"', html)     # absent on the probed pages
    d['url'] = m.group(1) if m else None
    art = html[html.find('<article class="property"'):]
    t = re.search(r"<h1 itemprop='name'>(.*?)</h1>", art, re.S)
    d['title'] = _txt(t.group(1)) if t else None
    s = re.search(r"itemprop='floorSize'.*?itemprop='value'>([\d.,]+)<", art, re.S)
    d['size'] = _num(s.group(1)) if s else None
    p = re.search(r"itemprop='price' value='(\d*)'>(.*?)</data>", art, re.S)
    d['price'], d['price_text'] = _price(p.group(1), p.group(2), d['size']) if p else (None, None)
    b = rows.get('Số phòng ngủ', '')
    d['beds'] = int(b) if b.isdigit() else None
    # coordinates: none in the HTML of the probed ads. The page only defines
    # function ViewPropertyInFrame(lat, lng); a call with numbers was NOT seen (unverified pattern).
    m = re.search(r'ViewPropertyInFrame\(\s*["\']?(-?\d+\.\d+)["\']?\s*,\s*["\']?(-?\d+\.\d+)', html)
    d['lat'], d['lng'] = (float(m.group(1)), float(m.group(2))) if m else (None, None)
    sec = re.search(r"<section class='images'>(.*?)</section>", art, re.S)
    imgs = []
    for u in re.findall(r"<img class='limage'[^>]*src='([^']+)'", sec.group(1) if sec else ''):
        u = _abs(u)
        if u not in imgs:
            imgs.append(u)
    d['images'] = imgs
    d['img'] = imgs[0] if imgs else None
    ds = re.search(r"<p itemprop='description'>(.*?)</p>", art, re.S)
    d['desc'] = _html.unescape(re.sub(r'<br\s*/?>', '\n', ds.group(1))).strip() if ds else None
    m = re.search(r"itemprop='datePosted' datetime='(\d{4}-\d{2}-\d{2})'", art)
    d['posted'] = m.group(1) if m else None
    name = rows.get('Loại BDS')
    slug = KIND_BY_NAME.get((name or '').lower())
    d['kind_slug'], d['kind_text'] = slug, name
    d['kind'] = KINDS[slug][0] if slug else None
    d['res'] = KINDS[slug][1] if slug else None
    reg = re.search(r"itemprop='addressRegion'>(.*?)</span>", art, re.S)
    d['prov'] = _txt(reg.group(1)) if reg else None
    old = re.search(r"<p class='old-address'>(.*?)</p>", art, re.S)
    parts = [x.strip() for x in _txt(old.group(1)).split(',')] if old else []
    d['area'] = parts[-2] if len(parts) >= 3 else None
    d['prov_old'] = parts[-1] if len(parts) >= 2 else None
    cur = re.search(r"<address class='current-address'.*?</address>", art, re.S)
    d['address'] = re.sub(r'\s+,', ',', _txt(cur.group(0))) if cur else None
    return d


if __name__ == '__main__':
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    print('list_url(1) =', list_url(1))
    print('list_url(3) =', list_url(3))
    print("list_url(2, kind='can-ho-chung-cu', prov='ha-noi') =", list_url(2, kind='can-ho-chung-cu', prov='ha-noi'))
    for f in ('alonhadat_list1.html', 'alonhadat_list2.html'):
        items, total = parse_list(open(os.path.join(here, f), encoding='utf-8').read())
        n = len(items)
        print('\n== %s: %d items, total=%s' % (f, n, total))
        for k in ('id', 'url', 'title', 'price', 'size', 'beds', 'lat', 'img', 'posted', 'kind', 'prov', 'area'):
            print('   %-7s filled in %2d/%d' % (k, sum(1 for i in items if i.get(k) is not None), n))
        for it in items[:2]:
            print(json.dumps(it, ensure_ascii=False, indent=1))
    for f in ('alonhadat_detail1.html', 'alonhadat_detail2.html'):
        d = parse_detail(open(os.path.join(here, f), encoding='utf-8').read())
        d['desc'] = (d['desc'] or '')[:160] + ' ... (%d chars)' % len(d['desc'] or '')
        d['images'] = d['images'][:2] + ['... %d images in total' % len(d['images'])]
        print('\n== %s' % f)
        print(json.dumps(d, ensure_ascii=False, indent=1))
