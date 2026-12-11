#!/usr/bin/env python3
"""Fetch live MapMyVisitors historical stats for Dongjie Cheng and update _data/visitors.yml."""

import datetime
import json
import os
import re
import sys
import urllib.request

PROFILE_URL = "https://mapmyvisitors.com/web/1bxcp"
DATA_YML = os.path.join("_data", "visitors.yml")
DATA_JSON = os.path.join("files", "visitors.json")


def load_existing():
    if os.path.exists(DATA_JSON):
        try:
            with open(DATA_JSON, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"pageviews": 0, "visits": 0, "last_30_days": 0, "since": "Jan 9, 2025", "countries": [], "points": []}


def fetch_html(local_fallback=None):
    if local_fallback and os.path.exists(local_fallback):
        with open(local_fallback, encoding="utf-8", errors="ignore") as f:
            return f.read()
    req = urllib.request.Request(
        PROFILE_URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            )
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def parse_profile(html):
    m_pv = re.search(r"Total Pageviews.*?([\d,]{2,})", html, re.S)
    m_vis = re.search(r"([\d,]+)</strong>\s*total visits", html, re.I)
    m_30 = re.search(r"Last 30 days.*?([\d,]+)", html, re.S)
    m_since = re.search(r"Since\s+([A-Za-z]+\s+\d+\w*\s+\d{4})", html)

    if not m_pv or not m_vis:
        raise RuntimeError("Could not parse pageviews/visits from MapMyVisitors profile.")

    pageviews = int(m_pv.group(1).replace(",", ""))
    visits = int(m_vis.group(1).replace(",", ""))
    last_30 = int(m_30.group(1).replace(",", "")) if m_30 else 0
    since_raw = m_since.group(1).strip() if m_since else "Jan 9, 2025"
    since = re.sub(r"(\d+)(?:st|nd|rd|th)\s+", r"\1, ", since_raw)

    ctry_re = re.compile(
        r'<span class="flag ([a-z]{2})"[^>]*></span>\s*<span class="vstor">([^<]+)</span>\s*</td>\s*<td[^>]*>.*?</td>\s*<td[^>]*>\s*([\d,]+)\s*</td>',
        re.S,
    )
    countries = []
    seen_codes = set()
    for code, name, cnt in ctry_re.findall(html):
        iso = code.upper()
        if iso in seen_codes:
            continue
        seen_codes.add(iso)
        countries.append({"code": iso, "name": name.strip(), "visits": int(cnt.replace(",", ""))})
    countries.sort(key=lambda x: x["visits"], reverse=True)

    points = []
    m_pts = re.search(r"var\s+addressPoints\s*=\s*(\[\[.*?\]\]);", html, re.S)
    if m_pts:
        raw_pts = json.loads(m_pts.group(1))
        for item in raw_pts:
            try:
                lat = round(float(item[0]), 2)
                lon = round(float(item[1]), 2)
                label = str(item[2]).strip()
                cnt = int(item[3])
            except Exception:
                continue
            if not label or "unknown" in label.lower() or lat < -60 or lat > 85:
                continue
            points.append({"lat": lat, "lon": lon, "label": label, "visits": cnt})
    points.sort(key=lambda x: x["visits"], reverse=True)

    return {
        "updated": datetime.date.today().isoformat(),
        "since": since,
        "pageviews": pageviews,
        "visits": visits,
        "last_30_days": last_30,
        "countries_count": len(countries),
        "countries": countries,
        "points": points,
    }


def save_outputs(data):
    os.makedirs(os.path.dirname(DATA_YML), exist_ok=True)
    os.makedirs(os.path.dirname(DATA_JSON), exist_ok=True)

    with open(DATA_JSON, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")

    lines = [
        "# Auto-updated daily by .github/workflows/update-citations.yml",
        f'updated: "{data["updated"]}"',
        f'since: "{data["since"]}"',
        f'pageviews: {data["pageviews"]}',
        f'visits: {data["visits"]}',
        f'last_30_days: {data["last_30_days"]}',
        f'countries_count: {data["countries_count"]}',
        "top_countries:",
    ]
    for c in data["countries"][:8]:
        safe_name = c["name"].replace('"', '\\"')
        lines.append(f'  - code: "{c["code"]}"')
        lines.append(f'    name: "{safe_name}"')
        lines.append(f'    visits: {c["visits"]}')

    with open(DATA_YML, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main():
    local_arg = sys.argv[1] if len(sys.argv) > 1 else None
    existing = load_existing()
    try:
        html = fetch_html(local_arg)
        fresh = parse_profile(html)
    except Exception as exc:
        print(f"Warning: MapMyVisitors fetch skipped ({exc}). Keeping existing data.")
        return 0

    if fresh["pageviews"] < existing.get("pageviews", 0) or fresh["visits"] < existing.get("visits", 0):
        print("Warning: fetched visitor counts lower than existing; skipping overwrite.")
        return 0

    if (
        fresh["pageviews"] == existing.get("pageviews")
        and fresh["visits"] == existing.get("visits")
        and fresh["last_30_days"] == existing.get("last_30_days")
        and fresh["countries_count"] == existing.get("countries_count")
        and len(fresh["points"]) == len(existing.get("points", []))
    ):
        print(f"Visitor stats unchanged (pageviews={fresh['pageviews']}, visits={fresh['visits']}).")
        return 0

    save_outputs(fresh)
    print(
        f"Updated visitor stats: pageviews={fresh['pageviews']}, visits={fresh['visits']}, "
        f"countries={fresh['countries_count']}, points={len(fresh['points'])}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
