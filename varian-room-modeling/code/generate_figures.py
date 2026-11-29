#!/usr/bin/env python3
"""Generate one-panel Stage 1 figures from the frozen results sidecar.

Data graphics are simulation or verified-public-study summaries, never real
workshop evidence.  Every saved matplotlib figure is checked for artist overlap
before it is written.  The conceptual schematic carries no numerical claim.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = Path("/Users/vserver/code/tooearlytosay-work/public/images/methodology/varian-room-modeling")
sys.path.insert(0, "/Users/vserver/.claude/scripts")
from figure_overlap_check import check_overlaps  # noqa: E402

NAVY, CORAL, TEAL = "#264653", "#E76F51", "#2A9D8F"


def save_checked(fig: plt.Figure, name: str) -> None:
    problems = check_overlaps(fig, name)
    if problems:
        raise RuntimeError("Figure overlap check failed for " + name + ":\n" + "\n".join(problems))
    local = ROOT / "figures" / name
    local.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(local, dpi=180, facecolor="white")
    PUBLIC.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(local, PUBLIC / name)
    webp = local.with_suffix(".webp")
    with Image.open(local) as image:
        if image.size != (1476, 828):
            raise RuntimeError(f"Unexpected PNG dimensions for {name}: {image.size}")
        rgb = image.convert("RGB")
        for quality in (82, 76, 70, 64, 58, 52):
            rgb.save(webp, format="WEBP", quality=quality, method=6)
            if webp.stat().st_size <= 250 * 1024:
                break
        else:
            raise RuntimeError(f"WebP exceeds 250 KB for {name}: {webp.stat().st_size} bytes")
    shutil.copyfile(webp, PUBLIC / webp.name)
    plt.close(fig)


def decorate(ax: plt.Axes, heading: str) -> None:
    fig = ax.figure
    fig.text(0.02, 0.965, heading, ha="left", va="top", fontsize=14.5, weight="bold", color=NAVY)
    ax.tick_params(labelsize=11.5, colors=NAVY)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color(NAVY)
    ax.spines["bottom"].set_color(NAVY)
    ax.grid(axis="x", color="#D9E1E0", linewidth=0.8, zorder=0)


def schematic() -> None:
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    fig.text(0.03, 0.955, "Checking model assumptions with practitioners before estimation", ha="left", va="top", fontsize=14.5, weight="bold", color=NAVY)
    pad = 0.015
    w, h = 0.22, 0.17
    xs = (0.045, 0.390, 0.735)
    y_top, y_bot = 0.61, 0.16
    nodes = [
        (xs[0], y_top, "Desk toy\nmodel", NAVY, "#F8FAFC"),
        (xs[1], y_top, "Commit\nspecification", NAVY, "#F8FAFC"),
        (xs[2], y_top, "Explain to a\nnon-economist", NAVY, "#F8FAFC"),
        (xs[0], y_bot, "Field\nobservation", TEAL, "#F2F9F8"),
        (xs[1], y_bot, "Five structured\nchecks", CORAL, "#FFF6F3"),
        (xs[2], y_bot, "Revise\nspecification", TEAL, "#F2F9F8"),
    ]
    for x, y, label, edge_color, face_color in nodes:
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad={pad},rounding_size=0.022",
                linewidth=2.0,
                edgecolor=edge_color,
                facecolor=face_color,
                zorder=2,
            )
        )
        ax.text(
            x + w / 2,
            y + h / 2,
            label,
            ha="center",
            va="center",
            fontsize=11.5,
            weight="bold",
            color=NAVY,
            zorder=3,
        )
    # Connect horizontally at the exact vertical midpoint between outer padded box edges.
    for y_row, color in ((y_top + h / 2, NAVY), (y_bot + h / 2, TEAL)):
        for i in range(2):
            x_start = xs[i] + w + pad + 0.012
            x_end = xs[i + 1] - pad - 0.012
            ax.add_patch(
                FancyArrowPatch(
                    (x_start, y_row),
                    (x_end, y_row),
                    arrowstyle="->",
                    mutation_scale=16,
                    linewidth=2.2,
                    color=color,
                    zorder=4,
                )
            )
    ax.text(xs[0] - pad, y_top + h + pad + 0.035, "Simplified desk-first sequence", fontsize=12.5, color=NAVY, weight="bold")
    ax.text(xs[0] - pad, y_bot + h + pad + 0.035, "Pre-estimation practitioner sequence", fontsize=12.5, color=TEAL, weight="bold")
    save_checked(fig, "figure1_varian_inversion_schematic.png")


def likert_tokens(data: dict[str, object]) -> None:
    sim = data["primary_simulation"]
    approval = np.array(sim["top_two_box_approval_mean"], dtype=float) * 100
    tokens = np.array(sim["token_shares_mean"], dtype=float) * 100
    y = np.arange(5)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(left=0.21, right=0.97, bottom=0.17, top=0.79)
    decorate(ax, "Independent approval bunches; scarce tokens separate choices")
    ax.hlines(y, approval, tokens, color="#B9C6C5", linewidth=2.2, zorder=1)
    ax.scatter(approval, y, s=62, color=CORAL, zorder=3)
    ax.scatter(tokens, y, s=62, color=TEAL, zorder=3)
    ax.set_yticks(y, [f"Option {i}" for i in range(1, 6)])
    ax.invert_yaxis()
    ax.set_xlim(0, 105)
    ax.set_xticks(range(0, 101, 20), [f"{i}%" for i in range(0, 101, 20)])
    ax.set_xlabel("Approval (%) / budget share (%)", fontsize=12.5, color=NAVY)
    fig.text(0.23, 0.855, "Coral: approval, participants rating 4-5", fontsize=11.5, color=CORAL)
    fig.text(0.23, 0.815, "Teal: budget, share of 48 tokens", fontsize=11.5, color=TEAL)
    fig.text(0.74, 0.815, "Simulation: 2,000 rooms", fontsize=11.5, color=NAVY)
    save_checked(fig, "figure2_likert_vs_token_budget.png")


def regime_shifts(data: dict[str, object]) -> None:
    d = data["upstream"]["regime_shifts"]
    labels = ["Pooled\n2003-2023", "Pre-period\n2003-2019", "Emergency era\n2020-2023"]
    values = np.array([d["pooled"]["ols_coef"], d["pre_pandemic"]["ols_coef"], d["emergency_era"]["ols_coef"]], dtype=float)
    y = np.arange(3)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(left=0.28, right=0.97, bottom=0.17, top=0.79)
    decorate(ax, "Pooling regimes masks opposite slope directions")
    ax.axvline(0, color="#6B7B7C", linewidth=1.2, zorder=1)
    ax.hlines(y, 0, values, color="#B9C6C5", linewidth=2.2, zorder=1)
    ax.scatter(values, y, s=75, color=[NAVY, TEAL, CORAL], zorder=3)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(-0.31, 0.31)
    ax.set_xlabel("Spending-to-mortality slope", fontsize=12.5, color=NAVY)
    save_checked(fig, "figure3_regime_shifts.png")


def triage(data: dict[str, object]) -> None:
    d = data["upstream"]["fraud_triage"]["variance_decomposition_pct"]["all"]
    labels = ["Stage 1: intake", "Stage 2: triage", "Stage 3: adjudication"]
    values = np.array([d["stage1"], d["stage2"], d["stage3"]], dtype=float)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(left=0.28, right=0.97, bottom=0.17, top=0.79)
    decorate(ax, "The middle operational stage carries most cross-state variation")
    ax.barh(np.arange(3), values, color=[NAVY, CORAL, TEAL], height=0.56, zorder=2)
    ax.set_yticks(np.arange(3), labels)
    ax.invert_yaxis()
    ax.set_xlim(-5, 90)
    ax.set_xticks(range(0, 91, 15), [f"{i}%" for i in range(0, 91, 15)])
    ax.set_xlabel("Share of log variance (50-unit all-enforcement decomposition)", fontsize=12.5, color=NAVY)
    save_checked(fig, "figure4_triage_variance.png")


def selection(data: dict[str, object]) -> None:
    values = data["upstream"]["ai_complementarity"]["values"]
    x = np.array([values["population_interaction"], values["four_choice_interaction"]], dtype=float)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(left=0.28, right=0.97, bottom=0.17, top=0.79)
    decorate(ax, "Selection reverses interaction sign")
    ax.axvline(0, color="#6B7B7C", linewidth=1.2, zorder=1)
    ax.barh([0, 1], x, color=[CORAL, TEAL], height=0.56, zorder=2)
    ax.set_yticks([0, 1], ["Population\nmean", "Selected\nbundle buyers"])
    ax.invert_yaxis()
    ax.set_xlim(-7.3, 3.3)
    ax.set_xlabel("Interaction parameter", fontsize=12.5, color=NAVY)
    fig.text(0.28, 0.855, "2026 Q1, four-choice selected-buyer estimate", fontsize=11.5, color=NAVY)
    save_checked(fig, "figure5_selection_reversal.png")


def recall(data: dict[str, object]) -> None:
    values = data["upstream"]["concept_equivalence_audit"]["values"]
    groups = ["Literal terms", "Concept groups"]
    first = [values["literal_single_pass"], values["concept_single_pass"]]
    fourth = [values["literal_four_pass"], values["concept_four_pass"]]
    y = np.arange(2)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    fig.subplots_adjust(left=0.25, right=0.97, bottom=0.17, top=0.79)
    decorate(ax, "Scoring rule changes the apparent value of repeated passes")
    ax.barh(y - 0.16, np.array(first) * 100, height=0.28, color=NAVY, zorder=2)
    ax.barh(y + 0.16, np.array(fourth) * 100, height=0.28, color=TEAL, zorder=2)
    ax.set_yticks(y, groups)
    ax.invert_yaxis()
    ax.set_xlim(0, 105)
    ax.set_xticks(range(0, 101, 20), [f"{i}%" for i in range(0, 101, 20)])
    ax.set_xlabel("Two-family macro recall", fontsize=12.5, color=NAVY)
    fig.text(0.25, 0.855, "Deep slate: single full-packet pass", fontsize=11.5, color=NAVY)
    fig.text(0.25, 0.815, "Teal: four passes plus verification", fontsize=11.5, color=TEAL)
    save_checked(fig, "figure6_recall_scoring.png")


def main() -> int:
    data = json.loads((ROOT / "data/results.json").read_text())
    schematic()
    likert_tokens(data)
    regime_shifts(data)
    triage(data)
    selection(data)
    recall(data)
    print("Wrote six checked PNG/WebP pairs to local and public image directories.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
