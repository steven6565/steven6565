# Licenses and attribution

This profile is an original design. The following third-party assets are embedded in the self-contained SVGs.

| Asset | Source | License |
| :--- | :--- | :--- |
| Space Grotesk (subset) | [floriankarsten/space-grotesk](https://github.com/floriankarsten/space-grotesk) | SIL Open Font License 1.1 — `OFL-SpaceGrotesk.txt` |
| JetBrains Mono (subset) | [JetBrains/JetBrainsMono](https://github.com/JetBrains/JetBrainsMono) | SIL Open Font License 1.1 — `OFL-JetBrainsMono.txt` |
| Simple Icons paths | [simple-icons/simple-icons](https://github.com/simple-icons/simple-icons) | CC0 1.0 Universal — `SimpleIcons-CC0.txt` |
| Portrait source | Public GitHub avatar of `steven6565` | Used as the basis of a local duotone treatment |

The Space Grotesk and JetBrains Mono files in `tests/src/` are subsets containing the glyphs used by the artwork. The generated SVGs embed the subsets as WOFF2 data URIs so the profiles render without external font requests.

The portrait treatment in `assets/id.png` and `assets/right_pointing.png` is produced locally by `tests/src/make_assets.py`. It is not a generated photograph and no external image service is used.
