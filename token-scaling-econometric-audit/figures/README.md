# Frozen audit exhibits

Date: 2026-11-01. Generate with `python3 -B code/generate_figures.py`.
Source observations: `data/results.json` and `data/stage2_literal_sensitivity.json`.
Article-only bindings also use `data/stage2_scored_records.json` and the key vault;
all source paths and SHA-256 fingerprints are in `figure_data.json`.

Render parameters: DejaVu Sans, 140 dpi PNG, Pillow WebP quality 78 / method 6,
SVG vector export. Each figure is a standalone single-panel chart or schematic with
width/height <= 1.80. The overlap checker runs before every figure save and refuses
any problem. WebP files must be below 200 KB. PNG, WebP and SVG copies go to the named
article and methodology image directories; SVG also goes beside the article HTML.
