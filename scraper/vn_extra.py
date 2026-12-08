"""Vietnam Wohnen – weitere Portale neben DotProperty: Mogi, Alonhadat, Muaban, Homedy, Rever.

  python3 scraper/vn_extra.py --source mogi --state vn-extra-mogi.json.gz [--phase list|geo|both]

Ergebnis je Portal: vn-extra-<kürzel>.json.gz im Release vn-data
  {"source": Name, "items": {id: Inserat}, "geo": {id: [lat,lng] | 0}, "first": {id: Datum}, "ok_date", "complete"}
vn_crawl.py build führt alle Portale zusammen.

list  Listenseiten der Wohn-Rubriken (Wohnung, Haus, Villa, Zimmer). Büros, Läden, Lager, Grundstücke werden gar
      nicht erst abgerufen. Wie jede Liste geblättert und wo sie geteilt wird, steht bei jedem Portal unten.
geo   Nur Mogi und Homedy nennen Koordinaten, und nur auf der Inseratseite. Sie werden je Inserat einmal geholt
      und gemerkt. Rever nennt sie schon in der Liste. Alonhadat und Muaban nennen keine: deren Inserate liegen
      in der Mitte ihres Bezirks („Lage ≈“).

Höflich: je Portal immer nur EIN Abruf gleichzeitig, Pause VN_DELAY Sekunden, nur von robots.txt erlaubte Seiten.
Bei 403/429 oder einer Sperrseite hört der Abruf sofort auf, der alte Stand bleibt. Nichts wird umgangen.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vn_common as C  # noqa: E402
from vn_common import log, load_gz, save_gz  # noqa: E402
from portals import alonhadat, homedy, mogi, muaban, rever  # noqa: E402

DELAY = float(os.environ.get("VN_DELAY", "2.5"))
NAMES = {"mogi": "Mogi", "alonhadat": "Alonhadat", "muaban": "Muaban", "homedy": "Homedy", "rever": "Rever"}
MAX_STALE_DAYS = 14
KEEP = ("id", "url", "title", "price", "size", "beds", "lat", "lng", "img", "posted", "kind", "prov", "area", "desc")


class Stop(Exception):
    pass


class Run:
    def __init__(self, budget_s, max_pages=0):
        self.t0, self.budget, self.max_pages = time.time(), budget_s, max_pages
        self.pages = 0
        self.items = {}
        self.blocked = self.timeout = False
        self.notes = []

    def get(self, url):
        """Seite laden. '' bei 404. Wirft Stop bei Sperre, Zeitende oder wiederholtem Fehler."""
        if time.time() - self.t0 > self.budget or (self.max_pages and self.pages >= self.max_pages):
            self.timeout = True
            raise Stop("Zeit- oder Seitenbudget erreicht")
        for attempt in range(3):
            try:
                page = C.fetch(url)
                self.pages += 1
                time.sleep(DELAY)
                return page
            except C.Blocked as e:
                self.blocked = True
                raise Stop(f"Zugriff verweigert: {str(e)[:80]}") from e
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    self.pages += 1
                    time.sleep(DELAY)
                    return ""
                log("Fehler", url, e)
            except Exception as e:  # noqa: BLE001
                log("Fehler", url, str(e)[:100])
            time.sleep(15)
        raise Stop(f"dreimal Fehler bei {url}")

    def add(self, it, **extra):
        it = dict(it, **extra)
        if not it.get("price") or not it.get("url"):
            return False
        new = it["id"] not in self.items
        self.items[it["id"]] = {k: it[k] for k in KEEP if it.get(k) not in (None, "")}
        return new

    def page_log(self, what):
        if self.pages % 100 == 0:
            log(f"  {self.pages} Seiten, {len(self.items)} Inserate ({what})")


# ---------------------------------------------------------------- Rever (Koordinaten in der Liste)
def list_rever(r: Run):
    for prov in ("ho-chi-minh", "binh-duong", "dong-nai", "long-an"):
        for kind in rever.RESIDENTIAL_KINDS:
            p = 1
            while p <= 400:
                items, _ = rever.parse_list(r.get(rever.list_url(p, prov, kind)))
                if not items:
                    break
                for it in items:
                    r.add(it, kind=rever.KINDS[kind][0])
                r.page_log(f"{prov} {kind}")
                p += 1


# ---------------------------------------------------------------- Mogi (keine Seitengrenze)
def list_mogi(r: Run):
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)).date()
    for kind in mogi.KINDS:
        p, empty = 1, 0
        while p <= 6000:
            items, total = mogi.parse_list(r.get(mogi.list_url(p, kind)), today)
            if not items:
                empty += 1
                if empty >= 2:
                    break
                p += 1
                continue
            empty = 0
            for it in items:
                if it.get("residential"):
                    r.add(it)
            r.page_log(kind)
            if total and p > total / 15 + 3:
                break
            p += 1


# ---------------------------------------------------------------- Alonhadat (keine Seitengrenze, keine Koordinaten)
def list_alonhadat(r: Run):
    for kind in alonhadat.RESIDENTIAL_KINDS:
        p, total = 1, None
        while p <= 3000:
            items, t = alonhadat.parse_list(r.get(alonhadat.list_url(p, kind)))
            total = t or total
            if not items:
                break
            for it in items:
                r.add(it, kind=alonhadat.KINDS[kind][0], prov=it.get("prov_old") or it.get("prov"))
            r.page_log(kind)
            if len(items) < alonhadat.PAGE_SIZE and (not total or p >= total / alonhadat.PAGE_SIZE):
                break
            p += 1


# ---------------------------------------------------------------- Homedy (höchstens 200 Seiten je Liste)
HOMEDY_HCM = """huyen-binh-chanh huyen-nha-be huyen-hoc-mon huyen-cu-chi huyen-can-gio quan-1 quan-2 quan-3 quan-4 quan-5 quan-6
quan-7 quan-8 quan-9 quan-10 quan-11 quan-12 quan-binh-tan quan-binh-thanh quan-go-vap quan-phu-nhuan quan-tan-binh
quan-tan-phu quan-thu-duc""".split()
HOMEDY_PROV = homedy.PROVINCES + ["an-giang", "ha-nam", "ha-tinh", "hai-duong", "phu-yen", "kien-giang", "quang-nam",
                                  "nghe-an", "thanh-hoa", "dak-lak", "tay-ninh", "tien-giang", "thai-nguyen"]
HOMEDY_CAP = homedy.MAX_PAGE * homedy.PAGE_SIZE


def list_homedy(r: Run):
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)).date()

    def walk(cat, loc, first=None):
        p = 1
        while p <= homedy.MAX_PAGE:
            page = first if (p == 1 and first is not None) else r.get(homedy.list_url(p, cat, loc))
            if p > 1 and homedy.page_index(page) != p:       # hinter dem Ende liefert das Portal wieder Seite 1
                break
            items, _ = homedy.parse_list(page, today)
            if not items:
                break
            for it in items:
                if it.get("res") is not False:
                    r.add(it, kind=it.get("kind") or homedy.CATEGORIES[cat][1])
            r.page_log(f"{cat} {loc or ''}")
            p += 1

    for cat in homedy.RESIDENTIAL:
        first = r.get(homedy.list_url(1, cat))
        _, total = homedy.parse_list(first, today)
        if not total or total <= HOMEDY_CAP:
            walk(cat, None, first)
            continue
        log(f"Homedy {cat}: {total} Inserate, über der Grenze von {HOMEDY_CAP} -> je Provinz")
        for prov in HOMEDY_PROV:
            pf = r.get(homedy.list_url(1, cat, prov))
            _, pt = homedy.parse_list(pf, today)
            walk(cat, prov, pf)
            if pt and pt > HOMEDY_CAP and prov == "tp-ho-chi-minh":
                for d in HOMEDY_HCM:
                    walk(cat, f"{d}-tp-ho-chi-minh")
            elif pt and pt > HOMEDY_CAP:
                r.notes.append(f"Homedy {cat} {prov}: {pt} Inserate, nur die ersten {HOMEDY_CAP} lesbar")


# ---------------------------------------------------------------- Muaban (höchstens 50 Seiten je Liste, keine Koordinaten)
MB_CAP = muaban.MAX_PAGE * 20


def list_muaban(r: Run):
    def walk(kind, loc, band, first=None):
        """Preis aufsteigend lesen; abgelaufene Inserate stehen am Ende -> dort aufhören.
        Rückgabe False, wenn die Seitengrenze erreicht wurde und noch laufende Inserate kamen."""
        p = 1
        while p <= muaban.MAX_PAGE:
            page = first if (p == 1 and first is not None) else r.get(muaban.list_url(p, kind, loc, band, 2))
            if not page:
                return True
            items, _ = muaban.parse_list(page)
            live = [it for it in items if not it.get("expired")]
            for it in live:
                if it.get("residential"):
                    r.add(it, desc=(it.get("summary") or "")[:220] or None)
            r.page_log(f"{kind} {loc}")
            if not live or len(items) < 20:
                return True
            p += 1
        return False

    def split(kind, loc, lo, hi, depth=0):
        first = r.get(muaban.list_url(1, kind, loc, (lo, hi), 2))
        if not first:
            return
        _, total = muaban.parse_list(first)
        if (total or 0) > 3 * MB_CAP and hi - lo > 200_000 and depth < 12:
            mid = int((max(lo, 500_000) * hi) ** 0.5)
            split(kind, loc, lo, mid, depth + 1)
            split(kind, loc, mid + 1, hi, depth + 1)
            return
        if not walk(kind, loc, (lo, hi), first):
            if hi - lo > 200_000 and depth < 12:
                mid = int((max(lo, 500_000) * hi) ** 0.5)
                split(kind, loc, lo, mid, depth + 1)
                split(kind, loc, mid + 1, hi, depth + 1)
            else:
                r.notes.append(f"Muaban {kind} {loc} {lo}-{hi}: über der Seitengrenze, Rest nicht lesbar")

    for kind in muaban.KINDS:
        for _, slug in muaban.CITIES.values():
            first = r.get(muaban.list_url(1, kind, slug, None, 2))
            if not first:
                continue
            _, total = muaban.parse_list(first)
            if (total or 0) <= MB_CAP:
                walk(kind, slug, None, first)
            else:
                split(kind, slug, 0, 2_000_000_000)


LISTERS = {"rever": list_rever, "mogi": list_mogi, "alonhadat": list_alonhadat, "homedy": list_homedy,
           "muaban": list_muaban}
DETAIL = {"mogi": mogi.parse_detail, "homedy": homedy.parse_detail}       # Portale mit Koordinaten auf der Inseratseite


def in_vn(lat, lng):
    try:
        return 8.0 <= float(lat) <= 23.6 and 102.0 <= float(lng) <= 110.0
    except (TypeError, ValueError):
        return False


def phase_list(src, st, budget, max_pages):
    r = Run(budget, max_pages)
    ok = False
    try:
        LISTERS[src](r)
        ok = True
    except Stop as e:
        log("Liste endet vorzeitig:", e)
    today = dt.date.today().isoformat()
    old = st.get("items", {})
    if ok and old and len(r.items) < 0.6 * len(old):
        log(f"Nur {len(r.items)} statt bisher {len(old)} Inserate – alter Stand bleibt (Portal umgebaut?)")
        r.notes.append("auffällig wenige Inserate, alter Stand behalten")
        ok = False
    items = dict(r.items) if ok else {**old, **r.items}
    first = st.get("first", {})
    for k in items:
        first.setdefault(k, today)
    st.update(source=NAMES[src], items=items, first={k: v for k, v in first.items() if k in items},
              complete=ok, notes=r.notes, pages=r.pages)
    if ok:
        st["ok_date"] = today
    log(f"{NAMES[src]}: {r.pages} Seiten, {len(r.items)} Inserate gelesen, Stand {len(items)}, vollständig: {ok}"
        + (f", Hinweise: {r.notes}" if r.notes else ""))
    return r.blocked


def phase_geo(src, st, budget, limit):
    parse = DETAIL.get(src)
    if not parse:
        return False
    geo = st.setdefault("geo", {})
    items = st.get("items", {})
    todo = [it for k, it in items.items() if k not in geo and it.get("lat") is None]
    # zuerst je Bezirk drei, dann alles außerhalb der zwei Millionenstädte, dann der Rest
    have, seed, rest = {}, [], []
    for it in todo:
        d = (C.prov_key(it.get("prov") or ""), C.area_key(it.get("area") or ""))
        if have.get(d, 0) < 3:
            have[d] = have.get(d, 0) + 1
            seed.append(it)
        else:
            rest.append(it)
    rest.sort(key=lambda it: C.prov_key(it.get("prov") or "") in ("ho-chi-minh", "ha-noi"))
    todo = seed + rest
    log(f"{NAMES[src]}: Lage fehlt für {len(todo)} von {len(items)} Inseraten")
    t0, n, err, blocked = time.time(), 0, 0, False
    for it in todo:
        if time.time() - t0 > budget or (limit and n >= limit):
            break
        try:
            d = parse(C.fetch(it["url"]))
            g = [round(float(d["lat"]), 6), round(float(d["lng"]), 6)] if in_vn(d.get("lat"), d.get("lng")) else 0
        except C.Blocked as e:
            log("Zugriff verweigert –", str(e)[:80])
            blocked = True
            break
        except urllib.error.HTTPError as e:
            if e.code not in (404, 410):
                err += 1
                continue
            g = 0
        except Exception as e:  # noqa: BLE001
            err += 1
            log("Fehler", it["url"][-60:], str(e)[:80])
            time.sleep(10)
            if err > 50:
                break
            continue
        geo[it["id"]] = g
        n += 1
        if n % 500 == 0:
            log(f"  {n} Inseratseiten gelesen")
        time.sleep(DELAY)
    st["geo"] = {k: v for k, v in geo.items() if k in items}
    log(f"{NAMES[src]}: {n} Inseratseiten gelesen, {err} Fehler, noch offen {len(todo) - n}, {time.time() - t0:.0f} s")
    return blocked


def finish(st):
    """Gemerkte Lage in die Inserate eintragen (build liest nur items)."""
    geo = st.get("geo", {})
    for k, it in st.get("items", {}).items():
        g = geo.get(k)
        if g:
            it["lat"], it["lng"] = g
        it["first"] = st.get("first", {}).get(k)
    st["located"] = sum(1 for it in st.get("items", {}).values() if it.get("lat") is not None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, choices=sorted(LISTERS))
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--phase", default="both", choices=["list", "geo", "both"])
    ap.add_argument("--max-pages", type=int, default=0, help="Test: nach so vielen Listenseiten aufhören")
    ap.add_argument("--limit", type=int, default=0, help="Test: höchstens so viele Inseratseiten")
    a = ap.parse_args()
    budget = float(os.environ.get("VN_MAX_SECONDS", "17500"))
    st = load_gz(a.state, {})
    t0 = time.time()
    blocked = False
    if a.phase in ("list", "both"):
        blocked = phase_list(a.source, st, budget, a.max_pages)
    if a.phase in ("geo", "both") and not blocked:
        blocked = phase_geo(a.source, st, max(0, budget - (time.time() - t0)), a.limit)
    finish(st)
    st["generated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M+00:00")
    save_gz(a.out or a.state, st)
    log(f"{NAMES[a.source]}: gespeichert, {len(st.get('items', {}))} Inserate, davon {st['located']} mit Koordinaten")
    if blocked:
        print(f"::warning::{NAMES[a.source]} verweigert den Zugriff – alter Stand bleibt, nichts wird umgangen")
        stale = (dt.date.today() - dt.date.fromisoformat(st.get("ok_date", dt.date.today().isoformat()))).days
        if stale == MAX_STALE_DAYS + 1:
            sys.exit(3)          # genau eine Erinnerung, wenn der Stand zu alt wird


if __name__ == "__main__":
    main()
