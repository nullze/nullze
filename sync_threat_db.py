#!/usr/bin/env python3
"""Pull the Cylect threat database into README.md between markers.

Runs on a schedule in .github/workflows/threat-feed.yml. No API key, no
worker: it fetches the public server-rendered page and rewrites the block
between THREAT_DB:START and THREAT_DB:END. Pure markdown output, so the
README keeps rendering on github.com with zero infrastructure.
"""
import html
import os
import re
import sys
import urllib.request

URL = os.environ.get(
    "THREAT_DB_URL", "https://ai.cylect.io/threat-database?ip=&kind=all&page=0"
)
README = os.environ.get("README_PATH", "README.md")
START = "<!-- THREAT_DB:START -->"
END = "<!-- THREAT_DB:END -->"
MAX_ROWS = int(os.environ.get("THREAT_DB_ROWS", "25"))


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "nullze-readme-bot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def clean(fragment: str) -> str:
    """Strip tags, collapse whitespace, unescape entities."""
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse(page: str):
    """Return (stats, rows). Rows are (when, ip, region, evidence)."""
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) < 4:
            continue
        rows.append((clean(cells[0]), clean(cells[1]), clean(cells[2]), clean(cells[3])))

    # stats live in <dt>label</dt><dd>value</dd> pairs
    stats = {}
    for dt, dd in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page, re.S):
        key, val = clean(dt), clean(dd)
        if key and val:
            stats[key] = val
    return stats, rows


def render(stats, rows) -> str:
    stamp = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    out = [START]
    out.append("")
    out.append("### 🛰️ [PERIMETER_OBSERVATIONS] · LIVE")
    out.append("")
    out.append(
        "> Passive honeypot observations from [Cylect perimeter sensors]"
        "(https://ai.cylect.io/threat-database). Dated, source-qualified evidence. "
        "One observation per IP / canary / hour; not total traffic volume. "
        "Region describes a source network, not a person."
    )
    out.append("")
    if stats:
        bits = " · ".join(f"**{k}:** `{v}`" for k, v in stats.items())
        out.append(bits)
        out.append("")
    out.append("| Observed · UTC | Source IP | Region | Evidence / target |")
    out.append("| :--- | :--- | :--- | :--- |")
    shown = rows[:MAX_ROWS]
    for when, ip, region, evidence in shown:
        out.append(f"| `{when}` | `{ip}` | {region} | {evidence} |")
    if not shown:
        out.append("| `—` | `0.0.0.0` | `—` | `NO_OBSERVATIONS_IN_WINDOW` |")
    out.append("")
    out.append(
        f"_{len(rows)} of {len(rows)} recent observations shown · "
        f"refreshed {stamp:%Y-%m-%d %H:%M} UTC · "
        "[full ledger](https://ai.cylect.io/threat-database) · "
        "[ARTEX detection guide](https://ai.cylect.io/artex-detection)_"
    )
    out.append("")
    out.append(END)
    return "\n".join(out)


def main() -> int:
    try:
        page = fetch(URL)
    except Exception as exc:
        print(f"fetch failed: {exc}", file=sys.stderr)
        return 0  # keep the previous block, do not wipe the README

    stats, rows = parse(page)
    if not rows:
        print("no rows parsed; page layout may have changed", file=sys.stderr)
        return 0

    block = render(stats, rows)
    text = open(README, encoding="utf-8").read()
    if START not in text or END not in text:
        print(f"markers missing from {README}", file=sys.stderr)
        return 1

    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    new = before + block + after

    if new == text:
        print("no change")
        return 0
    open(README, "w", encoding="utf-8", newline="\n").write(new)
    print(f"updated {len(rows)} observations ({MAX_ROWS} rendered)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
