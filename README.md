# Vietnam Wohnen

Mietwohnungen und Miethäuser in ganz Vietnam auf einer Karte, mit Preis in Euro und dem Weg zu Strand,
Moschee, Muay Thai, Minimarkt, Markt, Einkauf und Krankenhaus. Installierbare Web-App (PWA), ohne Konto,
ohne Cookies, ohne Werbung.

Live: https://tugi01.github.io/vietnam-wohnen/

Schwester-App von Thailand Wohnen, aber ein eigenes Projekt mit eigenen Daten und eigenem Detaildienst.

## Aufbau

| Teil | Ort |
|---|---|
| App | `site/` (GitHub Pages) |
| Abruf der Inserate, Kacheln | `scraper/vn_crawl.py` (Ablauf: `.github/workflows/vietnam.yml`, täglich) |
| Orte für die Entfernungen | `scraper/vn_pois.py` (OpenStreetMap, von Hand bei Bedarf) |
| Sehenswürdigkeiten | `scraper/sights.py` (Wikidata) |
| Wettervergleich | `scraper/klima.py` (Open-Meteo) |
| Detaildienst | `worker/` (Cloudflare Worker `vietnam-wohnen-img`) |
| Tests | `tests/` (Playwright) |

Die Inseratdaten liegen nicht im Repo, sondern im Release `vn-data`. Datenvertrag: `docs/vietnam-data.md`.

## Regeln für den Abruf

Immer nur ein Abruf gleichzeitig, mit Pause. Nur Seiten, die die robots.txt des Portals erlaubt. Bei 403, 429
oder einer Sperrseite hört der Abruf sofort auf und der alte Stand bleibt online. Sperren werden nie umgangen.

## Lokal testen

```
python3 -m http.server 8770 -d site        # im Hintergrund
node tests/vn-check.mjs && node tests/iphone-audit.mjs && node tests/tapfx.mjs
```
Dafür müssen Kacheln unter `site/data/vn/` liegen (`gh release download vn-data -p vn-data.tar.gz`, nach
`site/data` entpacken) und `site/data/vn-status.json` muss `{"ready":true}` enthalten (vor dem Commit zurücksetzen).
