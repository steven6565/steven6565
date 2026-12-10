# Build and validation

The five SVGs in `assets/` are generated from the templates in `tests/templates/`. Do not edit the generated SVG files by hand: change the template, then rebuild.

```bash
python3 tests/build.py      # inject fonts, icons, PNGs and barcode
python3 tests/validate.py   # run 170+ structural, motion, a11y and render checks
```

## What the build injects

| Token | Source |
| :--- | :--- |
| `__FONTS__` | `tests/src/space-grotesk-subset.woff2`, `tests/src/jetbrains-mono-subset.woff2` |
| `__ID_B64__` | `assets/id.png` |
| `__POINT_B64__` | `assets/right_pointing.png` |
| `{{ICON:name}}` | `tests/src/icon-paths.json` (Simple Icons, CC0 1.0) |
| `{{BARCODE}}` | deterministic decorative bars generated in `build.py` |

The generated SVGs are fully self-contained: no JavaScript, no `foreignObject`, no external requests, and only data-URI fonts and images.

## Validation coverage

- XML parsing, canvas size, closed documents, duplicate IDs, per-file ID namespaces and internal reference resolution.
- No `<script>`, `<foreignObject>`, `<iframe>`, inline handlers, `@import` or external URLs.
- Every embedded PNG and WOFF2 is decoded, signature-checked and hashed against its source file.
- PNG transparency: alpha extrema, clear-pixel ratio, dimensions and file weight.
- Reduced-motion block plus readable base states for hero roles, about slides, stack cards, the ID card and connect links.
- Deterministic motion schedule at 0, 2, 5, 9 and 13 seconds: exactly one hero role and one about slide are visible at each sample.
- README wiring: five local `?v=1` SVG paths, alt text, real GitHub/LinkedIn/email links, no widgets or unverified Instagram.
- Preview wiring: theme toggle, desktop/tablet/mobile stage, replay control and reduced-motion CSS.
- WCAG contrast for the palette pairs used for text.
- Static desktop (1200 px) and mobile (390 px) renders through `rsvg-convert`, plus an animation-disabled fallback render.

Artifacts are written to `tests/screenshots/`, `tests/report.json` and `tests/report.md`.

## Portrait provenance

`assets/id.png` and `assets/right_pointing.png` are a duotone, transparent treatment of the public GitHub avatar, composed locally by `tests/src/make_assets.py`. No generated face, invented photograph or external image service is used.
