"""Turn one HTML capture into the locators an integration would depend on.

For every interactive element (visible input, select, textarea, button, form,
and links styled as buttons) we emit up to five locator strings, one per
strategy:

  id        #login-button
  name      input[name="q"]
  text      button::text("search")   (button text, aria-label, placeholder, or <label for>)
  css       button.btn.primary       (tag plus sorted class list)
  xpath     /html/body/div[2]/form/input[1]   (absolute positional path)

A locator "survives" to a later capture if the same string is produced by an
interactive element in that capture.
"""
import re

from lxml import html as lhtml

INTERACTIVE = ("input", "select", "textarea", "button", "form")
SKIP_INPUT_TYPES = {"hidden"}
STRATEGIES = ("id", "name", "text", "css", "xpath")
PREFERENCE = ("id", "name", "text", "css", "xpath")

# ids/classes that look machine generated (framework counters, hashes, GUIDs)
GEN_PATTERNS = [
    re.compile(r"^:?r[0-9a-z]{1,4}:?$"),          # React useId  :r1:
    re.compile(r"^(ember|ext-gen|yui_|j_id|gwt-uid-)", re.I),
    re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", re.I),  # GUID
    re.compile(r"^(react-select|headlessui|radix|mui|downshift|mat-|cdk-)[-_a-z]*[-_]\d+", re.I),
    re.compile(r"(^|[-_])[a-z0-9]*\d[a-z0-9]*[a-z][a-z0-9]{4,}$", re.I),  # hash-like tails e.g. css-1x2y3z
    re.compile(r"\d{4,}"),                         # long digit runs
]


def looks_generated(token):
    if not token:
        return False
    return any(p.search(token) for p in GEN_PATTERNS)


def _norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()[:60]


def _interactive(doc):
    out = []
    for el in doc.iter():
        tag = el.tag if isinstance(el.tag, str) else ""
        tag = tag.lower()
        if tag in INTERACTIVE:
            if tag == "input" and (el.get("type") or "").lower() in SKIP_INPUT_TYPES:
                continue
            out.append(el)
        elif tag == "a" and (el.get("role") == "button"):
            out.append(el)
    return out


def element_locators(el, labels, tree):
    tag = el.tag.lower()
    loc = {}
    eid = (el.get("id") or "").strip()
    if eid:
        loc["id"] = "#" + eid
    nm = (el.get("name") or "").strip()
    if nm:
        loc["name"] = f'{tag}[name="{nm}"]'
    text = ""
    if tag in ("button", "a"):
        text = el.text_content()
    if not _norm(text) and tag == "input" and (el.get("type") or "").lower() in ("submit", "button"):
        text = el.get("value")
    if not _norm(text):
        text = el.get("aria-label") or el.get("placeholder") or (labels.get(eid) if eid else "") or ""
    if _norm(text):
        loc["text"] = f'{tag}::text("{_norm(text)}")'
    cls = sorted(set((el.get("class") or "").split()))
    if cls:
        loc["css"] = tag + "".join("." + c for c in cls)
    loc["xpath"] = tree.getpath(el)
    return loc


def extract(html_bytes):
    """Return list of locator dicts, one per interactive element."""
    try:
        doc = lhtml.fromstring(html_bytes)
    except Exception:
        return []
    tree = doc.getroottree()
    labels = {}
    for lab in doc.iter("label"):
        f = lab.get("for")
        if f:
            labels[f.strip()] = lab.text_content()
    els = _interactive(doc)
    return [element_locators(el, labels, tree) for el in els]


def best_locator(loc):
    for s in PREFERENCE:
        if s in loc:
            return s, loc[s]
    return None, None
