#!/usr/bin/env python3
"""Fetch live Google Scholar citations for Dongjie Cheng and update _data/citations.yml."""

import datetime
import json
import os
import re
import sys
import urllib.request

SCHOLAR_ID = "s6x7gQcAAAAJ"
DATA_YML = os.path.join("_data", "citations.yml")
DATA_JSON = os.path.join("files", "citations.json")

# Map arXiv IDs to case-insensitive title keywords on Google Scholar
PAPER_MATCHERS = {
    "2610.21910": ["coworld reasoner", "co-world reasoner"],
    "2601.17761": ["ar-omni"],
    "2601.09536": ["omni-r1"],
    "2405.14622": ["calibrated self-rewarding"],
    "2402.15759": ["tv-sam"],
    "2305.00035": ["sam on medical images"],
    "2412.05722": ["evaluating hallucination in text-to-image"],
}


def load_existing():
    data = {"updated": "", "total": 0, "h_index": 0, "i10_index": 0, "papers": {}}
    if not os.path.exists(DATA_YML):
        return data
    in_papers = False
    with open(DATA_YML, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line == "papers:":
                in_papers = True
                continue
            if in_papers and ":" in line:
                k, v = line.split(":", 1)
                data["papers"][k.strip().strip('"')] = int(v.strip())
            elif ":" in line:
                k, v = line.split(":", 1)
                k = k.strip()
                v = v.strip().strip('"')
                if k in ("total", "h_index", "i10_index"):
                    data[k] = int(v)
                elif k == "updated":
                    data[k] = v
    return data


def fetch_google_scholar():
    url = f"https://scholar.google.com/citations?user={SCHOLAR_ID}&hl=en&pagesize=100"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="ignore")

    stats = re.findall(r'<td class="gsc_rsb_std">(\d+)</td>', html)
    if len(stats) < 5:
        raise RuntimeError("Could not parse Google Scholar stats table (possibly rate-limited).")

    total = int(stats[0])
    h_index = int(stats[2])
    i10_index = int(stats[4])

    rows = re.findall(
        r'class="gsc_a_at"[^>]*>([^<]+)</a>.*?class="gsc_a_ac[^"]*">(\d*)</a>',
        html,
        flags=re.S,
    )
    papers = {}
    for title, cites_str in rows:
        t_low = title.lower()
        cites = int(cites_str) if cites_str.isdigit() else 0
        for aid, keywords in PAPER_MATCHERS.items():
            if any(kw in t_low for kw in keywords):
                papers[aid] = max(papers.get(aid, 0), cites)

    return {"total": total, "h_index": h_index, "i10_index": i10_index, "papers": papers}


def save_outputs(data):
    os.makedirs(os.path.dirname(DATA_YML), exist_ok=True)
    os.makedirs(os.path.dirname(DATA_JSON), exist_ok=True)

    lines = [
        "# Auto-updated daily by .github/workflows/update-citations.yml",
        f'updated: "{data["updated"]}"',
        f'total: {data["total"]}',
        f'h_index: {data["h_index"]}',
        f'i10_index: {data["i10_index"]}',
        "papers:",
    ]
    for aid in PAPER_MATCHERS:
        lines.append(f'  "{aid}": {data["papers"].get(aid, 0)}')

    with open(DATA_YML, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    with open(DATA_JSON, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def main():
    existing = load_existing()
    try:
        fresh = fetch_google_scholar()
    except Exception as exc:
        print(f"Warning: Google Scholar fetch skipped ({exc}). Keeping existing data.")
        return 0

    # Guard against partial/empty scrapes wiping valid counts
    if fresh["total"] < existing.get("total", 0):
        print(f"Warning: fetched total {fresh['total']} < existing {existing['total']}; skipping.")
        return 0

    merged_papers = dict(existing.get("papers", {}))
    for aid in PAPER_MATCHERS:
        merged_papers[aid] = max(merged_papers.get(aid, 0), fresh["papers"].get(aid, 0))

    changed = (
        fresh["total"] != existing.get("total")
        or fresh["h_index"] != existing.get("h_index")
        or fresh["i10_index"] != existing.get("i10_index")
        or merged_papers != existing.get("papers", {})
    )

    if not changed:
        print(f"Citations unchanged (total={fresh['total']}).")
        return 0

    updated = {
        "updated": datetime.date.today().isoformat(),
        "total": fresh["total"],
        "h_index": fresh["h_index"],
        "i10_index": fresh["i10_index"],
        "papers": merged_papers,
    }
    save_outputs(updated)
    print(f"Updated citations: total={updated['total']}, papers={updated['papers']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
