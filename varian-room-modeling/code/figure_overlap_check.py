#!/usr/bin/env python3
"""
figure_overlap_check.py — programmatic detector for the figure-overlap class the
numeric-provenance gate and eyeballing both miss (2026-07-05).

v2 (hardened after red-team, 2026-07-05). It renders a matplotlib Figure and, by
pixel bounding boxes, flags:
  - a LEGEND that overlaps a data line, bar, scatter/collection, another legend, or
    the axes title;
  - a TEXT annotation that overlaps a data line (segment-tested, so a reference line
    through a label is caught), a bar/patch, a scatter/collection, the legend, the
    title, or ANOTHER text annotation;
  - a TEXT annotation whose box falls (partly) OUTSIDE the axes — off-canvas.

Escape hatch: a text with an OPAQUE shield (bbox patch alpha >= 0.8) is exempt from
LINE overlaps only (a white box stays readable over a thin line) — NOT from bars,
collections, or other text. Text fully contained by a patch is only treated as an
intended label inside an axis-OFF diagram (schematics); on a data axes a label buried
in a tall bar is a FAILURE (the exact 2026-07-05 defect), so containment is not
exempted there.

Axis tick labels are out of scope. axhline/axvline are handled via each line's own
transform + segment densification, so they are checked at their true pixel location.

Usage in a generator (before saving each figure):
    from figure_overlap_check import check_overlaps
    problems = check_overlaps(fig, "fig-name")
    if problems: ...   # generator should exit nonzero
Returns a list of human-readable strings; empty list = clean.
"""
import numpy as np
from matplotlib.legend import Legend
from matplotlib.text import Text
from matplotlib.patches import FancyArrowPatch, FancyArrow, FancyBboxPatch


def _bbox(artist, rend):
    try:
        bb = artist.get_window_extent(renderer=rend)
        return bb if bb.width > 0 and bb.height > 0 else None
    except Exception:
        return None


def _has_shield(text):
    p = text.get_bbox_patch()
    if p is None:
        return False
    a = p.get_alpha()
    return a is None or a >= 0.8


def _densify(pts, n=40):
    """Interpolate n sub-points along each consecutive segment, so a long segment
    (a reference line spanning the axes) is tested along its length, not just at its
    two endpoints."""
    pts = np.asarray(pts, dtype=float)
    if len(pts) < 2:
        return pts
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        for k in range(n):
            out.append(a + (b - a) * (k / n))
    out.append(pts[-1])
    return np.asarray(out)


def _any_point_in(pts, bb):
    return any(bb.x0 <= px <= bb.x1 and bb.y0 <= py <= bb.y1 for px, py in pts)


def _contained(inner, outer, pad=1.0):
    """inner bbox fully inside outer bbox (pixels) -> intended label-in-box, not a collision."""
    return (outer.x0 - pad <= inner.x0 and inner.x1 <= outer.x1 + pad
            and outer.y0 - pad <= inner.y0 and inner.y1 <= outer.y1 + pad)


def _overlaps_padded(bb1, bb2, pad=3.0):
    """True if bb1 and bb2 overlap or come within `pad` pixels of each other."""
    return not (
        bb1.x1 + pad <= bb2.x0
        or bb2.x1 + pad <= bb1.x0
        or bb1.y1 + pad <= bb2.y0
        or bb2.y1 + pad <= bb1.y0
    )


def _arrow_pixels(p, rend):
    """Sample a FancyArrowPatch/FancyArrow connector as display-pixel points, so a CURVED arrow is
    tested along its real path (its axis-aligned window_extent is a coarse box whose concave interior
    is mostly empty). matplotlib returns the drawn arrow path in display coords after draw()."""
    try:
        verts = np.asarray(p.get_path().vertices, dtype=float)
        if len(verts) == 0:
            return np.empty((0, 2))
        # If the path is still in the patch's local space (rare), map it through its transform.
        bb = _bbox(p, rend)
        if bb is not None and (verts[:, 0].max() < bb.x0 - 5 or verts[:, 0].min() > bb.x1 + 5):
            verts = p.get_transform().transform(verts)
        return _densify(verts)
    except Exception:
        return np.empty((0, 2))


def _line_pixels(ln):
    xy = ln.get_xydata()
    if len(xy) == 0:
        return np.empty((0, 2))
    return _densify(ln.get_transform().transform(xy))


def _collection_pixels(col):
    """Pixel points for a PathCollection (scatter offsets) or LineCollection (segments)."""
    pts = []
    try:
        off = col.get_offsets()
        if off is not None and len(off):
            pts.extend(col.get_offset_transform().transform(off))
    except Exception:
        pass
    try:
        segs = col.get_segments()
        for s in segs:
            pts.extend(_densify(col.get_transform().transform(s)))
    except Exception:
        pass
    return np.asarray(pts) if pts else np.empty((0, 2))


def check_overlaps(fig, label=""):
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    figbb = fig.bbox
    problems = []

    def _outside_fig(bb, pad=2.0):
        return (
            bb.x0 < figbb.x0 + pad
            or bb.x1 > figbb.x1 - pad
            or bb.y0 < figbb.y0 + pad
            or bb.y1 > figbb.y1 - pad
        )

    # Collect figure-level texts (suptitle, subtitles, footnotes via fig.text) and figure-level legends
    fig_texts = []
    seen_ft = set()
    for ft in list(getattr(fig, "texts", [])) + [getattr(fig, "_suptitle", None)]:
        if isinstance(ft, Text) and ft.get_text().strip() and id(ft) not in seen_ft:
            seen_ft.add(id(ft))
            fig_texts.append(ft)
    fig_legends = [lg for lg in getattr(fig, "legends", []) if isinstance(lg, Legend)]

    # Check figure-level text vs figure-level text, figure-level legend, and figure canvas bounds
    ftag = f"[{label} fig]" if label else "[fig]"
    for i, ft1 in enumerate(fig_texts):
        bb1 = _bbox(ft1, rend)
        if bb1 is None:
            continue
        if _outside_fig(bb1):
            problems.append(f"{ftag} figure text '{ft1.get_text()[:35]}' extends outside the figure canvas")
        for ft2 in fig_texts[i + 1:]:
            bb2 = _bbox(ft2, rend)
            if bb2 and bb1.overlaps(bb2):
                problems.append(
                    f"{ftag} figure text '{ft1.get_text()[:30]}' overlaps figure text '{ft2.get_text()[:30]}'"
                )
        for flg in fig_legends:
            flb = _bbox(flg, rend)
            if flb and _overlaps_padded(bb1, flb, pad=3.0):
                problems.append(
                    f"{ftag} figure legend overlaps figure text '{ft1.get_text()[:30]}'"
                )
    for flg in fig_legends:
        flb = _bbox(flg, rend)
        if flb and _outside_fig(flb):
            problems.append(f"{ftag} figure legend extends outside the figure canvas")

    for ai, ax in enumerate(fig.axes):
        tag = f"[{label} ax{ai}]" if label else f"[ax{ai}]"
        schematic = not getattr(ax, "axison", True)   # axis-off = diagram; labels live in boxes
        axbb = _bbox(ax, rend)
        lines = ax.get_lines()
        # DATA bars only: a text's own bbox shield and annotation arrows also live in ax.patches
        # but are annotation chrome, not data — excluding them avoids flagging a label as overlapping
        # its own white box (2026-07-05).
        _shields = {id(t.get_bbox_patch()) for t in ax.texts if t.get_bbox_patch() is not None}
        _chrome = ("FancyBboxPatch", "FancyArrowPatch", "FancyArrow")
        bars = [p for p in ax.patches if id(p) not in _shields and type(p).__name__ not in _chrome]
        # schematic (axis-off) collision targets: arrows (path-sampled) and node boxes (edge-crossing),
        # so a caption crossing a connector or straddling a box edge is caught (2026-07-05 A8 fix).
        arrows = [p for p in ax.patches if isinstance(p, (FancyArrowPatch, FancyArrow))]
        boxes = [p for p in ax.patches if isinstance(p, FancyBboxPatch) and id(p) not in _shields]
        colls = list(ax.collections)
        legends = [c for c in ax.get_children() if isinstance(c, Legend)] + fig_legends
        # Matplotlib stores loc='left' in ax._left_title and loc='right' in ax._right_title!
        titles = [
            t for t in (ax.title, getattr(ax, "_left_title", None), getattr(ax, "_right_title", None))
            if isinstance(t, Text) and t.get_text().strip()
        ]
        texts = [t for t in ax.texts if t.get_text().strip()]

        def line_hit(bb):
            return any(_any_point_in(_line_pixels(ln), bb) for ln in lines)

        def coll_hit(bb):
            return any(_any_point_in(_collection_pixels(c), bb) for c in colls)

        def bar_hit(bb):
            for b in bars:
                bbb = _bbox(b, rend)
                if bbb and bb.overlaps(bbb):
                    return True
            return False

        # 0) axes titles vs figure canvas bounds, one another, and figure-level texts
        for ti, ttl in enumerate(titles):
            tbb = _bbox(ttl, rend)
            if tbb is None:
                continue
            if _outside_fig(tbb):
                problems.append(f"{tag} title '{ttl.get_text()[:35]}' extends outside the figure canvas")
            for ttl2 in titles[ti + 1:]:
                tbb2 = _bbox(ttl2, rend)
                if tbb2 and _overlaps_padded(tbb, tbb2, pad=2.0):
                    problems.append(f"{tag} title '{ttl.get_text()[:30]}' overlaps title '{ttl2.get_text()[:30]}'")
            for ft in fig_texts:
                ftbb = _bbox(ft, rend)
                if ftbb and _overlaps_padded(tbb, ftbb, pad=2.0):
                    problems.append(
                        f"{tag} title '{ttl.get_text()[:30]}' overlaps figure text '{ft.get_text()[:30]}'"
                    )

        # 1) legend over figure canvas bounds / data / another legend / any axes title / any figure-level text
        for li, lg in enumerate(legends):
            lb = _bbox(lg, rend)
            if lb is None:
                continue
            if _outside_fig(lb):
                problems.append(f"{tag} legend extends outside the figure canvas")
            if not schematic and (line_hit(lb) or bar_hit(lb) or coll_hit(lb)):
                problems.append(f"{tag} legend overlaps data")
            for lg2 in legends[li + 1:]:
                lb2 = _bbox(lg2, rend)
                if lb2 and lb.overlaps(lb2):
                    problems.append(f"{tag} legend overlaps another legend")
            for ttl in titles:
                tbb = _bbox(ttl, rend)
                if tbb and _overlaps_padded(lb, tbb, pad=3.0):
                    problems.append(f"{tag} legend overlaps the title '{ttl.get_text()[:35]}'")
            for ft in fig_texts:
                ftbb = _bbox(ft, rend)
                if ftbb and _overlaps_padded(lb, ftbb, pad=3.0):
                    problems.append(f"{tag} legend overlaps figure text '{ft.get_text()[:35]}'")

        # 2) each text annotation
        for i, t in enumerate(texts):
            tb = _bbox(t, rend)
            if tb is None:
                continue
            shielded = _has_shield(t)
            # off-canvas (text partly outside its axes) — only on real (non-schematic) axes
            if not schematic and axbb is not None and (
                    tb.x0 < axbb.x0 - 1 or tb.x1 > axbb.x1 + 1 or tb.y0 < axbb.y0 - 1 or tb.y1 > axbb.y1 + 1):
                problems.append(f"{tag} text '{t.get_text()[:40]}' extends outside the axes")
            # text vs legend / title / figure text / other text (always, even schematic)
            for lg in legends:
                lb = _bbox(lg, rend)
                if lb and tb.overlaps(lb):
                    problems.append(f"{tag} text '{t.get_text()[:40]}' overlaps legend")
                    break
            for ttl in titles:
                tbb = _bbox(ttl, rend)
                if tbb and tb.overlaps(tbb):
                    problems.append(f"{tag} text '{t.get_text()[:40]}' overlaps the title '{ttl.get_text()[:35]}'")
            for ft in fig_texts:
                ftbb = _bbox(ft, rend)
                if ftbb and tb.overlaps(ftbb):
                    problems.append(f"{tag} text '{t.get_text()[:40]}' overlaps figure text '{ft.get_text()[:35]}'")
            for t2 in texts[i + 1:]:
                tb2 = _bbox(t2, rend)
                if tb2 and tb.overlaps(tb2):
                    problems.append(f"{tag} text '{t.get_text()[:30]}' overlaps text '{t2.get_text()[:30]}'")
                    break
            if schematic:
                if not shielded:
                    # (a) text crossing an arrow's connector path
                    for a in arrows:
                        if _any_point_in(_arrow_pixels(a, rend), tb):
                            problems.append(f"{tag} text '{t.get_text()[:40]}' crosses an arrow")
                            break
                    # (b) text straddling a node-box edge (intersects but not fully contained)
                    for b in boxes:
                        bb = _bbox(b, rend)
                        if bb and tb.overlaps(bb) and not _contained(tb, bb):
                            problems.append(f"{tag} text '{t.get_text()[:40]}' crosses a box edge")
                            break
                continue   # text-vs-text already handled above; label-in-box is intended
            # bars + collections: NOT exempt by shield (covering data hides it)
            if bar_hit(tb):
                problems.append(f"{tag} text '{t.get_text()[:40]}' overlaps a bar/patch")
            if coll_hit(tb):
                problems.append(f"{tag} text '{t.get_text()[:40]}' overlaps a scatter/collection")
            # lines: a shield makes text readable over a thin line, so exempt only lines
            if not shielded and line_hit(tb):
                problems.append(f"{tag} text '{t.get_text()[:40]}' overlaps a line")
    return problems
