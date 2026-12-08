"""Vietnam Wohnen – Mietinserate für ganz Vietnam (DotProperty Vietnam) + Kachel-Ausgabe.

Datenvertrag: docs/vietnam-data.md

  python3 scraper/vn_crawl.py crawl --state vn-state.json.gz --out shards/dp.json.gz
  python3 scraper/vn_crawl.py geo   --state vn-state.json.gz --shards shards --out shards/geo-0.json.gz
  python3 scraper/vn_crawl.py build --shards shards --state vn-state.json.gz --out site/data/vn

crawl  Listenseiten (25 Inserate je Seite). Das Portal zeigt je Suche höchstens 50 Seiten (1.250 Treffer),
       deshalb wird die Suche nach Preis (und wenn nötig nach Fläche) geteilt, bis jede Teilsuche darunter liegt.
geo    Die Liste nennt keine Koordinaten. Sie stehen auf der Inseratseite (gps_lat/gps_lon) und werden je
       Inserat EINMAL geholt und im Zustand gemerkt. Reihenfolge: zuerst alles außerhalb von Ho-Chi-Minh-Stadt
       und Hanoi, neueste zuerst.
build  Liste + gemerkte Lage + weitere Portale (vn-extra-*.json.gz) -> Kacheln, index.json, Zustand.

Höflich: immer nur EIN Abruf gleichzeitig, Pause VN_DELAY Sekunden, nur Seiten, die robots.txt erlaubt.
Bei 403/429 oder einer Sperrseite wird sofort aufgehört; der alte Stand bleibt online.
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import math
import os
import re
import sys
import time
import urllib.error
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vn_common as C  # noqa: E402
from vn_common import log, load_gz, save_gz  # noqa: E402

BASE = "https://www.dotproperty.com.vn/en/properties-for-rent"
DELAY = float(os.environ.get("VN_DELAY", "2.5"))
PER_PAGE = 25
MAX_PAGES = 50                      # Portal-Grenze je Suche
CAP = PER_PAGE * MAX_PAGES - 50     # etwas Luft, weil während des Abrufs neue Inserate dazukommen
PRICE_TOP = 2_000_000_000
SQM_TOP = 5000
METRO = {"ho-chi-minh", "ha-noi"}
REPO = os.environ.get("GITHUB_REPOSITORY", "tugi01/vietnam-wohnen")

KIND = {"apartment": "Wohnung", "condo": "Wohnung (Condo)", "house": "Haus", "villa": "Villa",
        "townhouse": "Reihenhaus", "serviced apartment": "Serviced Apartment", "penthouse": "Penthouse",
        "studio": "Studio", "duplex": "Maisonette", "office": "Büro", "office space": "Büro",
        "retail space": "Laden", "shophouse": "Laden", "warehouse": "Lager", "land": "Grundstück",
        "hotel": "Hotel", "commercial": "Gewerbe", "factory": "Lager"}


# ---------------------------------------------------------------- Listenseite lesen
def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def dp_id(url: str) -> str:
    return "dv-" + url.rstrip("/").rsplit("_", 1)[-1][-24:]


def parse_total(page: str):
    m = re.search(r"([\d,]{1,9})\s+results\s+found", re.sub(r"<[^>]+>", " ", page))
    return int(m.group(1).replace(",", "")) if m else None


def parse_page(page: str):
    """Listenseite -> (Inserate, Gesamtzahl laut Portal)."""
    items = []
    for a in re.split(r'(?=<article\s+class="listing-snippet)', page)[1:]:
        a = a[: a.find("</article>")] if "</article>" in a else a
        m = re.search(r'href="(https://www\.dotproperty\.com\.vn/en/ads/[^"?#]+)"', a)
        if not m:
            continue
        url = m.group(1)
        body = re.sub(r"<svg.*?</svg>", "", a, flags=re.S)
        t = re.search(r'<a href="' + re.escape(url) + r'"[^>]*>\s*<div[^>]*>\s*<div[^>]*>\s*<div[^>]*title="([^"]+)"', body)
        title = html.unescape(t.group(1)).strip() if t else ""
        loc = re.search(r'location-[0-9a-f]+\.svg"[^>]*>\s*</span>\s*([^<]+)<', body)
        loc = html.unescape(loc.group(1)).strip() if loc else ""
        pm = re.search(r"₫\s*([\d,.]+)", html.unescape(body))
        price = int(re.sub(r"[^\d]", "", pm.group(1))) if pm else None
        per = _text(body[body.find("₫"): body.find("₫") + 400]).lower() if "₫" in body else ""
        if price and "/ month" not in per and "month" not in per:
            price = None                                   # Tages-/Jahrespreis oder Kaufpreis: nicht als Monatsmiete zeigen

        def spec(icon):
            x = re.search(icon + r'-[0-9a-f]+\.svg"[^>]*>\s*</span>\s*([^<]+)', body)
            return html.unescape(x.group(1)).strip() if x else None
        beds, size, kind = spec("bed"), spec("resize"), spec("home")
        imgs = []
        for u in re.findall(r'<img[^>]+src="(https://pix\.dotproperty\.co\.th/[^"]+)"', body):
            if u not in imgs:
                imgs.append(u)
        dm = re.search(r"</ul>\s*<div[^>]*>([^<]{40,})</div>\s*</a>", body)
        desc = _text(dm.group(1)) if dm else ""
        parts = [p.strip() for p in loc.split(",") if p.strip()]
        r = {"id": dp_id(url), "url": url, "title": title, "price": price,
             "prov": C.prov_key(parts[-1]) if parts else None,
             "area": re.sub(r"\s+District$", "", parts[0]) if len(parts) > 1 else None,
             "img": imgs[0] if imgs else None, "nimg": len(imgs) if len(imgs) > 1 else None,
             "kind": KIND.get((kind or "").lower(), kind), "desc": desc[:220] + (" …" if len(desc) > 220 else "") if desc else None}
        try:
            r["beds"] = int(beds) if beds is not None and beds.isdigit() else (0 if beds and "studio" in beds.lower() else None)
        except ValueError:
            pass
        if size:
            sm = re.match(r"([\d.,]+)", size)
            if sm:
                try:
                    v = float(sm.group(1).replace(",", ""))
                    if 8 <= v <= 5000:
                        r["size"] = round(v, 1) if v % 1 else int(v)
                except ValueError:
                    pass
        blob = (title + " " + desc).lower()
        if "private pool" in blob or "pool villa" in blob:
            r["pool"] = "privat"
        elif "swimming pool" in a.lower() or "pool view" in blob or "communal pool" in blob:
            r["pool"] = "gemeinschaft"
        if re.search(r'title="New listing"', a):
            r["fresh"] = 1
        items.append({k: v for k, v in r.items() if v not in (None, "")})
    return items, parse_total(page)


# ---------------------------------------------------------------- crawl
def query(lo, hi, s_lo=None, s_hi=None, sort=None):
    q = []
    if lo:
        q.append(f"min_price={lo}")
    if hi is not None:
        q.append(f"max_price={hi}")
    if s_lo:
        q.append(f"min_sqm={s_lo}")
    if s_hi is not None:
        q.append(f"max_sqm={s_hi}")
    if sort:
        q.append(f"sort={sort}")
    return "&".join(q)


class Crawl:
    def __init__(self, budget_s):
        self.items, self.pages, self.t0, self.budget = {}, 0, time.time(), budget_s
        self.blocked = self.timeout = False
        self.short = []          # Teilsuchen, die sich nicht weiter teilen ließen
        self.failed = 0

    def get(self, q, page):
        """Eine Listenseite. Rückgabe (Inserate, Gesamtzahl) oder None bei Sperre/Zeit/Fehler."""
        if self.blocked or self.timeout:
            return None
        if time.time() - self.t0 > self.budget:
            self.timeout = True
            log("Zeitbudget erreicht – Abruf endet, der Rest bleibt auf altem Stand")
            return None
        url = BASE + "?" + "&".join(x for x in (q, f"page={page}" if page > 1 else "") if x)
        for attempt in range(3):
            try:
                page_html = C.fetch(url)
                self.pages += 1
                time.sleep(DELAY)
                return parse_page(page_html)
            except C.Blocked as e:
                self.blocked = True
                log("Zugriff verweigert –", str(e)[:80], "– Abruf wird beendet, nichts wird umgangen")
                return None
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    self.pages += 1
                    time.sleep(DELAY)
                    return [], None
                log("Fehler", url, e)
            except Exception as e:  # noqa: BLE001
                log("Fehler", url, str(e)[:100])
            time.sleep(10)
        self.failed += 1
        return None

    def take(self, items):
        for it in items:
            self.items[it["id"]] = it

    def walk(self, q, first, total):
        """Alle Seiten einer Teilsuche (Seite 1 ist schon geladen)."""
        self.take(first)
        last = min(MAX_PAGES, math.ceil((total or len(first)) / PER_PAGE))
        p = 2
        while p <= last:
            r = self.get(q, p)
            if r is None:
                return False
            if not r[0]:
                break
            self.take(r[0])
            p += 1
        return True

    def split(self, lo, hi, s_lo=None, s_hi=None, depth=0):
        """Teilsuche [lo,hi] ₫ (und [s_lo,s_hi] m²) laden; über der Portal-Grenze weiter teilen."""
        q = query(lo, hi, s_lo, s_hi)
        r = self.get(q, 1)
        if r is None:
            return False
        first, total = r
        if not first:
            return True
        if total is None:
            total = len(first)
        if total <= CAP:
            return self.walk(q, first, total)
        if s_lo is None and s_hi is None:
            top = hi if hi is not None else PRICE_TOP
            if top > lo and depth < 60:
                mid = int((max(lo, 500_000) * top) ** 0.5)
                mid = max(lo, min(mid, top - 1))
                return self.split(lo, mid, None, None, depth + 1) and self.split(mid + 1, hi, None, None, depth + 1)
            # ein einzelner Preis mit mehr Inseraten als die Portal-Grenze: erst die Standardliste (enthält auch
            # Inserate ohne Flächenangabe), dann nach Fläche geteilt
            self.short.append([q, total])
            log(f"Hinweis: {q} hat {total} Treffer – wird zusätzlich nach Fläche geteilt")
            if not self.walk(q, first, total):
                return False
            return self.split(lo, hi, 0, 60, depth + 1) and self.split(lo, hi, 61, None, depth + 1)
        a = s_lo or 0
        b = s_hi if s_hi is not None else SQM_TOP
        if b > a and depth < 80:
            mid = (a + b) // 2 if s_hi is not None else min(max(a * 2, 120), b - 1)
            return self.split(lo, hi, a, mid, depth + 1) and self.split(lo, hi, mid + 1, s_hi, depth + 1)
        # nicht weiter teilbar: beide Enden der Liste lesen
        log(f"Hinweis: {q} hat {total} Treffer und lässt sich nicht weiter teilen – lese mehrere Sortierungen")
        ok = self.walk(q, first, total)
        for sort in ("newest", "min_price"):
            q2 = query(lo, hi, s_lo, s_hi, sort)
            r2 = self.get(q2, 1)
            if r2 is None:
                return False
            ok = self.walk(q2, r2[0], r2[1]) and ok
        return ok


def cmd_crawl(a):
    c = Crawl(float(os.environ.get("VN_MAX_SECONDS", "17500")))
    r = c.get("", 1)
    total = r[1] if r else None
    log(f"Portal nennt {total} Mietinserate")
    ok = False
    if r is not None:
        if a.max_price_test:                       # zum Testen: nur ein kleiner Preisbereich
            ok = c.split(a.max_price_test[0], a.max_price_test[1])
        else:
            ok = c.split(0, None)
    out = {"source": "DotProperty", "base": c.items, "portal_total": total, "complete": bool(ok),
           "blocked": c.blocked, "short": c.short, "pages": c.pages,
           "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M+00:00")}
    save_gz(a.out, out)
    log(f"Liste fertig: {c.pages} Seiten, {len(c.items)} Inserate (Portal: {total}), vollständig: {ok}, "
        f"{time.time() - c.t0:.0f} s")
    if c.blocked:
        print("::warning::DotProperty Vietnam verweigert den Zugriff – alter Stand bleibt online")


# ---------------------------------------------------------------- geo (Lage von der Inseratseite)
def parse_ad(page: str):
    """Inseratseite -> {lat,lng,built?}; None wenn keine Lage genannt ist."""
    la = re.search(r'var gps_lat\s*=\s*"(-?[\d.]+)"', page)
    lo = re.search(r'var gps_lon\s*=\s*"(-?[\d.]+)"', page)
    if not la or not lo:
        return None
    lat, lng = float(la.group(1)), float(lo.group(1))
    if not (8.0 <= lat <= 23.6 and 102.0 <= lng <= 110.0):
        return None
    return [round(lat, 6), round(lng, 6)]


def geo_order(base, geo):
    """Reihenfolge der Inseratseiten: zuerst je Bezirk drei Stück (damit jeder Bezirk früh eine Mitte hat und
    seine übrigen Inserate schon ungefähr auf der Karte liegen), dann alles außerhalb der zwei Millionenstädte,
    dann der Rest. Innerhalb jeweils neu markierte Inserate zuerst."""
    have = {}
    for k, it in base.items():
        if geo.get(k):
            d = (it.get("prov"), C.area_key(it.get("area") or ""))
            have[d] = have.get(d, 0) + 1
    todo = [it for k, it in base.items() if k not in geo]
    todo.sort(key=lambda it: (0 if it.get("fresh") else 1, it["id"]))
    seed, rest = [], []
    for it in todo:
        d = (it.get("prov"), C.area_key(it.get("area") or ""))
        if have.get(d, 0) < 3:
            have[d] = have.get(d, 0) + 1
            seed.append(it)
        else:
            rest.append(it)
    rest.sort(key=lambda it: it.get("prov") in METRO)       # stabil: Reihenfolge innerhalb bleibt
    return seed + rest


def cmd_geo(a):
    state = load_gz(a.state, {})
    geo = dict(state.get("geo", {}))
    base = dict(state.get("base", {}))
    for f in sorted(glob.glob(os.path.join(a.shards, "*.json.gz"))):
        s = load_gz(f, None) or {}
        base.update(s.get("base", {}))
        geo.update(s.get("geo", {}))        # frühere geo-Teile desselben Laufs
    todo = geo_order(base, geo)
    log(f"Lage fehlt für {len(todo)} von {len(base)} Inseraten")
    budget = float(os.environ.get("VN_MAX_SECONDS", "17500"))
    t0, new, none, err = time.time(), {}, 0, 0
    blocked = False
    for it in todo:
        if time.time() - t0 > budget or (a.limit and len(new) >= a.limit):
            break
        try:
            g = parse_ad(C.fetch(it["url"]))
        except C.Blocked as e:
            log("Zugriff verweigert –", str(e)[:80], "– Abruf wird beendet")
            blocked = True
            break
        except urllib.error.HTTPError as e:
            if e.code not in (404, 410):
                err += 1
                continue
            g = None                                       # Inserat gibt es nicht mehr
        except Exception as e:  # noqa: BLE001
            log("Fehler", it["url"][-60:], str(e)[:80])
            err += 1
            time.sleep(10)
            if err > 50:
                break
            continue
        if g is None:
            none += 1
            new[it["id"]] = 0           # Seite ohne Lage: nicht jede Nacht neu fragen
        else:
            new[it["id"]] = g
        if len(new) % 500 == 0:
            log(f"  {len(new)} Inseratseiten gelesen ({none} ohne Lage)")
        time.sleep(DELAY)
    save_gz(a.out, {"geo": new, "blocked": blocked})
    log(f"Lage: {len(new)} gelesen, davon {sum(1 for v in new.values() if v)} mit Koordinaten, {err} Fehler, "
        f"noch offen {len(todo) - len(new)}, {time.time() - t0:.0f} s")
    if blocked:
        print("::warning::DotProperty Vietnam verweigert den Zugriff auf Inseratseiten – Rest folgt im nächsten Lauf")


# ---------------------------------------------------------------- build
VN_BBOX = (8.0, 102.0, 23.6, 110.0)
MAX_TILE = 1500
CATS_ISLAND = "Inselstrand"


def quadtree(items, b, tid, out):
    if len(items) <= MAX_TILE or len(tid) > 14:
        out.append((tid, b, items))
        return
    s, w, n, e = b
    mlat, mlng = (s + n) / 2, (w + e) / 2
    parts = {"0": [], "1": [], "2": [], "3": []}
    for it in items:
        k = ("2" if it["lat"] >= mlat else "0")
        k = str(int(k) + (1 if it["lng"] >= mlng else 0))
        parts[k].append(it)
    boxes = {"0": (s, w, mlat, mlng), "1": (s, mlng, mlat, e), "2": (mlat, w, n, mlng), "3": (mlat, mlng, n, e)}
    for k, sub in parts.items():
        if sub:
            quadtree(sub, boxes[k], tid + k, out)


def load_pois(pois_dir):
    pois = []
    for f in glob.glob(os.path.join(pois_dir, "*_*.json")):
        try:
            pois += json.load(open(f, encoding="utf-8"))["pois"]
        except Exception:  # noqa: BLE001
            pass
    return pois


def nearest(items, pois):
    """Nächster Ort je Kategorie (Luftlinie × 1,3 als Straßen-Schätzung). Raster 0,1° für Tempo."""
    grid = {}
    for p in pois:
        cat = CATS_ISLAND if p.get("cat") == "Strand" and p.get("boat") else p["cat"]
        grid.setdefault((cat, int(p["lat"] * 10), int(p["lng"] * 10)), []).append(p)
    cats = sorted({p["cat"] for p in pois} | ({CATS_ISLAND} if any(p.get("boat") for p in pois) else set()))
    for it in items:
        if it.get("lat") is None:
            continue
        gy, gx = int(it["lat"] * 10), int(it["lng"] * 10)
        d = {}
        for cat in cats:
            best = None
            for r in range(0, 6):              # bis ca. 60 km suchen
                cand = []
                for dy in range(-r, r + 1):
                    for dx in range(-r, r + 1):
                        if max(abs(dy), abs(dx)) != r:
                            continue
                        cand += grid.get((cat, gy + dy, gx + dx), [])
                for p in cand:
                    km = C.haversine((it["lat"], it["lng"]), (p["lat"], p["lng"])) * 1.3
                    if best is None or km < best[0]:
                        best = (km, p)
                if best and best[0] < r * 11 * 1.3:
                    break
            if best:
                d[cat] = [round(best[0], 1), best[1]["name"], round(best[1]["lat"], 5), round(best[1]["lng"], 5)]
        # Inserat liegt selbst auf einer Insel (Phu Quoc, Cat Ba, Con Dao …): der Inselstrand ist der Strand vor Ort
        isl = d.pop(CATS_ISLAND, None)
        if isl and isl[0] < 6 and (not d.get("Strand") or (d["Strand"][0] > 15 and d["Strand"][0] > 5 * isl[0])):
            d["Strand"] = isl
        if d:
            it["d"] = d


def load_extras(a):
    """Weitere Portale: lokale Dateien (--extra) oder der letzte Stand aus dem Release vn-data."""
    out = []
    names = sorted(glob.glob(os.path.join(a.extra, "vn-extra-*.json.gz"))) if a.extra else []
    if not names and not a.no_remote:
        import subprocess
        tmp = os.path.join(os.environ.get("RUNNER_TEMP", os.environ.get("TMPDIR", "/tmp")), "vn-extra")
        os.makedirs(tmp, exist_ok=True)
        subprocess.run(["gh", "release", "download", "vn-data", "-R", REPO, "-p", "vn-extra-*.json.gz", "-D", tmp,
                        "--clobber"], capture_output=True)
        names = sorted(glob.glob(os.path.join(tmp, "vn-extra-*.json.gz")))
    for f in names:
        st = load_gz(f, None)
        if st and st.get("items"):
            out.append(st)
    return out


def num(v, cast=float):
    """Portale liefern Zahlen teils als Text ('4', '35.5')."""
    try:
        x = float(str(v).replace(",", "."))
        return cast(x) if x > 0 else None
    except (TypeError, ValueError):
        return None


def dkey(it):
    # gleiches Gebäude (Lage auf ~100 m), gleicher Preis, gleiche Zimmerzahl UND gleiche Fläche
    return (round(it["lat"], 3), round(it["lng"], 3), it.get("price"), num(it.get("beds"), int), num(it.get("size")))


FIELDS = ("id", "url", "title", "price", "lat", "lng", "approx", "beds", "size", "built", "img", "src", "prov",
          "pool", "posted", "first", "kind", "area", "price_max", "upd", "desc", "seller", "fresh")


def cmd_build(a):
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    state = load_gz(a.state, {})
    old_base, geo, seen = state.get("base", {}), state.get("geo", {}), state.get("first", {})
    base, complete, portal_total, ran = {}, False, state.get("portal_total"), False
    for f in sorted(glob.glob(os.path.join(a.shards, "*.json.gz"))):
        s = load_gz(f, None)
        if not s:
            continue
        if "base" in s:
            base.update(s["base"])
            complete, ran = bool(s.get("complete")), True
            portal_total = s.get("portal_total") or portal_total
        geo.update(s.get("geo", {}))
    kept = 0
    if not complete:                       # unvollständiger Abruf: nichts löschen, alten Stand ergänzen
        for k, v in old_base.items():
            if k not in base:
                base[k] = v
                kept += 1
    removed = sum(1 for k in old_base if k not in base)
    new = 0
    for k in base:
        if k not in seen:
            seen[k] = today
            new += 1
    log(f"DotProperty: {len(base)} Inserate, {new} neu, {removed} entfernt, {kept} aus altem Stand"
        f"{'' if complete or not ran else ' (Abruf unvollständig)'}")
    if old_base and complete and len(base) < 0.7 * len(old_base):
        log(f"ABBRUCH: nur {len(base)} statt bisher {len(old_base)} Inserate – alter Stand bleibt veröffentlicht")
        sys.exit(4)

    items, pending = [], 0
    for k, v in base.items():
        it = dict(v)
        it.pop("nimg", None)
        it["src"] = "DotProperty"
        it["first"] = seen.get(k)
        g = geo.get(k)
        if g:
            it["lat"], it["lng"] = g[0], g[1]
        elif g is None:
            pending += 1
        items.append(it)

    # Weitere Portale: nur was noch nicht da ist (gleiche Lage, Preis, Zimmer, Fläche = dasselbe Inserat)
    seen_keys = {dkey(it) for it in items if it.get("lat") is not None}
    sources = {"DotProperty": 0}
    for st in load_extras(a):
        src = st.get("source") or "?"
        n = dup = 0
        for it in st["items"].values():
            it = dict(it, beds=num(it.get("beds"), int), size=num(it.get("size")), price=num(it.get("price"), int), src=src)
            if it.get("lat") is not None and it.get("lng") is not None:
                k = dkey(it)
                if it.get("beds") is not None and it.get("size") is not None and k in seen_keys:
                    dup += 1
                    continue
                seen_keys.add(k)
            if it.get("prov"):
                it["prov"] = C.prov_key(it["prov"])
            fk = it["id"]
            if fk not in seen:
                seen[fk] = today
            it.setdefault("first", seen[fk])
            items.append(it)
            n += 1
        log(f"+{n} von {src} ({dup} doppelt)")

    n0 = len(items)
    items = [it for it in items if it.get("price") and C.keep_home(it)]
    log(f"{n0 - len(items)} aussortiert (kein Wohnraum, Hotel, kein Monatspreis) -> {len(items)}")

    # Lage: genau, sonst Mitte des Bezirks (aus schon verorteten Inseraten), sonst Mitte der Provinz – als „ungefähr“
    def med(v):
        return (sorted(x[0] for x in v)[len(v) // 2], sorted(x[1] for x in v)[len(v) // 2])
    pc, dc = {}, {}
    for it in items:
        if it.get("lat") is not None and it.get("lng") is not None and it.get("prov"):
            pc.setdefault(it["prov"], []).append((it["lat"], it["lng"]))
            if it.get("area"):
                dc.setdefault((it["prov"], C.area_key(it["area"])), []).append((it["lat"], it["lng"]))
    centers = {k: med(v) for k, v in pc.items()}
    dcenters = {k: med(v) for k, v in dc.items() if len(v) >= 3}
    nogeo = approx = 0
    located = []
    for it in items:
        if it.get("lat") is None or it.get("lng") is None:
            c = dcenters.get((it.get("prov"), C.area_key(it.get("area") or ""))) or centers.get(it.get("prov"))
            if not c:
                nogeo += 1
                continue
            it["lat"], it["lng"], it["approx"] = c[0], c[1], 1
            approx += 1
        it["lat"], it["lng"] = round(float(it["lat"]), 6), round(float(it["lng"]), 6)
        if VN_BBOX[0] <= it["lat"] <= VN_BBOX[2] and VN_BBOX[1] <= it["lng"] <= VN_BBOX[3]:
            if not it.get("prov"):
                it["prov"] = min(centers, key=lambda k: (centers[k][0] - it["lat"]) ** 2 + (centers[k][1] - it["lng"]) ** 2) if centers else "vietnam"
            located.append({k: it[k] for k in FIELDS + ("d",) if it.get(k) not in (None, "")})
    items = located
    log(f"Lage: {len(items) - approx} genau, {approx} ungefähr (Bezirks- oder Provinzmitte), {nogeo} noch gar nicht verortet")
    for it in items:
        sources[it["src"]] = sources.get(it["src"], 0) + 1

    pois = load_pois(os.path.join(a.out, "pois"))
    log(f"Orte: {len(pois)}")
    if pois:
        nearest(items, pois)
    tiles = []
    quadtree(items, VN_BBOX, "q", tiles)
    tdir = os.path.join(a.out, "t")
    os.makedirs(tdir, exist_ok=True)
    for f in glob.glob(os.path.join(tdir, "*.json")):
        os.remove(f)
    for tid, b, its in tiles:
        with open(os.path.join(tdir, tid + ".json"), "w", encoding="utf-8") as f:
            json.dump({"id": tid, "listings": its}, f, ensure_ascii=False, separators=(",", ":"))
    provs = {}
    for it in items:
        provs.setdefault(it["prov"], []).append(it)
    pcen = {k: med([(i["lat"], i["lng"]) for i in v]) for k, v in provs.items()}
    idx = {
        "generated": now.strftime("%Y-%m-%dT%H:%M+00:00"), "fx": C.vnd_per_eur(), "count": len(items),
        "new_since_last": new, "removed_since_last": removed, "sources": sources,
        "coverage": {"sz": sum(1 for it in items if it.get("size")), "by": sum(1 for it in items if it.get("built")),
                     "exact": len(items) - approx, "approx": approx, "nogeo": nogeo, "geo_pending": pending},
        "portal_total": portal_total, "complete": complete,
        "provinces": sorted([{"key": k, "name": C.prov_name(k), "n": len(v),
                              "lat": round(pcen[k][0], 4), "lng": round(pcen[k][1], 4)} for k, v in provs.items()],
                            key=lambda x: -x["n"]),
        "tiles": [{"id": tid, "b": [round(x, 5) for x in b], "n": len(its)} for tid, b, its in tiles],
    }
    with open(os.path.join(a.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, separators=(",", ":"))
    keep = set(base)
    state = {"base": base, "geo": {k: v for k, v in geo.items() if k in keep},
             "first": {k: v for k, v in seen.items() if k in keep or not k.startswith("dv-")},
             "portal_total": portal_total, "generated": idx["generated"]}
    save_gz(os.path.join(a.out, "state.json.gz"), state)
    log(f"Fertig: {len(items)} Inserate in {len(tiles)} Kacheln (größte {max((len(t[2]) for t in tiles), default=0)}), "
        f"Quellen {sources}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crawl")
    c.add_argument("--state", default="vn-state.json.gz")
    c.add_argument("--out", required=True)
    c.add_argument("--max-price-test", type=int, nargs=2, default=None, help="nur diesen Preisbereich (Test)")
    g = sub.add_parser("geo")
    g.add_argument("--state", default="vn-state.json.gz")
    g.add_argument("--shards", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--limit", type=int, default=0)
    b = sub.add_parser("build")
    b.add_argument("--shards", required=True)
    b.add_argument("--state", default="vn-state.json.gz")
    b.add_argument("--out", default=os.path.join(C.ROOT, "site", "data", "vn"))
    b.add_argument("--extra", default="", help="Ordner mit vn-extra-*.json.gz (sonst aus dem Release)")
    b.add_argument("--no-remote", action="store_true")
    a = ap.parse_args()
    {"crawl": cmd_crawl, "build": cmd_build, "geo": cmd_geo}[a.cmd](a)


if __name__ == "__main__":
    main()
