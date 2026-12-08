# Vietnam Wohnen – Datenvertrag

Gilt für Abruf (`scraper/vn_crawl.py`), Orte (`scraper/vn_pois.py`), Detaildienst (`worker/worker.js`) und App (`site/`).

## Quellen
* DotProperty Vietnam, Listenseiten `https://www.dotproperty.com.vn/en/properties-for-rent?min_price=…&max_price=…&page=N`
  (HTML, 25 Inserate je Seite, robots.txt erlaubt sie). Je Suche zeigt das Portal höchstens 50 Seiten, deshalb
  wird nach Preis und wenn nötig nach Fläche (`min_sqm`, `max_sqm`) geteilt.
* Die Liste nennt keine Koordinaten. Sie stehen auf der Inseratseite (`var gps_lat`, `var gps_lon`) und werden je
  Inserat einmal geholt und im Zustand gemerkt (`geo`). Bis dahin: Mitte des Bezirks, `approx:1`.
* Weitere Portale liefern `vn-extra-<kürzel>.json.gz` im Release `vn-data`
  (`{"source": "Name", "items": {id: L}}`), `build` führt sie zusammen und entfernt Doppelte
  (gleiche Lage auf 3 Stellen, gleicher Preis, gleiche Zimmerzahl, gleiche Fläche).

## Veröffentlichte Dateien (GitHub Pages, NICHT im git-Repo)
```
site/data/vn/index.json          Übersicht
site/data/vn/t/<tileId>.json     Kachel mit Inseraten
site/data/vn/pois/<cellId>.json  Orte, Raster 1°×1°, cellId = "<floor(lat)>_<floor(lng)>"
site/data/vn-status.json         {"ready":true}, sobald Daten da sind
```
Release `vn-data`: `vn-data.tar.gz` (Ordner `vn` mit Kacheln und Orten), `vn-state.json.gz` (Zustand des Abrufs:
`base`, `geo`, `first`), `vn-extra-*.json.gz`.

### index.json
`generated`, `fx` {rate = ₫ je Euro, date, source}, `count`, `sources` {Portal: Anzahl}, `coverage`
{sz, by, exact, approx, nogeo, geo_pending}, `portal_total`, `complete`, `provinces` [{key, name, n, lat, lng}],
`tiles` [{id, b:[s,w,n,e], n}].
Kacheln: Quadtree über (8.0, 102.0) bis (23.6, 110.0), geteilt über 1500 Inseraten. id = "q" + Ziffern 0 bis 3.

### Inserat L in einer Kachel (fehlende Felder weglassen)
| Feld | Bedeutung |
|---|---|
| id | "dv-…" DotProperty, andere Portale mit eigenem Kürzel |
| url, title | Inserat |
| price | Monatsmiete in ₫ |
| lat, lng, approx | Lage, approx:1 = nur Bezirks- oder Provinzmitte |
| beds, size | Schlafzimmer, m² |
| img | Titelfoto |
| desc | Anfang der Beschreibung (bis 220 Zeichen) |
| kind | Wohnung, Haus, Villa, Reihenhaus, Zimmer … |
| prov, area | Provinz-Schlüssel, Bezirk |
| src | Portal |
| pool | "privat" / "gemeinschaft" |
| fresh | 1 = vom Portal als neu markiert |
| posted, first | Einstelldatum (wenn das Portal es nennt), erstmals gesehen |
| d | nächste Orte {"Moschee":[km, "Name", lat, lng], …}, Luftlinie × 1,3 |

## Detaildienst
`GET https://vietnam-wohnen-img.tugrulc.workers.dev/detail?u=<Inserat-URL>` -> `{ok, price, size, beds, baths,
lat, lng, images[], description, pool, furniture, seller}` oder `{ok:false, gone:true}`.
Nur Adressen aus der Liste `PORTALS` in `worker/worker.js`. Cache 7 Tage.
