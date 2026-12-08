"""Vietnam Wohnen – gemeinsame Helfer für Abruf und Aufbereitung."""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


class Blocked(Exception):
    """Portal verweigert den Zugriff (403/429/Sperrseite). Dann wird aufgehört, nie umgangen."""


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def fetch(url: str, tries: int = 3) -> str:
    """Eine Seite laden. 404 und Sperren werden sofort gemeldet, alles andere bis zu dreimal versucht."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=40) as r:
                page = r.read().decode("utf-8", "replace")
            if len(page) < 20000 and re.search(r"<title>\s*(Just a moment|Attention Required|Access denied)", page, re.I):
                raise Blocked(f"Sperrseite {url}")
            return page
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404:
                raise
            if e.code in (403, 429):
                raise Blocked(f"HTTP {e.code} {url}") from e
        except Blocked:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2 + 3 * i)
    raise RuntimeError(f"fetch failed {url}: {last}")


def load_gz(path, default):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def save_gz(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def haversine(a, b) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def slug(name: str) -> str:
    """'Đà Nẵng' / 'Da Nang' -> 'da-nang' (Schlüssel für Provinzen und Bezirke)."""
    s = (name or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# Schreibweisen der Portale -> ein Schlüssel je Provinz (Stand vor der Gebietsreform 2025, so nennen die Portale sie)
PROV_ALIAS = {
    "ho-chi-minh": "ho-chi-minh", "ho-chi-minh-city": "ho-chi-minh", "tp-ho-chi-minh": "ho-chi-minh",
    "tp-hcm": "ho-chi-minh", "hcm": "ho-chi-minh", "sai-gon": "ho-chi-minh", "saigon": "ho-chi-minh",
    "tphcm": "ho-chi-minh", "hcmc": "ho-chi-minh", "ho-chi-minh-stadt": "ho-chi-minh",
    "hanoi": "ha-noi", "ha-noi": "ha-noi", "danang": "da-nang", "da-nang": "da-nang",
    "haiphong": "hai-phong", "thua-thien-hue": "hue", "hue": "hue", "tt-hue": "hue",
    "ba-ria-vung-tau": "ba-ria-vung-tau", "vung-tau": "ba-ria-vung-tau", "ba-ria": "ba-ria-vung-tau",
    "daklak": "dak-lak", "dac-lak": "dak-lak", "dak-nong": "dak-nong", "dac-nong": "dak-nong",
}
PROV_NAME = {"ho-chi-minh": "Ho-Chi-Minh-Stadt", "ha-noi": "Hanoi", "da-nang": "Da Nang", "hue": "Hue",
             "ba-ria-vung-tau": "Ba Ria Vung Tau", "khanh-hoa": "Khanh Hoa", "kien-giang": "Kien Giang",
             "quang-nam": "Quang Nam", "lam-dong": "Lam Dong", "binh-thuan": "Binh Thuan", "hai-phong": "Hai Phong",
             "quang-ninh": "Quang Ninh", "binh-dinh": "Binh Dinh", "can-tho": "Can Tho", "binh-duong": "Binh Duong",
             "dong-nai": "Dong Nai"}


def prov_key(name: str) -> str:
    k = slug(name)
    k = re.sub(r"^(tinh|thanh-pho|tp|province)-|-(province|city)$", "", k)
    return PROV_ALIAS.get(k, k)


def area_key(name: str) -> str:
    """Bezirk über alle Portale gleich: 'Quận Sơn Trà', 'Son Tra District', 'Son Tra' -> 'son-tra'; 'Quận 3', 'District 3' -> '3'."""
    k = slug(re.split(r" - | \(", name or "")[0])
    k = re.sub(r"^(quan|huyen|thi-xa|thanh-pho|tp|tx|q|h|district|town|city)-", "", k)
    return re.sub(r"-(district|town|city)$", "", k)


def prov_name(key: str) -> str:
    return PROV_NAME.get(key) or key.replace("-", " ").title()


# ---------------------------------------------------------------- nur Wohnraum
NOT_HOME_URL = re.compile(r"/ads/(?:studio-|\d+-bedroom-)?(?:warehouse|office|retail-space|land|hotel|whole-building|"
                          r"restaurant|factory|shophouse|commercial[a-z-]*|business|co-working[a-z-]*)-for-(?:rent|sale)")
NOT_HOME_TITLE = re.compile(
    r"^(?!.*\b(?:houses?|villas?|condos?|apartments?|bedrooms?|beds?|br|homes?|townhouses?|studios?|"
    r"căn hộ|can ho|chung cư|chung cu|nhà (?:riêng|nguyên căn|phố)|biệt thự|phòng trọ|phong tro|nhà trọ)\b).*"
    r"\b(?:land|plot|warehouse|factory|office|retail|showroom|restaurant|"
    r"kho|xưởng|nhà xưởng|văn phòng|mặt bằng|đất|cửa hàng|ki ?ốt|kiot|sang nhượng|khách sạn)\b", re.I)
HOTEL = re.compile(r"\bhotel\b(?! zone)|\bhostel\b|guest ?house|\b\d{2,}\s*(?:rooms|keys|phòng)\b|"
                   r"resort (?:business|for (?:rent|lease|sale))|business for (?:sale|lease|rent)|"
                   r"khách sạn|nhà nghỉ|homestay (?:for|cho)", re.I)
NOT_HOME_KIND = {"Büro", "Laden", "Lager", "Grundstück", "Hotel", "Gewerbe"}
PRICE_MIN, PRICE_MAX = 800_000, 400_000_000     # Monatsmiete in ₫ (ca. 28 € bis 14.000 €)


def keep_home(l) -> bool:
    """Nur Wohnungen/Häuser/Zimmer zum Wohnen, mit plausibler Monatsmiete; keine Hotels, Betriebe, Grundstücke."""
    u = l.get("url") or ""
    if NOT_HOME_URL.search(u) or l.get("kind") in NOT_HOME_KIND:
        return False
    if "dotproperty" not in u and NOT_HOME_TITLE.search(l.get("title") or ""):
        return False
    p = l.get("price")
    if p and not (PRICE_MIN <= p <= PRICE_MAX):
        return False
    try:
        beds, size = float(l.get("beds") or 0), float(l.get("size") or 0)
    except (TypeError, ValueError):
        beds, size = 0, 0
    if beds > 10 and (not size or size >= 300):
        return False
    return not HOTEL.search(l.get("title") or "")


def vnd_per_eur() -> dict:
    """Tageskurs ₫ je Euro. Die EZB führt den Dong nicht, daher eine freie Kursliste (currency-api, CC0)."""
    for url, pick, src in (
        ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/eur.min.json",
         lambda d: (d["eur"]["vnd"], d.get("date")), "currency-api (Tageskurs)"),
        ("https://open.er-api.com/v6/latest/EUR",
         lambda d: (d["rates"]["VND"], (d.get("time_last_update_utc") or "")[5:16]), "open.er-api.com (Tageskurs)"),
    ):
        try:
            rate, day = pick(json.loads(fetch(url)))
            if 15000 < float(rate) < 60000:
                return {"rate": round(float(rate), 1), "date": day, "source": src}
        except Exception as e:  # noqa: BLE001
            log("Kurs fehlt", url[:40], e)
    return {"rate": 28250.0, "date": None, "source": "Fallback (Kurs vom 08.12.2026)"}
