"""Refresh every tagged number in README.md from results/summary.json.

A tagged number looks like `<!-- n:pct:survival_by_strategy.6.xpath -->71.8%`.
The test in tests/test_readme_numbers.py checks the same tags independently.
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


def main():
    summary = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    path = os.path.join(ROOT, "README.md")
    text = open(path).read()

    def sub(m):
        kind, key = m.group(1), m.group(2)
        return f"<!-- n:{kind}:{key} -->{fmt(lookup(summary, key), kind)}"

    text = re.sub(r"<!-- n:([a-z]+):([\w.]+) -->[^<\s,)]*", sub, text)
    open(path, "w").write(text)


if __name__ == "__main__":
    main()
