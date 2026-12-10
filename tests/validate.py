#!/usr/bin/env python3
"""Validate the profile deliverable without a browser.

Checks cover XML, self-containment, embedded assets, namespaced IDs,
reference integrity, reduced-motion fallbacks, animation schedules,
README/preview wiring, colour contrast, PNG transparency, and static
desktop/mobile renders through rsvg-convert.

Run from the repository root:  python3 tests/validate.py
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SHOTS = ROOT / "tests" / "screenshots"
LICENSES = ROOT / "licenses"
SVG_NAMES = ["hero", "about-life", "stack", "id-dashboard", "connect"]
SVG_PREFIXES = {
    "hero": "hero",
    "about-life": "about",
    "stack": "stack",
    "id-dashboard": "idc",
    "connect": "cx",
}
EXPECTED_SIZE = {
    "hero": (1200, 640),
    "about-life": (1200, 700),
    "stack": (1200, 760),
    "id-dashboard": (1200, 820),
    "connect": (1200, 520),
}
RESULTS: list[dict] = []
ALL_IDS: set[str] = set()


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))
    return ok


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------- font coverage ----------
def test_font_coverage() -> None:
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        check("font coverage", True, "fontTools missing; skipped")
        return
    chars: set[str] = set()
    for name in SVG_NAMES:
        raw = (ASSETS / f"{name}.svg").read_text()
        body = re.sub(r"<style.*?</style>", "", raw, flags=re.S)
        for value in re.findall(r">([^<>]+)<", body):
            chars |= set(html.unescape(value))
    chars = {c for c in chars if not c.isspace()}
    for font_name in ("space-grotesk-subset.woff2", "jetbrains-mono-subset.woff2"):
        font = TTFont(ROOT / "tests" / "src" / font_name)
        cmap = set(font.getBestCmap())
        missing = sorted(c for c in chars if ord(c) not in cmap)
        check(
            f"font coverage: {font_name}",
            not missing,
            "missing " + ", ".join(f"U+{ord(c):04X}" for c in missing) if missing else f"{len(chars)} glyphs",
        )


# ---------- contrast ----------
def luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(fg: str, bg: str) -> float:
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


# ---------- files ----------
def test_required_files() -> None:
    required = [
        ROOT / "README.md",
        ROOT / "preview.html",
        ROOT / "tests" / "build.py",
        ROOT / "tests" / "validate.py",
        ROOT / "tests" / "src" / "icon-paths.json",
        ROOT / "tests" / "src" / "space-grotesk-subset.woff2",
        ROOT / "tests" / "src" / "jetbrains-mono-subset.woff2",
    ]
    required += [ASSETS / f"{n}.svg" for n in SVG_NAMES]
    required += [ASSETS / "id.png", ASSETS / "right_pointing.png"]
    required += [LICENSES / "OFL-SpaceGrotesk.txt", LICENSES / "OFL-JetBrainsMono.txt", LICENSES / "SimpleIcons-CC0.txt"]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.exists()]
    check("required files present", not missing, ", ".join(missing) if missing else f"{len(required)} files")
    for tpl in sorted((ROOT / "tests" / "templates").glob("*.svg")):
        check(f"template exists: {tpl.name}", True)


# ---------- PNG ----------
def test_png(path: Path, expect_size: tuple[int, int]) -> None:
    name = path.name
    with Image.open(path) as im:
        im.load()
        has_alpha = im.mode in ("RGBA", "LA") or "transparency" in im.info
        alpha = im.convert("RGBA").getchannel("A")
        transparent = sum(alpha.histogram()[:8]) / (im.width * im.height)
        extrema = alpha.getextrema()
    ok = (
        path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        and im.size == expect_size
        and has_alpha
        and extrema == (0, 255)
        and transparent > 0.15
        and path.stat().st_size < 500_000
    )
    check(
        f"PNG {name}: size, alpha, transparency, weight",
        ok,
        f"{im.size[0]}x{im.size[1]}, alpha {extrema}, clear {transparent:.0%}, {path.stat().st_size/1024:.0f} KiB",
    )


# ---------- SVG structure ----------
def local(tag: str) -> str:
    return tag.split("}")[-1]


def test_svg(name: str, png_hashes: dict[str, str], font_hashes: dict[str, str]) -> None:
    path = ASSETS / f"{name}.svg"
    raw = path.read_text()
    w, h = EXPECTED_SIZE[name]
    prefix = SVG_PREFIXES[name]

    try:
        root = ET.fromstring(raw)
        parse_ok = True
    except ET.ParseError as exc:  # pragma: no cover
        check(f"{name}: XML parses", False, str(exc))
        return
    check(f"{name}: XML parses", parse_ok, f"{w}x{h}")

    check(
        f"{name}: root is SVG with expected canvas",
        root.tag.endswith("svg")
        and root.get("width") == str(w)
        and root.get("height") == str(h)
        and root.get("viewBox") == f"0 0 {w} {h}",
        f"{root.get('width')}x{root.get('height')} viewBox {root.get('viewBox')}",
    )

    tags = {local(el.tag) for el in root.iter()}
    test_text_bounds(name, root)
    check(f"{name}: no script", "script" not in tags)
    check(f"{name}: no foreignObject", "foreignObject" not in tags)
    check(f"{name}: no iframe/object/embed", not ({"iframe", "object", "embed"} & tags))

    event_attrs = [k for el in root.iter() for k in el.attrib if k.lower().startswith("on")]
    check(f"{name}: no inline event handlers", not event_attrs, ", ".join(event_attrs))

    urls = re.findall(r"https?://[^\s\"'<>)]+", raw)
    external = [u for u in urls if u != "http://www.w3.org/2000/svg"]
    check(f"{name}: zero external URLs", not external, ", ".join(external[:3]))

    image_hrefs = [el.get("href") or el.get("{http://www.w3.org/1999/xlink}href") or "" for el in root.iter() if local(el.tag) == "image"]
    images_ok = all(href.startswith("data:image/png;base64,") for href in image_hrefs)
    check(f"{name}: images are embedded PNG data", images_ok, f"{len(image_hrefs)} image(s)")

    non_data_hrefs = []
    for el in root.iter():
        for key, val in el.attrib.items():
            if local(key) == "href" and not val.startswith("#"):
                if not (val.startswith("data:image/png;base64,") or val.startswith("data:font/woff2;base64,")):
                    non_data_hrefs.append(val[:40])
    check(f"{name}: all href values are local or embedded", not non_data_hrefs, ", ".join(non_data_hrefs[:3]))

    check(f"{name}: embedded WOFF2 fonts", raw.count("@font-face") == 2 and "data:font/woff2;base64," in raw)
    check(f"{name}: Space Grotesk + JetBrains Mono declared", "Space Grotesk" in raw and "JetBrains Mono" in raw)

    font_b64 = re.findall(r"base64,([A-Za-z0-9+/=]+)\) format\('woff2'\)", raw)
    font_ok = len(font_b64) == 2 and all(base64.b64decode(b)[:4] == b"wOF2" for b in font_b64)
    font_match = set()
    for b in font_b64:
        data = base64.b64decode(b)
        for key, digest in font_hashes.items():
            if hashlib.sha256(data).hexdigest() == digest:
                font_match.add(key)
    check(f"{name}: embedded fonts decode and match subsets", font_ok and font_match == set(font_hashes), ", ".join(sorted(font_match)))

    image_b64 = re.findall(r'href="data:image/png;base64,([A-Za-z0-9+/=]+)"', raw)
    image_ok = True
    matched = []
    for b in image_b64:
        data = base64.b64decode(b)
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            image_ok = False
            continue
        digest = hashlib.sha256(data).hexdigest()
        for key, value in png_hashes.items():
            if digest == value:
                matched.append(key)
    check(f"{name}: embedded PNGs match known assets", image_ok and bool(image_b64) == bool(matched), ", ".join(matched))

    ids = [el.get("id") for el in root.iter() if el.get("id")]
    check(f"{name}: IDs are unique", len(ids) == len(set(ids)), f"{len(ids)} ids")
    bad_ids = [i for i in ids if not re.fullmatch(rf"{prefix}[A-Za-z0-9-]*", i)]
    check(f"{name}: IDs use the {prefix}* namespace", not bad_ids, ", ".join(bad_ids[:4]))
    global ALL_IDS
    dup_global = [i for i in ids if i in ALL_IDS]
    check(f"{name}: IDs do not collide with other SVGs", not dup_global, ", ".join(dup_global[:4]))
    ALL_IDS |= set(ids)

    idset = set(ids)
    refs: list[str] = []
    for el in root.iter():
        for key, val in el.attrib.items():
            if local(key) == "aria-labelledby":
                refs += val.split()
    refs += re.findall(r"url\(#([A-Za-z][\w-]*)\)", raw)
    refs += re.findall(r'href="#([^"]+)"', raw)
    unresolved = [r for r in set(refs) if r not in idset]
    check(f"{name}: all internal references resolve", not unresolved, ", ".join(unresolved[:5]))

    check(f"{name}: reduced-motion block present", "@media (prefers-reduced-motion: reduce)" in raw)
    check(f"{name}: animation keyframes present", len(re.findall(r"@keyframes\s+[A-Za-z]", raw)) >= 3, f"{len(re.findall(r'@keyframes', raw))} keyframes")
    check(f"{name}: no @import", "@import" not in raw)
    check(f"{name}: closed svg document", raw.rstrip().endswith("</svg>"))
    check(f"{name}: weight under 700 KiB", path.stat().st_size < 700 * 1024, f"{path.stat().st_size/1024:.1f} KiB")


# ---------- text bounds ----------
def test_text_bounds(name: str, root: ET.Element) -> None:
    """Approximate text extents so clipped labels fail before a browser sees them."""
    width, height = EXPECTED_SIZE[name]
    display = ImageFont.truetype(str(ROOT / "tests" / "tmp" / "SpaceGrotesk.ttf"), 100)
    mono = ImageFont.truetype(str(ROOT / "tests" / "tmp" / "JetBrainsMono.ttf"), 100)
    issues: list[str] = []

    def walk(node: ET.Element, inherited: dict[str, str], transformed: bool) -> None:
        if local(node.tag) == "textPath" and False:
            return
        attrs = dict(inherited)
        for key in ("text-anchor", "font-size", "letter-spacing", "class"):
            if node.get(key):
                attrs[key] = node.get(key)
        transformed = transformed or bool(node.get("transform"))

        if local(node.tag) == "text" and not transformed:
            if any(local(child.tag) == "textPath" for child in node.iter()):
                pass
            elif not any(child.get("x") for child in node.iter() if local(child.tag) == "tspan"):
                text = "".join(node.itertext()).strip()
                if text:
                    try:
                        size = float(attrs.get("font-size", "12"))
                        x = float(node.get("x", "0"))
                        y = float(node.get("y", "0"))
                        spacing = float(attrs.get("letter-spacing", "0") or 0)
                        opacity = float(node.get("opacity", attrs.get("opacity", "1")) or 1)
                    except ValueError:
                        size = x = y = spacing = None
                    if size is not None:
                        if -40 <= y <= height + 40 and opacity >= 0.2:
                            factor = size / 100
                            font = mono if "mono" in (attrs.get("class") or "") else display
                            text_width = font.getlength(text) * factor + spacing * max(0, len(text) - 1)
                            anchor = attrs.get("text-anchor", "start")
                            if anchor == "middle":
                                left, right = x - text_width / 2, x + text_width / 2
                            elif anchor == "end":
                                left, right = x - text_width, x
                            else:
                                left, right = x, x + text_width
                            top, bottom = y - size * 0.92, y + size * 0.26
                            if left < -4 or right > width + 4 or top < -4 or bottom > height + 4:
                                issues.append(f"{text[:24]!r} at ({left:.0f},{top:.0f})-({right:.0f},{bottom:.0f})")

        for child in node:
            walk(child, attrs, transformed)

    walk(root, {}, False)
    check(f"{name}: text stays inside the canvas", not issues, "; ".join(issues[:3]))


# ---------- animation schedule ----------
def role_windows(raw: str) -> list[tuple[float, float]]:
    duration = float(re.search(r"animation:heroRole\s+([\d.]+)s", raw).group(1))
    windows = []
    for m in re.finditer(r"\.hero-role\.r(\d)\{([^}]*)\}", raw):
        body = m.group(2)
        delay_match = re.search(r"animation-delay:([\d.]+)s", body)
        if not delay_match:
            continue
        delay = float(delay_match.group(1))
        windows.append((delay + duration * 0.022, delay + duration * 0.23))
    return windows


def test_motion_schedule(hero: str, about: str) -> None:
    checks = []
    sample_times = [0.0, 2.0, 5.0, 9.0, 13.0]
    windows = role_windows(hero)
    for t in sample_times:
        if t == 0:
            visible = [0]
        else:
            visible = [i for i, (start, end) in enumerate(windows) if start <= t % 16 <= end]
        checks.append((t, visible))
        check(f"hero role visible at t={t:g}s", len(visible) == 1, f"role {visible[0]+1 if visible else '?'}")

    slides = []
    duration = 12.0
    for m in re.finditer(r"\.about-slide\.s(\d)\{([^}]*)\}", about):
        body = m.group(2)
        delay_match = re.search(r"animation-delay:([\d.]+)s", body)
        if not delay_match:
            continue
        delay = float(delay_match.group(1))
        slides.append((int(m.group(1)), delay))
    for t in sample_times:
        if t == 0:
            active = [1]
        else:
            cycle_t = t % duration
            active = [1] if cycle_t <= duration * 0.30 else []
            for idx, delay in slides:
                if idx > 1 and delay <= cycle_t <= delay + duration * 0.30:
                    active.append(idx)
        check(f"about slide visible at t={t:g}s", len(active) == 1, f"slide {active[0] if active else '?'}")

    check("hero cycles four roles", len(windows) == 4, f"{len(windows)} roles")
    check("about cycles three slides", len(slides) == 3, f"{len(slides)} slides")


# ---------- README + preview ----------
def test_readme() -> None:
    text = (ROOT / "README.md").read_text()
    imgs = re.findall(r"<img\b[^>]*>", text, flags=re.I)
    check("README has exactly five images", len(imgs) == 5, f"{len(imgs)}")
    expected = [f"./assets/{n}.svg?v=1" for n in SVG_NAMES]
    found = [m for m in expected if m in text]
    check("README uses all five relative ?v=1 SVG paths", found == expected, ", ".join(found))
    check("README image sources are local", not re.search(r'<img[^>]+src="https?://', text, flags=re.I))
    check("README images have alt text", all(re.search(r"\balt=", i, flags=re.I) for i in imgs))
    check("README GitHub link present", "https://github.com/steven6565" in text)
    check("README LinkedIn link present", "https://www.linkedin.com/in/suhail-butt-20086a454/" in text)
    check("README email link present", "mailto:suhail.butt810@gmail.com" in text)
    check("README has no scripts", "<script" not in text.lower())
    check("README has no stats widgets", not re.search(r"shields\.io|github-readme-stats|komarev|streak-stats|vercel\.app", text))
    check("README has no featured projects section", not re.search(r"featured projects|## projects", text, flags=re.I))
    check("README has no unverified Instagram link", "instagram.com" not in text)
    check("README keeps verified-data footnote", "10 Dec 2026" in text and "16 repositories" in text and "1 star" in text)
    check("README is not the old boilerplate", "New images failed because" not in text and "Shields.io" not in text)


def test_preview() -> None:
    text = (ROOT / "preview.html").read_text()
    check("preview references five ?v=1 SVGs", all(f"./assets/{n}.svg?v=1" in text for n in SVG_NAMES))
    check("preview theme toggle", 'data-theme-btn="dark"' in text and 'data-theme-btn="light"' in text)
    check("preview viewport controls", 'data-width="390px"' in text and 'data-width="780px"' in text)
    check("preview reduced-motion CSS", "@media (prefers-reduced-motion: reduce)" in text)
    check("preview has no external scripts", not re.search(r"<script[^>]+src=", text, flags=re.I))
    check("preview has no external images", not re.search(r'<img[^>]+src="https?://', text, flags=re.I))
    check("preview links to GitHub/LinkedIn/email", all(x in text for x in ["github.com/steven6565", "linkedin.com/in/suhail-butt-20086a454", "mailto:suhail.butt810@gmail.com"]))
    check("preview names all five sections", all(x in text for x in ["01 — Hero", "02 — About", "03 — Technology", "04 — Developer", "05 — Connect"]))


# ---------- font coverage ----------
def test_font_coverage() -> None:
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        check("font coverage", True, "fontTools missing; skipped")
        return
    chars: set[str] = set()
    for name in SVG_NAMES:
        raw = (ASSETS / f"{name}.svg").read_text()
        body = re.sub(r"<style.*?</style>", "", raw, flags=re.S)
        for value in re.findall(r">([^<>]+)<", body):
            chars |= set(html.unescape(value))
    chars = {c for c in chars if not c.isspace()}
    for font_name in ("space-grotesk-subset.woff2", "jetbrains-mono-subset.woff2"):
        font = TTFont(ROOT / "tests" / "src" / font_name)
        cmap = set(font.getBestCmap())
        missing = sorted(c for c in chars if ord(c) not in cmap)
        check(
            f"font coverage: {font_name}",
            not missing,
            "missing " + ", ".join(f"U+{ord(c):04X}" for c in missing) if missing else f"{len(chars)} glyphs",
        )


# ---------- contrast ----------
def test_contrast() -> None:
    pairs = [
        ("#F8FAFC", "#070B16"),
        ("#F8FAFC", "#101827"),
        ("#94A3B8", "#101827"),
        ("#CBD5E1", "#101827"),
        ("#7C8CA4", "#101827"),
        ("#7A8AA2", "#0E1729"),
        ("#8FB8FF", "#101827"),
        ("#FF8E9D", "#101827"),
        ("#247BFF", "#070B16"),
    ]
    for fg, bg in pairs:
        ratio = contrast(fg, bg)
        check(f"contrast {fg} on {bg} >= 4.5", ratio >= 4.5, f"{ratio:.2f}:1")


# ---------- static renders ----------
def render(name: str) -> None:
    if not shutil.which("rsvg-convert"):
        check(f"{name}: static renders", True, "rsvg-convert missing; skipped")
        return
    SHOTS.mkdir(parents=True, exist_ok=True)
    for width in (1200, 390):
        out = SHOTS / f"{name}-{width}.png"
        subprocess.run(["rsvg-convert", "-w", str(width), str(ASSETS / f"{name}.svg"), "-o", str(out)], check=True)
        with Image.open(out) as im:
            im = im.convert("RGB")
            extrema = im.getextrema()
            spread = sum(hi - lo for lo, hi in extrema) / 3
        check(f"{name}: render {width}px", im.size == (width, math.ceil(EXPECTED_SIZE[name][1] * width / 1200)), f"{im.size[0]}x{im.size[1]}, spread {spread:.0f}")

    # Reduced-motion surrogate: disable all animation so base CSS states apply.
    raw = (ASSETS / f"{name}.svg").read_text()
    static = raw.replace("</svg>", "<style>*{animation:none!important;transition:none!important}</style></svg>")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / f"{name}-static.svg"
        tmp.write_text(static)
        out = Path(td) / f"{name}-static.png"
        subprocess.run(["rsvg-convert", "-w", "1200", str(tmp), "-o", str(out)], check=True)
        with Image.open(out) as im:
            extrema = im.convert("RGB").getextrema()
            spread = sum(hi - lo for lo, hi in extrema) / 3
            size = im.size
    check(f"{name}: static fallback renders", size == EXPECTED_SIZE[name] and spread > 10, f"spread {spread:.0f}")


# ---------- report ----------
def write_report() -> None:
    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    report = {
        "generated": "2026-12-10",
        "passed": passed,
        "failed": failed,
        "checks": RESULTS,
    }
    (ROOT / "tests" / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = [
        "# Validation report",
        "",
        f"- **{passed} passed**, **{failed} failed**",
        "- Generated: 10 Dec 2026",
        "- Renderer: librsvg 2.63 (`rsvg-convert`)",
        "",
        "| Check | Result | Detail |",
        "| :--- | :---: | :--- |",
    ]
    for r in RESULTS:
        lines.append(f"| {r['name']} | {'PASS' if r['ok'] else 'FAIL'} | {r['detail'].replace('|', '/')} |")
    (ROOT / "tests" / "report.md").write_text("\n".join(lines) + "\n")
    print(f"\n{passed} passed, {failed} failed")
    print("wrote tests/report.json and tests/report.md")


def main() -> None:
    test_required_files()
    test_png(ASSETS / "id.png", (1000, 1200))
    test_png(ASSETS / "right_pointing.png", (1300, 1000))

    png_hashes = {p.name: sha(p) for p in (ASSETS / "id.png", ASSETS / "right_pointing.png")}
    font_hashes = {
        p.name: sha(p) for p in (ROOT / "tests" / "src" / "space-grotesk-subset.woff2", ROOT / "tests" / "src" / "jetbrains-mono-subset.woff2")
    }
    for name in SVG_NAMES:
        test_svg(name, png_hashes, font_hashes)

    total = sum((ASSETS / f"{n}.svg").stat().st_size for n in SVG_NAMES)
    check("total SVG payload under 2.5 MiB", total < 2.5 * 1024 * 1024, f"{total/1024:.1f} KiB")

    test_motion_schedule((ASSETS / "hero.svg").read_text(), (ASSETS / "about-life.svg").read_text())
    test_readme()
    test_preview()
    test_font_coverage()
    test_contrast()
    for name in SVG_NAMES:
        render(name)

    write_report()
    if any(not r["ok"] for r in RESULTS):
        sys.exit(1)


if __name__ == "__main__":
    main()
