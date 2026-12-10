#!/usr/bin/env python3
"""Build the self-contained profile SVGs.

Templates live in tests/templates and contain three tokens:
  __FONTS__   - embedded OFL WOFF2 @font-face rules
  __ID_B64__  - base64 of assets/id.png
  __POINT_B64__ - base64 of assets/right_pointing.png
  {{ICON:name}} - Simple Icons path from tests/src/icon-paths.json
  {{BARCODE}} - deterministic decorative barcode for the ID card

Run from the repository root:  python3 tests/build.py
"""
from pathlib import Path
import base64
import json
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "tests" / "templates"
ASSETS = ROOT / "assets"
FONTS = ROOT / "tests" / "src"


def icons() -> dict:
    data = json.loads((FONTS / "icon-paths.json").read_text())
    return {k: v["d"] for k, v in data.items()}


def b64(path: Path) -> str:
    if not path.exists():
        sys.exit(f"missing asset: {path}")
    return base64.b64encode(path.read_bytes()).decode("ascii")


def font_css() -> str:
    display = b64(FONTS / "space-grotesk-subset.woff2")
    mono = b64(FONTS / "jetbrains-mono-subset.woff2")
    return (
        "@font-face{font-family:'Space Grotesk';font-style:normal;font-weight:300 700;"
        f"font-display:swap;src:url(data:font/woff2;base64,{display}) format('woff2')}}"
        "@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:100 800;"
        f"font-display:swap;src:url(data:font/woff2;base64,{mono}) format('woff2')}}"
    )


def barcode() -> str:
    """Deterministic decorative barcode for the ID card (not a statistic)."""
    import random

    rng = random.Random(6565)
    x = 440
    parts = []
    while x < 756:
        w = rng.choice([1.2, 1.8, 2.4, 3.2])
        if x + w > 760:
            break
        parts.append(f'<rect x="{x:.1f}" y="694" width="{w:.1f}" height="30" rx=".5" fill="#CBD5E1" opacity="{rng.choice([.55,.7,.85,1])}"/>')
        x += w + rng.choice([1.6, 2.2, 3.0, 4.0])
    return "".join(parts)


def main() -> None:
    fonts = font_css()
    id_b64 = b64(ASSETS / "id.png")
    point_b64 = b64(ASSETS / "right_pointing.png")
    icon_map = icons()
    bars = barcode()
    total = 0
    for tpl in sorted(TPL.glob("*.svg")):
        svg = tpl.read_text()
        svg = svg.replace("__FONTS__", fonts)
        svg = svg.replace("__ID_B64__", id_b64)
        svg = svg.replace("__POINT_B64__", point_b64)
        svg = svg.replace("{{BARCODE}}", bars)

        def icon_repl(match: re.Match) -> str:
            name = match.group(1)
            if name not in icon_map:
                sys.exit(f"unknown icon {name!r} in {tpl.name}")
            return f'<path d="{icon_map[name]}"/>'

        svg = re.sub(r"\{\{ICON:([a-z0-9]+)\}\}", icon_repl, svg)
        for token in ("__FONTS__", "__ID_B64__", "__POINT_B64__"):
            if token in svg:
                sys.exit(f"unreplaced token {token} in {tpl.name}")
        out = ASSETS / tpl.name
        out.write_text(svg)
        size = out.stat().st_size
        total += size
        print(f"{out.relative_to(ROOT)}  {size/1024:.1f} KiB")
    print(f"total SVG payload: {total/1024:.1f} KiB")


if __name__ == "__main__":
    main()
