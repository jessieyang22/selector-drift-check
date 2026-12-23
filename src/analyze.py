"""Measure how fast integration locators go stale on real public pages.

Reads raw captures from cache/ (not committed), writes derived locator sets to
data/locators/ and results to results/.
"""
import csv
import glob
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import STRATEGIES, best_locator, extract, looks_generated  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAGS = (3, 6, 12)
QUARTER_MONTHS = ("01", "04", "07", "10")
MIN_CAPTURES = 6  # of 8 possible quarters
MIN_ELEMENTS = 3
QUALITY_FRAC = 0.4


def month_index(ts):
    return int(ts[:4]) * 12 + int(ts[4:6]) - 1


def load_page(pid):
    """Return sorted list of (timestamp, [locator dicts]) after quality filter."""
    out_path = os.path.join(ROOT, "data", "locators", pid + ".json")
    files = sorted(glob.glob(os.path.join(ROOT, "cache", pid, "*.html")))
    if files:
        caps = []
        for f in files:
            ts = os.path.basename(f)[:-5]
            if ts[4:6] not in QUARTER_MONTHS:
                continue
            with open(f, "rb") as fh:
                caps.append((ts, extract(fh.read())))
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w") as fh:
            json.dump(caps, fh)
    elif os.path.exists(out_path):
        caps = [tuple(x) for x in json.load(open(out_path))]
    else:
        return [], 0, 0
    counts = [len(c[1]) for c in caps]
    if not counts:
        return [], 0, 0
    med = st.median(counts)
    kept = [c for c in caps if len(c[1]) >= max(1, QUALITY_FRAC * med)]
    # one capture per calendar month
    seen, uniq = set(), []
    for ts, locs in kept:
        m = month_index(ts)
        if m not in seen:
            seen.add(m)
            uniq.append((ts, locs))
    return uniq, len(caps) - len(kept), med


def sets_by_strategy(locs):
    return {s: {l[s] for l in locs if s in l} for s in STRATEGIES}


def pairs_at_lag(caps, k):
    idx = {month_index(ts): i for i, (ts, _) in enumerate(caps)}
    for i, (ts, _) in enumerate(caps):
        j = idx.get(month_index(ts) + k)
        if j is not None:
            yield i, j


def page_stats(caps):
    sets = [sets_by_strategy(l) for _, l in caps]
    res = {"captures": len(caps),
           "median_elements": st.median(len(l) for _, l in caps)}
    # coverage: share of elements carrying each strategy (first capture)
    first = caps[0][1]
    res["coverage"] = {s: sum(1 for l in first if s in l) / len(first) for s in STRATEGIES}
    surv = {}
    for k in LAGS:
        surv[k] = {}
        for s in STRATEGIES:
            vals = []
            for i, j in pairs_at_lag(caps, k):
                a = sets[i][s]
                if a:
                    vals.append(len(a & sets[j][s]) / len(a))
            surv[k][s] = st.mean(vals) if vals else None
    res["survival"] = surv
    # generated-looking vs semantic ids at 6 months
    g = {"generated": [], "semantic": []}
    for i, j in pairs_at_lag(caps, 6):
        for loc in sets[i]["id"]:
            key = "generated" if looks_generated(loc[1:]) else "semantic"
            g[key].append(loc in sets[j]["id"])
    res["id_split_6m"] = {k: (sum(v) / len(v) if v else None, len(v)) for k, v in g.items()}
    # workflow view: each element's best locator; break = any best locator gone
    brk = {}
    healed = {"broken": 0, "fallback_ok": 0}
    for k in LAGS:
        flags, shares = [], []
        for i, j in pairs_at_lag(caps, k):
            locs = caps[i][1]
            broken = 0
            for l in locs:
                s, v = best_locator(l)
                if v not in sets[j][s]:
                    broken += 1
                    if k == 3:
                        healed["broken"] += 1
                        if any(l[t] in sets[j][t] for t in STRATEGIES if t != s and t != "xpath" and t in l):
                            healed["fallback_ok"] += 1
            flags.append(broken > 0)
            shares.append(broken / len(locs))
        brk[k] = (st.mean(flags) if flags else None, st.mean(shares) if shares else None)
    res["break"] = brk
    res["healed_3m"] = healed
    # months from first capture until any first-capture best locator is gone
    base = [best_locator(l) for l in caps[0][1]]
    m0 = month_index(caps[0][0])
    first_break = None
    for t in range(1, len(caps)):
        if any(v not in sets[t][s] for s, v in base):
            first_break = month_index(caps[t][0]) - m0
            break
    res["first_break_months"] = first_break
    res["months_observed"] = month_index(caps[-1][0]) - m0
    return res


def mean_of(vals):
    vals = [v for v in vals if v is not None]
    return st.mean(vals) if vals else None


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "pages.csv"))))
    per_page, dropped = {}, {}
    for r in rows:
        caps, bad, raw_med = load_page(r["page_id"])
        if not caps and bad == 0 and raw_med == 0 and not os.path.isdir(os.path.join(ROOT, "cache", r["page_id"])):
            dropped[r["page_id"]] = "no captures"
            continue
        if raw_med < MIN_ELEMENTS:
            dropped[r["page_id"]] = "fewer than 3 interactive elements in static HTML"
            continue
        if len(caps) < MIN_CAPTURES:
            dropped[r["page_id"]] = f"only {len(caps)} usable quarterly captures"
            continue
        if st.median(len(l) for _, l in caps) < MIN_ELEMENTS:
            dropped[r["page_id"]] = "fewer than 3 interactive elements in static HTML"
            continue
        s = page_stats(caps)
        s["category"] = r["category"]
        s["low_quality_captures_dropped"] = bad
        per_page[r["page_id"]] = s

    pages = list(per_page.values())
    n = len(pages)
    summary = {"pages_listed": len(rows), "pages_analyzed": n,
               "captures_analyzed": sum(p["captures"] for p in pages),
               "window": "2024-01 to 2025-10, one Wayback capture per quarter (Jan, Apr, Jul, Oct)"}
    summary["survival_by_strategy"] = {
        str(k): {s: round(mean_of(p["survival"][k][s] for p in pages), 4) for s in STRATEGIES}
        for k in LAGS}
    summary["coverage_by_strategy"] = {s: round(mean_of(p["coverage"][s] for p in pages), 4)
                                       for s in STRATEGIES}
    for kind in ("generated", "semantic"):
        hits = sum(p["id_split_6m"][kind][0] * p["id_split_6m"][kind][1]
                   for p in pages if p["id_split_6m"][kind][0] is not None)
        tot = sum(p["id_split_6m"][kind][1] for p in pages)
        summary[f"id_survival_6m_{kind}"] = round(hits / tot, 4) if tot else None
        summary[f"id_pairs_6m_{kind}"] = tot
        summary[f"pages_with_{kind}_ids"] = sum(1 for p in pages if p["id_split_6m"][kind][1] > 0)
    summary["pages_with_any_break"] = {
        str(k): round(mean_of(p["break"][k][0] for p in pages), 4) for k in LAGS}
    summary["share_elements_broken"] = {
        str(k): round(mean_of(p["break"][k][1] for p in pages), 4) for k in LAGS}
    b = sum(p["healed_3m"]["broken"] for p in pages)
    f = sum(p["healed_3m"]["fallback_ok"] for p in pages)
    summary["breaks_3m"] = b
    summary["breaks_3m_fallback_recoverable"] = round(f / b, 4) if b else None
    fb = [p["first_break_months"] for p in pages if p["first_break_months"] is not None]
    summary["pages_never_broke"] = sum(1 for p in pages if p["first_break_months"] is None)
    summary["median_months_to_first_break"] = st.median(fb) if fb else None
    cats = sorted({p["category"] for p in pages})
    summary["by_category_6m_any_break"] = {
        c: {"pages": sum(1 for p in pages if p["category"] == c),
            "any_break": round(mean_of(p["break"][6][0] for p in pages if p["category"] == c), 4)}
        for c in cats}
    summary["dropped"] = dropped

    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    with open(os.path.join(ROOT, "results", "by_page.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["page_id", "category", "captures", "median_elements",
                    "id_surv_6m", "xpath_surv_6m", "any_break_3m", "share_broken_3m",
                    "first_break_months", "months_observed"])
        for pid, p in per_page.items():
            def r4(x):
                return "" if x is None else round(x, 4)
            w.writerow([pid, p["category"], p["captures"], p["median_elements"],
                        r4(p["survival"][6]["id"]), r4(p["survival"][6]["xpath"]),
                        r4(p["break"][3][0]), r4(p["break"][3][1]),
                        "" if p["first_break_months"] is None else p["first_break_months"],
                        p["months_observed"]])
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
