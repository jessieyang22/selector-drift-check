import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from extract import best_locator, extract, looks_generated  # noqa: E402
import analyze  # noqa: E402

V1 = b"""<html><body><form id="f"><label for="q">Entity name</label>
<input id="q" name="SearchTerm" class="box big"><input type="hidden" name="tok">
<button class="btn">Search Now</button></form></body></html>"""

# v2: wrapper div added (positional paths move), id renamed, button text kept
V2 = b"""<html><body><div><form id="f"><label for="q2">Entity name</label>
<input id="q2" name="SearchTerm" class="box big">
<button class="btn primary">Search Now</button></form></div></body></html>"""


def test_extract_skips_hidden_and_builds_locators():
    locs = extract(V1)
    assert len(locs) == 3  # form, input, button (hidden input skipped)
    inp = locs[1]
    assert inp["id"] == "#q"
    assert inp["name"] == 'input[name="SearchTerm"]'
    assert inp["text"] == 'input::text("entity name")'
    assert inp["css"] == "input.big.box"
    assert inp["xpath"] == "/html/body/form/input[1]"
    assert locs[2]["text"] == 'button::text("search now")'


def test_best_locator_order():
    assert best_locator({"xpath": "/a", "text": "t"}) == ("text", "t")
    assert best_locator({"id": "#a", "name": "n"}) == ("id", "#a")


def test_generated_id_heuristic():
    assert looks_generated(":r1:")
    assert looks_generated("ember1234")
    assert looks_generated("css-1x2y3z9")
    assert looks_generated("3f2b9c1e-1a2b-4c3d-8e9f-001122334455")
    assert not looks_generated("SearchTerm")
    assert not looks_generated("login-button")


def test_page_stats_on_synthetic_drift():
    a, b = extract(V1), extract(V2)
    caps = [("20240101000000", a), ("20240201000000", a), ("20240301000000", a),
            ("20240401000000", b), ("20240501000000", b)]
    s = analyze.page_stats(caps)
    # 3-month lag pairs: (Jan->Apr) and (Feb->May), both cross the change
    assert s["survival"][3]["xpath"] == 0.0
    assert s["survival"][3]["name"] == 1.0
    assert s["survival"][3]["id"] == 0.5  # #f kept, #q renamed
    assert s["break"][3][0] == 1.0
    assert s["first_break_months"] == 3
    # broken best locators at 3m: input (#q). Its name still resolves -> recoverable
    assert s["healed_3m"]["broken"] == 2
    assert s["healed_3m"]["fallback_ok"] == 2
