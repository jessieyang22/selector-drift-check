# selector-drift-check

How fast do the hooks a website integration depends on go stale? This repo measures it on real public pages, using two years of Internet Archive (Wayback Machine) captures.

## Why this exists

[Pomerado](https://www.pomerado.ai) (YC Fall 2026, San Francisco) turns websites into deterministic APIs and MCP servers that AI agents can call, so agents can use legacy portals, consumer sites, and internal tools that have no official API ([YC page](https://www.ycombinator.com/companies/pomerado), [launch post](https://www.ycombinator.com/launches/WSd-pomerado-the-faster-cheaper-and-more-reliable-alternative-to-browser-use)). Their site says integrations are self healing, meaning a break caused by a site change gets detected and repaired.

That raises a sizing question anyone building on websites cares about. How often do real pages change the parts an integration touches, which locator styles hold up, and how many breaks could a simple fallback catch? This repo answers those with public data. It doesn't test or touch Pomerado's product.

## What it does

1. `pages.csv` lists 53 public pages of the kind agents get pointed at, like state business search, DMV and SEC pages, insurer and bank homepages, carrier tracking, and retail search.
2. `src/fetch.py` pulls one Wayback capture per quarter (January, April, July, October) from 2024-01 to 2025-10 through the public CDX API. Pages whose static HTML has fewer than 3 interactive elements (JavaScript-only shells) are dropped after one probe capture.
3. `src/extract.py` finds every visible input, select, textarea, button, and form in a capture and writes five locators for each one:
   - `id` like `#SearchTerm`
   - `name` like `input[name="SearchTerm"]`
   - `text` from button text, aria-label, placeholder, or `<label for>`
   - `css` as the tag plus its sorted class list
   - `xpath` as the absolute positional path
4. `src/analyze.py` checks whether each locator from one quarter still resolves to an interactive element 3, 6, and 12 months later, and writes `results/summary.json` and `results/by_page.csv`. Pages are weighted equally.

## Results

<!-- headline:start -->
- Pages analyzed: <!-- n:int:pages_analyzed -->34 of 53 listed, with <!-- n:int:captures_analyzed -->246 quarterly captures in total.
- Survival after 6 months by locator style: text <!-- n:pct:survival_by_strategy.6.text -->88.5%, css <!-- n:pct:survival_by_strategy.6.css -->80.4%, id <!-- n:pct:survival_by_strategy.6.id -->82.5%, name <!-- n:pct:survival_by_strategy.6.name -->88.0%, and positional xpath <!-- n:pct:survival_by_strategy.6.xpath -->67.0% (mean across pages).
- After 12 months: text <!-- n:pct:survival_by_strategy.12.text -->80.0% and positional xpath <!-- n:pct:survival_by_strategy.12.xpath -->53.0%
- Ids that look machine generated (GUIDs, framework counters, hash tails) survived 6 months <!-- n:pct:id_survival_6m_generated -->12.6% of the time across <!-- n:int:id_pairs_6m_generated -->285 id checks on <!-- n:int:pages_with_generated_ids -->6 pages. Readable ids survived <!-- n:pct:id_survival_6m_semantic -->86.8% across <!-- n:int:id_pairs_6m_semantic -->1636 checks.
- In an average quarter, a page had a <!-- n:pct:pages_with_any_break.3 -->39.9% chance of breaking at least one element's best locator within 3 months, and <!-- n:pct:pages_with_any_break.12 -->60.3% within 12 months.
- Legacy government search portals (<!-- n:int:by_category_6m_any_break.gov_legacy.pages -->4 pages, like Florida Sunbiz and FMCSA SAFER) had a <!-- n:pct:by_category_6m_any_break.gov_legacy.any_break -->0.0% chance of a break within 6 months. Health insurer and health agency pages (<!-- n:int:by_category_6m_any_break.health.pages -->8) had <!-- n:pct:by_category_6m_any_break.health.any_break -->67.5% and retail pages (<!-- n:int:by_category_6m_any_break.retail.pages -->6) had <!-- n:pct:by_category_6m_any_break.retail.any_break -->91.7% over the same 6 months.
- Of <!-- n:int:breaks_3m -->900 best-locator breaks at 3 months, <!-- n:pct:breaks_3m_fallback_recoverable -->67.0% could be caught by falling back to another non-positional locator on the same element (id, name, text, or css).
- Median months from a page's first capture to its first break: <!-- n:int:median_months_to_first_break -->3 (<!-- n:int:pages_never_broke -->9 pages never broke in the window)
<!-- headline:end -->

"Best locator" means the first one an element has in the order id, name, text, css, xpath. Per-page numbers are in `results/by_page.csv`, and the full output is in `results/summary.json`.

What this says for anyone keeping website integrations alive:
- Breaks are routine. A large share of pages changed an integration hook within a single quarter.
- Most breaks are shallow. The element is still there under another handle, so a ranked fallback chain plus a re-check catches the majority without a full rebuild.
- Positional paths and generated ids are the weak spots. Visible text and form field names last longest.
- Old government portals barely change, so the upkeep cost sits mostly in consumer, health, and bank pages.

## How to run

```
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install lxml requests pytest
.venv/bin/python src/fetch.py          # slow, Wayback is rate limited (about 10 requests a minute)
.venv/bin/python src/analyze.py        # writes results/ and data/locators/
.venv/bin/python src/render_readme.py  # refreshes the tagged numbers above
.venv/bin/python -m pytest -q          # unit tests plus the README-vs-results check
```

`data/locators/` holds the derived locator sets per capture, so `analyze.py` reruns without the raw HTML.

## Limits

- Static HTML only. Pages that render their forms in JavaScript were dropped, so single-page apps (many airlines, banks, and insurers) are underrepresented. Several finance and travel pages also failed at the Wayback CDX step on the night this ran and are listed under `dropped` in the summary.
- A Wayback capture is what the crawler saw, logged out and often from a bot user agent. A/B tests, geo variants, and cookie banners can show up as changes that a real user session wouldn't see.
- Quarterly sampling misses changes that appear and revert inside a quarter, so true break rates are likely higher.
- A locator "survives" if the same string still matches some interactive element. It doesn't check that it's the same element doing the same job.
- The generated-id test is a regex heuristic (see `GEN_PATTERNS` in `src/extract.py`), and one insurer page holds most of the generated ids.
- Raw archived HTML is not committed because it belongs to the sites. Only derived locator sets and aggregate results are in the repo.

## Data sources

- Internet Archive Wayback Machine CDX API and captures, https://web.archive.org (public, no login)
- Pomerado description from its public site and YC company page

MIT licensed.
