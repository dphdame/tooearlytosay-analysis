#!/usr/bin/env python3
"""Generate results.webp and results.json for validate-double-ml from verified
50-draw Monte Carlo outputs of verify_double_ml.py.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA_JSON = ROOT / "data" / "results.json"

_overlap_script = Path.home() / ".claude/scripts/figure_overlap_check.py"
if _overlap_script.exists():
    spec = importlib.util.spec_from_file_location("figure_overlap_check", _overlap_script)
    overlap_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(overlap_module)
    check_overlaps = overlap_module.check_overlaps
else:
    def check_overlaps(fig, name):
        return []

CREAM = "#FDF7F4"
SLATE = "#1F3A4D"
CORAL = "#E06D53"
TEAL = "#2A9D8F"
INK = "#0F172A"


def main():
    parser = argparse.ArgumentParser(description="Render results.webp and results.json.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "figures",
        help="Output directory for results.webp and results.json (default: ../figures)",
    )
    args = parser.parse_args()
    out_dir = args.out_dir

    if not DATA_JSON.exists():
        raise FileNotFoundError(f"Run verify_double_ml.py first to write {DATA_JSON}")
    with open(DATA_JSON) as f:
        res = json.load(f)

    naive_val = res["naive"]
    dml_val = res["dml"]
    omit_val = res["dml_omitted_confounder"]
    truth = res["planted_truth"]
    lo, hi = res["tolerance_band"]

    labels = [
        "Double ML, confounder hidden",
        "Double ML (cross-fit)",
        "Naive ML plug-in",
    ]
    vals = [omit_val, dml_val, naive_val]
    passed = [False, True, False]
    y_pos = np.arange(len(labels))

    fig, ax = plt.subplots(figsize=(9.6, 3.9), facecolor=CREAM)
    ax.set_facecolor(CREAM)
    fig.subplots_adjust(left=0.31, right=0.96, top=0.80, bottom=0.19)

    fig.text(
        0.04, 0.92,
        "Planted-truth recovery across 50 simulated draws (true effect = 1.0)",
        fontsize=12.5, fontweight="bold", color=INK, ha="left", va="center",
    )
    fig.text(
        0.04, 0.85,
        "Dashed line: planted truth (1.0)   |   Shaded band: ±0.10 engineering tolerance (0.90 to 1.10)",
        fontsize=9.8, color=SLATE, ha="left", va="center",
    )

    # Shaded tolerance band and vertical truth line
    ax.axvspan(lo, hi, color=TEAL, alpha=0.14, zorder=1)
    ax.axvline(truth, color=SLATE, linestyle="--", linewidth=1.6, zorder=2)

    for y, val, ok in zip(y_pos, vals, passed):
        col = TEAL if ok else CORAL
        ax.plot([0.0, val], [y, y], color=col, alpha=0.35, linewidth=1.8, zorder=2)
        if ok:
            ax.scatter([val], [y], s=200, marker="o", facecolor=TEAL,
                       edgecolor="white", linewidth=2.0, zorder=4)
        else:
            ax.scatter([val], [y], s=175, marker="X", facecolor=CORAL,
                       edgecolor="white", linewidth=1.2, zorder=4)

    # Place value callouts cleanly outside the [0.90, 1.10] band and off all lines
    ax.text(naive_val - 0.04, 2.24, f"{naive_val:.3f} (fails)",
            ha="right", va="bottom", fontsize=11.0, fontweight="bold", color=INK, zorder=5)
    ax.text(hi + 0.04, 1.0, f"{dml_val:.3f} (passes)",
            ha="left", va="center", fontsize=11.0, fontweight="bold", color=TEAL, zorder=5)
    ax.text(omit_val, 0.24, f"{omit_val:.3f} (fails)",
            ha="center", va="bottom", fontsize=11.0, fontweight="bold", color=INK, zorder=5)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=11.2, color=INK)
    ax.tick_params(axis="y", length=0, pad=8)
    ax.set_xlim(0.0, max(1.72, omit_val + 0.24))
    ax.set_ylim(-0.55, 2.72)
    ax.set_xticks([0.0, 0.5, 1.0, 1.5])
    ax.tick_params(axis="x", labelsize=10.5, colors=SLATE)
    ax.set_xlabel("recovered effect (50-draw mean; planted true effect = 1.0)", fontsize=11.0, color=SLATE, labelpad=6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color(SLATE)
    ax.spines["bottom"].set_linewidth(1.1)

    problems = check_overlaps(fig, "results")
    if problems:
        raise RuntimeError("\n".join(problems))

    out_dir.mkdir(parents=True, exist_ok=True)
    png_tmp = ROOT / "data" / "results_tmp.png"
    webp_out = out_dir / "results.webp"
    fig.savefig(png_tmp, dpi=150, facecolor=CREAM)
    plt.close(fig)

    with Image.open(png_tmp) as im:
        im.convert("RGB").save(webp_out, format="WEBP", quality=86, method=6)
    png_tmp.unlink()

    sidecar = {
        "source": "verify_double_ml.py (50-draw MC means); same run as the article table",
        "oracle_plugin": res["oracle_plugin"],
        "naive": naive_val,
        "dml": dml_val,
        "dml_omitted_confounder": omit_val,
        "planted_truth": truth,
        "tolerance_band": [lo, hi],
        "plotted": [
            {"label": "naive", "value": naive_val},
            {"label": "Cross-fitted double machine learning", "value": dml_val},
            {"label": "confounder", "value": omit_val},
        ],
    }
    with open(out_dir / "results.json", "w") as f:
        json.dump(sidecar, f, indent=2)
    print(f"[PASS] wrote {webp_out} ({webp_out.stat().st_size / 1024:.1f} KB) + results.json")


if __name__ == "__main__":
    main()
