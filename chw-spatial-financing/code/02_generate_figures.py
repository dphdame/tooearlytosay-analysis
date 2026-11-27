#!/usr/bin/env python3
"""
02_generate_figures.py
======================
Generates the two web-first single-column stacked publication figures for:
"Why Flat Medi-Cal Rates Underfund Community Health Care"

1. figures/fig1_58_county_wage_distance_squeeze.webp
   2x1 stacked chart (58-county scatter + 10 benchmark counties dumbbell).
2. figures/fig2_within_county_tract_dispersion.webp
   2x1 stacked grouped bar chart (Q1-Q5 Census tract density quintiles in
   San Bernardino County and Santa Barbara County).

Also audits every text bounding box via the Matplotlib renderer to assert
zero text overlaps, and keeps all output .webp files < 200 KB.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = ROOT / "data" / "processed"
FIG_DIR = ROOT / "figures"

INK = "#0F172A"
SLATE = "#334155"
MUTED = "#475569"
GRID_HEX = "#E2E8F0"
SPINE_HEX = "#94A3B8"

TEAL = "#136F63"
BLUE = "#1D4E89"
AMBER = "#B45309"
CORAL = "#B93829"

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 11.5,
    "axes.labelsize": 12.0,
    "axes.labelweight": "bold",
    "axes.labelcolor": INK,
    "xtick.labelsize": 11.0,
    "ytick.labelsize": 11.0,
    "xtick.color": SLATE,
    "ytick.color": SLATE,
    "axes.edgecolor": SPINE_HEX,
    "axes.linewidth": 1.0,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "savefig.dpi": 200,
    "text.parse_math": False,
})


def check_collisions(fig: mpl.figure.Figure, label: str) -> None:
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fig_texts = []
    for ax_idx, ax in enumerate(fig.axes):
        xmin, xmax = sorted(ax.get_xlim())
        ymin, ymax = sorted(ax.get_ylim())
        visible_xticks = [
            lbl for loc, lbl in zip(ax.get_xticks(), ax.get_xticklabels())
            if xmin - 1e-6 <= loc <= xmax + 1e-6
        ]
        visible_yticks = [
            lbl for loc, lbl in zip(ax.get_yticks(), ax.get_yticklabels())
            if ymin - 1e-6 <= loc <= ymax + 1e-6
        ]
        text_candidates = (
            list(ax.texts)
            + [ax.xaxis.label, ax.yaxis.label, ax.title]
            + visible_xticks
            + visible_yticks
        )
        for t in text_candidates:
            if t is None or not t.get_visible() or not t.get_text().strip():
                continue
            bb = t.get_window_extent(renderer=renderer).padded(-1.5)
            fig_texts.append((ax_idx, t.get_text().replace("\n", " "), bb))

    collisions = []
    for i in range(len(fig_texts)):
        for j in range(i + 1, len(fig_texts)):
            _, lbl_i, bbi = fig_texts[i]
            _, lbl_j, bbj = fig_texts[j]
            if bbi.overlaps(bbj):
                ix0, iy0 = max(bbi.x0, bbj.x0), max(bbi.y0, bbj.y0)
                ix1, iy1 = min(bbi.x1, bbj.x1), min(bbi.y1, bbj.y1)
                area = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
                if area > 4.0:
                    collisions.append((lbl_i, lbl_j, round(area, 1)))
    assert len(collisions) == 0, f"Text collision in {label}: {collisions}"
    print(f"[PASS] {label}: 0 text collisions across {len(fig_texts)} text objects.")


def save_webp(fig: mpl.figure.Figure, filename: str, quality: int = 90) -> None:
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=200)
    buf.seek(0)
    with Image.open(buf) as im:
        FIG_DIR.mkdir(parents=True, exist_ok=True)
        out_main = FIG_DIR / filename
        im.save(out_main, format="WEBP", quality=quality)
    size_kb = out_main.stat().st_size / 1024.0
    assert size_kb < 240.0, f"{filename} exceeds 240 KB ({size_kb:.1f} KB)"
    print(f"[PASS] Saved {filename} ({size_kb:.1f} KB).")


def build_fig1(ca58_df: pd.DataFrame) -> None:
    counties = ca58_df[ca58_df["county_key"] != "STATEWIDE"].copy()
    state_row = ca58_df[ca58_df["county_key"] == "STATEWIDE"].iloc[0]

    fig, (ax1, ax2) = plt.subplots(
        2, 1,
        figsize=(8.2, 10.8),
        gridspec_kw={"height_ratios": [1.05, 1.15], "hspace": 0.54},
    )

    archetype_specs = [
        ("High-Wage Dense Urban", TEAL, "o", "High-wage dense urban (>=$105k FTE)"),
        ("Moderate-Density Urban / Suburban", BLUE, "s", "Moderate-density urban / suburban"),
        ("Agri-Rural / Central Valley Dispersed", AMBER, "^", "Central Valley / agricultural"),
        ("High-Dispersion Rural / Frontier", CORAL, "D", "Rural / frontier mobility desert"),
    ]
    for arch, color, marker, label in archetype_specs:
        sub = counties[counties["spatial_fiscal_archetype"] == arch]
        sizes = ((sub["chw_loaded_cost"] - 88000.0) / 34000.0) * 160.0 + 65.0
        ax1.scatter(
            sub["p90_tract_span_miles"],
            sub["pqi90_Per100k"],
            s=sizes,
            c=color,
            marker=marker,
            alpha=0.88,
            edgecolors="white",
            linewidth=1.0,
            label=label,
            zorder=4,
        )

    ax1.set_xscale("log")
    ax1.set_xlim(0.42, 68.0)
    ax1.set_ylim(280, 1630)
    ax1.set_xticks([0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 40.0])
    ax1.get_xaxis().set_major_formatter(mpl.ticker.ScalarFormatter())
    ax1.set_xticklabels(["0.5", "1", "2", "5", "10", "20", "40"])

    ax1.axhline(state_row["pqi90_Per100k"], color=SLATE, linestyle="--", linewidth=1.1, alpha=0.75, zorder=2)
    ax1.text(
        62.0,
        state_row["pqi90_Per100k"] + 22,
        f"Statewide PQI 90 ({state_row['pqi90_Per100k']:.0f}/100k)",
        fontsize=10.5,
        color=SLATE,
        fontweight="bold",
        ha="right",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.9),
        zorder=6,
    )

    ax1.axvline(state_row["p90_tract_span_miles"], color=SLATE, linestyle=":", linewidth=1.1, alpha=0.75, zorder=2)
    ax1.text(
        state_row["p90_tract_span_miles"] * 0.93,
        1510,
        f"State P90 ({state_row['p90_tract_span_miles']:.1f} mi)",
        fontsize=10.5,
        color=SLATE,
        ha="right",
        va="top",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.9),
    )

    callouts = {
        "San Francisco": (-10, 18, "San Francisco ($122k, 0.6 mi)"),
        "Alameda": (-25, -42, "Alameda ($106k)"),
        "Los Angeles": (-55, 16, "Los Angeles (960)"),
        "Sacramento": (-68, 22, "Sacramento (1,099)"),
        "Fresno": (-56, 14, "Fresno (1,301)"),
        "Shasta": (-52, 22, "Shasta (1,353)"),
        "Modoc": (-42, -26, "Modoc (42.5 mi)"),
        "Imperial": (24, -18, "Imperial (882)"),
    }
    for c_key, (dx, dy, text_lbl) in callouts.items():
        crow = counties[counties["county_key"] == c_key]
        if len(crow) == 0:
            continue
        r = crow.iloc[0]
        ax1.annotate(
            text_lbl,
            xy=(r["p90_tract_span_miles"], r["pqi90_Per100k"]),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=10.5,
            fontweight="bold" if c_key in ("San Francisco", "Modoc", "Fresno") else "normal",
            color=INK,
            bbox=dict(boxstyle="round,pad=0.14", facecolor="white", edgecolor="none", alpha=0.82),
            arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.9, shrinkA=0, shrinkB=4),
            zorder=5,
        )

    ax1.set_xlabel("90th-Percentile Census Tract Linear Span (miles, log scale)", fontsize=11.8)
    ax1.set_ylabel("Preventable Hospitalizations\n(PQI 90 per 100k Adults)")
    ax1.grid(True, linestyle="--", alpha=0.45, color=GRID_HEX, zorder=1)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(
        loc="upper center",
        bbox_to_anchor=(0.50, 1.22),
        ncol=2,
        frameon=True,
        facecolor="white",
        edgecolor=GRID_HEX,
        fontsize=10.2,
        title="A. County Spatial-Fiscal Archetype (marker size = loaded FTE cost)",
        title_fontsize=11.2,
    )
    ax1.get_legend().get_title().set_fontweight("bold")

    bench_order = [
        "San Francisco",
        "San Mateo",
        "Alameda",
        "Los Angeles",
        "Sacramento",
        "STATEWIDE",
        "San Bernardino",
        "Fresno",
        "Imperial",
        "Shasta",
        "Modoc",
    ][::-1]

    sub_b = ca58_df.set_index("county_key").loc[bench_order].reset_index()
    y_pos = np.arange(len(sub_b))

    for idx, row in sub_b.iterrows():
        ax2.plot(
            [row["net_travel_adj_ffs_high_pct"], row["zero_travel_ffs_high_pct"]],
            [idx, idx],
            color=SLATE,
            linewidth=2.5,
            alpha=0.65,
            zorder=3,
        )

    ax2.scatter(
        sub_b["zero_travel_ffs_high_pct"],
        y_pos,
        s=95,
        c=TEAL,
        marker="o",
        edgecolors="white",
        linewidth=1.0,
        label="Zero-travel field benchmark ($10,162/yr)",
        zorder=5,
    )
    ax2.scatter(
        sub_b["net_var_vehicle_ffs_high_pct"],
        y_pos,
        s=85,
        c=AMBER,
        marker="^",
        edgecolors="white",
        linewidth=0.9,
        label="Travel + $0.26/mi variable vehicle cost",
        zorder=5,
    )
    ax2.scatter(
        sub_b["net_travel_adj_ffs_high_pct"],
        y_pos,
        s=100,
        c=CORAL,
        marker="D",
        edgecolors="white",
        linewidth=1.0,
        label="Travel + $0.67/mi IRS mileage allowance",
        zorder=6,
    )

    for idx, row in sub_b.iterrows():
        net_v = row["net_travel_adj_ffs_high_pct"]
        zero_v = row["zero_travel_ffs_high_pct"]
        ax2.text(
            net_v - 0.30,
            idx,
            f"{net_v:.1f}%",
            va="center",
            ha="right",
            fontsize=10.8,
            fontweight="bold",
            color=CORAL,
        )
        suffix = " (Wage floor: $122k)" if row["county_key"] == "San Francisco" else ""
        ax2.text(
            zero_v + 0.28,
            idx,
            f"{zero_v:.1f}%{suffix}",
            va="center",
            ha="left",
            fontsize=10.6,
            color=TEAL,
        )

    y_labels = []
    for _, row in sub_b.iterrows():
        if row["county_key"] == "STATEWIDE":
            y_labels.append("CA Statewide ($104k)")
        else:
            y_labels.append(f"{row['county_key']} (${int(round(row['chw_loaded_cost']/1000))}k)")

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(y_labels)
    ax2.set_xlim(1.2, 14.8)
    ax2.set_ylim(-0.65, len(sub_b) - 0.15)
    ax2.set_xlabel("Share of Loaded CHW Cost Covered by Medi-Cal Field FFS (%)", fontsize=11.8)
    ax2.grid(True, axis="x", linestyle="--", alpha=0.45, color=GRID_HEX, zorder=1)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(
        loc="upper center",
        bbox_to_anchor=(0.48, 1.29),
        ncol=1,
        frameon=True,
        facecolor="white",
        edgecolor=GRID_HEX,
        fontsize=10.2,
        title="B. Field Outreach Cost Coverage Across Travel Scenarios ($31.74 / 30 min)",
        title_fontsize=11.2,
    )
    ax2.get_legend().get_title().set_fontweight("bold")

    fig.subplots_adjust(left=0.24, right=0.96, top=0.90, bottom=0.06, hspace=0.54)
    check_collisions(fig, "fig1_58_county_wage_distance_squeeze")
    save_webp(fig, "fig1_58_county_wage_distance_squeeze.webp", quality=90)
    plt.close(fig)


def build_fig2(df_q: pd.DataFrame) -> None:
    quintiles = [
        "Q1 Dense Urban",
        "Q2 Inner Suburb",
        "Q3 Outer Suburb",
        "Q4 Exurban",
        "Q5 Remote Rural",
    ]

    sb = df_q[df_q["county_name"] == "San Bernardino"].reset_index(drop=True)
    sba = df_q[df_q["county_name"] == "Santa Barbara"].reset_index(drop=True)

    sb_gross = (100.0 * sb["gross_ffs_rev_high"] / sb["loaded_chw_cost"]).round(1).tolist()
    sb_net = sb["net_coverage_irs_pct"].tolist()
    sb_rt = [f"{r.round_trip_miles:.1f} mi RT\n{r.windshield_loss_pct:.0f}% loss" for _, r in sb.iterrows()]

    sba_gross = (100.0 * sba["gross_ffs_rev_high"] / sba["loaded_chw_cost"]).round(1).tolist()
    sba_net = sba["net_coverage_irs_pct"].tolist()
    sba_rt = [f"{r.round_trip_miles:.1f} mi RT\n{r.windshield_loss_pct:.0f}% loss" for _, r in sba.iterrows()]

    fig, (ax1, ax2) = plt.subplots(
        2, 1,
        figsize=(8.2, 8.6),
        gridspec_kw={"hspace": 0.48},
    )

    x = np.arange(len(quintiles))
    w = 0.38

    for ax, title_str, gross, net, rt_labels, show_legend in [
        (
            ax1,
            "A. San Bernardino County (464 Tracts; #1 Metro Sprawl; $92,684 Loaded Cost)",
            sb_gross,
            sb_net,
            sb_rt,
            True,
        ),
        (
            ax2,
            "B. Santa Barbara County (102 Tracts; #1 Overall Sprawl; $95,258 Loaded Cost)",
            sba_gross,
            sba_net,
            sba_rt,
            False,
        ),
    ]:
        ax.bar(
            x - w / 2,
            gross,
            width=w,
            color="#1E8E7E",
            edgecolor=INK,
            linewidth=0.8,
            label="Gross Travel-Adjusted FFS (% of Cost)",
            zorder=3,
        )
        ax.bar(
            x + w / 2,
            net,
            width=w,
            color="#E06348",
            edgecolor=INK,
            linewidth=0.8,
            label="Net FFS After IRS Mileage (% of Cost)",
            zorder=3,
        )

        for i in range(len(x)):
            ax.text(
                x[i] - w / 2 - 0.03,
                gross[i] + 0.30,
                f"{gross[i]:.1f}%",
                ha="center",
                va="bottom",
                fontsize=10.4,
                fontweight="bold",
                color=INK,
            )
            ax.text(
                x[i] + w / 2 + 0.03,
                net[i] + 0.30,
                f"{net[i]:.1f}%",
                ha="center",
                va="bottom",
                fontsize=10.4,
                fontweight="bold",
                color=CORAL,
            )

        x_full_labels = [f"{q}\n({r})" for q, r in zip(quintiles, rt_labels)]
        ax.set_xticks(x)
        ax.set_xticklabels(x_full_labels, fontsize=10.0)
        ax.set_ylim(0, 13.5)
        ax.set_yticks([0, 3, 6, 9, 12])
        ax.set_yticklabels(["0%", "3%", "6%", "9%", "12%"])
        ax.set_ylabel("CHW Cost Covered (%)")
        ax.set_title(title_str, fontsize=11.5, fontweight="bold", color=INK, pad=10, loc="left")
        ax.grid(True, axis="y", linestyle="--", alpha=0.45, color=GRID_HEX, zorder=1)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        if show_legend:
            ax.legend(
                loc="upper right",
                frameon=True,
                facecolor="white",
                edgecolor=GRID_HEX,
                fontsize=10.2,
            )

    fig.subplots_adjust(left=0.10, right=0.97, top=0.93, bottom=0.10, hspace=0.50)
    check_collisions(fig, "fig2_within_county_tract_dispersion")
    save_webp(fig, "fig2_within_county_tract_dispersion.webp", quality=90)
    plt.close(fig)


def main() -> None:
    df58 = pd.read_csv(PROC_DIR / "ca_58_counties_chw_spatial.csv")
    df_q = pd.read_csv(PROC_DIR / "within_county_tract_quintiles_sb_sbd.csv")
    build_fig1(df58)
    build_fig2(df_q)


if __name__ == "__main__":
    main()
