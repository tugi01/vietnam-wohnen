"""Wetter-Vergleich für Vietnam -> site/data/klima.json (einmalig bzw. bei Bedarf von Hand).

Quelle: Open-Meteo Archiv (ERA5), Tageswerte 2015 bis 2024. Regentag = mindestens 1 mm.
Aufruf:  python3 scraper/klima.py      (nutzt curl, weil urllib auf macOS Zertifikatsprobleme hat)
"""
import json
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACES = [("Sa Pa", 22.336, 103.84), ("Hanoi", 21.03, 105.85), ("Ha Long", 20.95, 107.07), ("Hue", 16.463, 107.59),
          ("Da Nang", 16.05, 108.245), ("Hoi An", 15.88, 108.335), ("Quy Nhon", 13.77, 109.23),
          ("Nha Trang", 12.245, 109.19), ("Da Lat", 11.94, 108.44), ("Mui Ne", 10.94, 108.28),
          ("Vung Tau", 10.35, 107.085), ("Ho-Chi-Minh-Stadt", 10.776, 106.7), ("Can Tho", 10.035, 105.78),
          ("Phu Quoc", 10.215, 103.96)]
MON = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


def dry_text(days):
    """Die drei Monate mit den wenigsten Regentagen, in Kalenderfolge: 'Feb (1), Mär (2), Jan (2)'."""
    best = sorted(sorted(range(12), key=lambda m: days[m])[:3])
    return ", ".join(f"{MON[m]} ({round(days[m])})" for m in best)


def main():
    out = {"source": "Open-Meteo, Tageswerte 2015 bis 2024, Regentag = mindestens 1 mm", "places": {}}
    for name, lat, lng in PLACES:
        url = (f"https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lng}&start_date=2015-01-01"
               "&end_date=2024-12-31&daily=precipitation_sum,temperature_2m_max&timezone=Asia%2FBangkok")
        for attempt in range(6):
            r = subprocess.run(["curl", "-s", "-m", "90", url], capture_output=True, text=True)
            try:
                d = json.loads(r.stdout)["daily"]
                break
            except Exception:  # noqa: BLE001   (Minutengrenze des Dienstes: warten und noch einmal)
                print("warte …", r.stdout[:120], flush=True)
                time.sleep(65)
        else:
            raise SystemExit("Open-Meteo antwortet nicht")
        rain = [[0, 0] for _ in range(12)]
        mm = 0.0
        tmax = []
        for day, p, t in zip(d["time"], d["precipitation_sum"], d["temperature_2m_max"]):
            m = int(day[5:7]) - 1
            rain[m][1] += 1
            if p is not None and p >= 1:
                rain[m][0] += 1
            mm += p or 0
            if t is not None:
                tmax.append(t)
        per_month = [round(a / b * [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][i], 1) for i, (a, b) in enumerate(rain)]
        out["places"][name] = {"lat": lat, "rain_days_year": round(sum(per_month)), "mm_year": round(mm / 10),
                               "rain_days_month": per_month, "tmax_avg": round(sum(tmax) / len(tmax), 1),
                               "dry": dry_text(per_month)}
        print(name, out["places"][name], flush=True)
        time.sleep(6)
    with open(os.path.join(ROOT, "site", "data", "klima.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
