"""Fail if any headline number in README.md disagrees with results/summary.json.

Headline numbers live between <!-- headline:start --> and <!-- headline:end -->.
Each one is preceded by a hidden tag like <!-- n:pct:survival_by_strategy.6.xpath -->
and this test re-derives every tagged value from summary.json.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lookup(summary, path):
    cur = summary
    for part in path.split("."):
        cur = cur[part]
    return cur


def fmt(value, kind):
    if kind == "pct":
        return f"{value * 100:.1f}%"
    if kind == "int":
        return str(int(value))
    return str(value)


def test_readme_headline_numbers_match_results():
    summary = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    readme = open(os.path.join(ROOT, "README.md")).read()
    block = readme.split("<!-- headline:start -->")[1].split("<!-- headline:end -->")[0]
    tags = re.findall(r"<!-- n:([a-z]+):([\w.]+) -->([^<\s,)]+)", block)
    assert len(tags) >= 6, "expected tagged headline numbers in README"
    for kind, path, shown in tags:
        expected = fmt(lookup(summary, path), kind)
        assert shown == expected, f"README shows {shown} for {path}, results say {expected}"
