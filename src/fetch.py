"""Pull monthly Wayback Machine captures for each page in pages.csv.

Raw HTML goes to cache/ (gitignored, never committed). Only derived selector
sets are written to data/.
"""
import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor


import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "cache")
UA = {"User-Agent": "selector-drift-check/0.1 (research script)"}
FROM, TO = "20240101", "20251231"


def get(url, tries=4, timeout=60):
    for i in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            if r.status_code in (429, 502, 503, 504):
                time.sleep(5 * (i + 1))
                continue
            return r
        except requests.RequestException:
            time.sleep(5 * (i + 1))
    return None


def captures(url):
    q = ("https://web.archive.org/cdx/search/cdx?url=" + url +
         f"&from={FROM}&to={TO}&output=json&filter=statuscode:200"
         "&filter=mimetype:text/html&collapse=timestamp:6&fl=timestamp,original,digest")
    r = get(q)
    if r is None or r.status_code != 200 or not r.text.strip():
        return None
    rows = r.json()
    if not rows:
        return []
    return [dict(zip(rows[0], x)) for x in rows[1:]]


PAUSE = 4.5  # seconds between Wayback requests, about 13 per minute


def fetch_one(d, c):
    out = os.path.join(d, c["timestamp"] + ".html")
    if os.path.exists(out):
        return True
    # identical digest means identical bytes: copy instead of refetching
    for f in os.listdir(d):
        if f.endswith(".digest") and open(os.path.join(d, f)).read() == c["digest"]:
            src = os.path.join(d, f[:-7] + ".html")
            if os.path.exists(src):
                with open(src, "rb") as a, open(out, "wb") as b:
                    b.write(a.read())
                open(out[:-5] + ".digest", "w").write(c["digest"])
                return True
    r = get(f"https://web.archive.org/web/{c['timestamp']}id_/{c['original']}")
    time.sleep(PAUSE)
    if r is not None and r.status_code == 200:
        with open(out, "wb") as f:
            f.write(r.content)
        open(out[:-5] + ".digest", "w").write(c["digest"])
        return True
    return False


QUARTER_MONTHS = ("01", "04", "07", "10")


def quarterly(caps):
    """Keep one capture per quarter (January, April, July, October)."""
    return [c for c in caps if c["timestamp"][4:6] in QUARTER_MONTHS]


def index_for(row):
    pid, url = row["page_id"], row["url"]
    d = os.path.join(CACHE, pid)
    os.makedirs(d, exist_ok=True)
    idx_path = os.path.join(d, "index.json")
    if os.path.exists(idx_path):
        return d, json.load(open(idx_path))
    caps = captures(url)
    time.sleep(PAUSE)
    if caps is None:
        print(f"{pid}: CDX failed", flush=True)
        return d, None
    json.dump(caps, open(idx_path, "w"))
    return d, caps


def main():
    """Phase 1 fetches the middle capture of every page and drops pages whose
    static HTML has fewer than 3 interactive elements (JS-only shells).
    Phase 2 fetches the remaining monthly captures for the pages that pass."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from extract import extract
    rows = list(csv.DictReader(open(os.path.join(ROOT, "pages.csv"))))
    if len(sys.argv) > 1:
        rows = [r for r in rows if r["page_id"] in sys.argv[1:]]
    def phase1(row):
        d, caps = index_for(row)
        if not caps:
            print(f"{row['page_id']}: no captures", flush=True)
            return None
        caps = quarterly(caps)
        if len(caps) < 6:
            print(f"{row['page_id']}: only {len(caps)} quarterly captures", flush=True)
            return None
        probe = caps[len(caps) // 2]
        if not fetch_one(d, probe):
            print(f"{row['page_id']}: probe fetch failed", flush=True)
            return None
        n = len(extract(open(os.path.join(d, probe["timestamp"] + ".html"), "rb").read()))
        print(f"{row['page_id']}: {len(caps)} captures, probe has {n} interactive elements", flush=True)
        return (row["page_id"], d, caps) if n >= 3 else None

    with ThreadPoolExecutor(max_workers=4) as ex:
        keep = [k for k in ex.map(phase1, rows) if k]

    def phase2(item):
        pid, d, caps = item
        got = sum(fetch_one(d, c) for c in caps)
        print(f"{pid}: fetched {got}/{len(caps)}", flush=True)

    # 6 pages at a time. Each Wayback response takes 20 to 40 seconds tonight,
    # so this stays near 10 to 12 requests per minute in total.
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(phase2, keep))


if __name__ == "__main__":
    main()
