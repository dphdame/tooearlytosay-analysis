#!/usr/bin/env python3
"""Render frozen Stage 2 observations, without collection, scoring or estimation.

Run: python3 -B code/generate_figures.py. Source pointers and signed observations
are retained in figures/figure_data.json. Article bindings are produced by the
companion build_article.py; that builder reads the same frozen files.
"""
from pathlib import Path
from decimal import Decimal
import hashlib
import importlib.util
import json
import os
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SLUG = 'token-scaling-econometric-audit'
OUT = ROOT / 'figures'
CACHE = tempfile.TemporaryDirectory(prefix='token-scaling-mpl-')
os.environ['MPLCONFIGDIR'] = CACHE.name
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.ticker import PercentFormatter
from PIL import Image, ImageOps, ImageDraw

SOURCE_PATHS = ['data/results.json', 'data/stage2_literal_sensitivity.json',
                'data/stage2_scored_records.json', 'data/key_vault/answer_key.json',
                'data/key_vault/clean_baselines/dataset_provenance.json',
                'data/key_vault/mutation_allocation.json']
SOURCES = {p: json.loads((ROOT/p).read_text()) for p in SOURCE_PATHS}
HASHES = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCE_PATHS}
R = SOURCES['data/results.json']
SPEC = importlib.util.spec_from_file_location('figure_overlap_check',
    Path(__file__).resolve().parent/'figure_overlap_check.py')
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)
check_overlaps = CHECK.check_overlaps
BLUE, ORANGE, PURPLE, GREEN, GREY, INK = '#0072B2', '#B84C00', '#875692', '#22734C', '#626970', '#26343D'
plt.rcParams.update({
    'font.family': 'DejaVu Sans',
    'font.size': 12.5,
    'axes.titlesize': 14.5,
    'axes.titleweight': 'bold',
    'axes.labelsize': 12.5,
    'xtick.labelsize': 11.5,
    'ytick.labelsize': 11.5,
    'legend.fontsize': 11.5,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.edgecolor': '#8B9399',
    'text.color': INK,
    'axes.labelcolor': INK,
    'xtick.color': INK,
    'ytick.color': INK,
    'figure.facecolor': 'white',
    'savefig.facecolor': 'white',
})
SERIES, ALTS = [], {}
NAMES = {
    'A_cl': 'Claude · Single full-packet pass',
    'A_cx': 'Codex · Single full-packet pass',
    'mean_A': 'Two-family mean · Single full-packet pass',
    'B_cl': 'Claude · Four full passes + verification',
    'B_cx': 'Codex · Four full passes + verification',
    'mean_B': 'Two-family mean · Four full passes + verification',
    'C_cl': 'Claude · Four slices + verification',
    'C_cx': 'Codex · Four slices + verification',
    'mean_C': 'Two-family mean · Four slices + verification',
    'D_same': '2+2 slices · Same-family verification',
    'D_cross': '2+2 slices · Cross-family verification',
}
SHORT = {
    'A_cl': 'Claude · Single pass',
    'A_cx': 'Codex · Single pass',
    'mean_A': 'Mean · Single pass',
    'B_cl': 'Claude · 4 full + verifier',
    'B_cx': 'Codex · 4 full + verifier',
    'mean_B': 'Mean · 4 full + verifier',
    'C_cl': 'Claude · 4 slices + verifier',
    'C_cx': 'Codex · 4 slices + verifier',
    'mean_C': 'Mean · 4 slices + verifier',
    'D_same': '2+2 slices · Same-family',
    'D_cross': '2+2 slices · Cross-family',
}


def get(pointer, source='data/results.json'):
    value = SOURCES[source]
    for token in pointer.strip('/').split('/'):
        token = token.replace('~1', '/').replace('~0', '~')
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


def point(figure, label, pointer, source='data/results.json', unit='number'):
    value = get(pointer, source)
    SERIES.append(dict(figure=figure, label=label, value=value, signed_value=value,
                       source=source, pointer=pointer, unit=unit))
    return value


def display(value, unit='number'):
    if unit == 'percent':
        return format(value, '.6f')
    return format(Decimal(format(abs(value), '#.7g')), 'f')


def grid(ax):
    ax.grid(axis='x', color='#E4E7EA', linewidth=.7)
    ax.set_axisbelow(True)


def save(fig, name):
    problems = check_overlaps(fig, name)
    if problems:
        raise RuntimeError('\n'.join(problems))
    for ext in ('png', 'svg'):
        fig.savefig(OUT/f'{name}.{ext}', dpi=140)
    with Image.open(OUT/f'{name}.png') as im:
        im.convert('RGB').save(OUT/f'{name}.webp', quality=78, method=6)
    size = (OUT/f'{name}.webp').stat().st_size
    assert size < 200*1024, (name, size)
    print(f'{name}: overlap=0; WebP={size/1024:.1f} KB')
    plt.close(fig)


def figure0():
    name = 'figure0_audit_conceptual_map'
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis('off')

    def box(x, y, w, h, text, edge=INK, fill='#F8FAFC'):
        patch = FancyBboxPatch(
            (x, y), w, h,
            boxstyle='round,pad=0.3,rounding_size=1.2',
            linewidth=1.5, edgecolor=edge, facecolor=fill
        )
        ax.add_patch(patch)
        ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
                fontsize=9.4, color=INK, linespacing=1.32)

    def arrow(x0, y0, x1, y1, col=GREY):
        ax.plot([x0, x1], [y0, y1], color=col, lw=1.8, solid_capstyle='round')
        ax.plot([x1], [y1], marker='>', color=col, markersize=6.5)

    ax.text(2.0, 58.2, 'How Grading Rules and Context Windows Shape Audit Outcomes',
            fontsize=13.5, weight='bold', color=INK, ha='left', va='top')

    # Pathway 1: Grading
    ax.text(2.0, 52.8, '1. Grading Pathway: The Vocabulary Lottery',
            fontsize=10.8, weight='bold', color=PURPLE, ha='left', va='top')
    box(2.0, 32.5, 27.0, 16.0,
        'Same Audit Diagnosis\nPlain-English report:\n"script replaces main SST\nseries before regression"',
        edge=GREY, fill='#F4F6F8')
    box(35.0, 41.5, 62.5, 7.2,
        'Exact-Keyword Checklist (Phrasing Variation)\nRequires verbatim "RHS" / "source column" → 50.8% (1 pass) to 61.9% (4 passes)',
        edge=ORANGE, fill='#FFF8F3')
    box(35.0, 32.0, 62.5, 7.2,
        'Grouped-Term & Blind Semantic Scoring (Substance)\nAccepts synonym groups & blind review → 99.0% (1 pass) to 99.2% (4 passes)',
        edge=BLUE, fill='#F2F8FC')
    arrow(29.8, 43.0, 34.0, 45.0, ORANGE)
    arrow(29.8, 37.5, 34.0, 35.6, BLUE)

    # Pathway 2: Context Architecture
    ax.text(2.0, 27.2, '2. Architecture Pathway: Full Context vs. Split Workers + Verifier',
            fontsize=10.8, weight='bold', color=GREEN, ha='left', va='top')
    box(2.0, 3.0, 27.0, 19.5,
        '4-Piece Research Packet\nProse + Summary Table +\nRegression Table + Scripts\n(45 planted flaws / 18 packets)',
        edge=GREY, fill='#F4F6F8')
    box(35.0, 14.5, 62.5, 8.0,
        'Single Full-Context Pass (All 4 Files Together)\nCompares script directly against table & prose → 99.0% recall, low noise',
        edge=BLUE, fill='#F2F8FC')
    box(35.0, 2.8, 29.5, 9.5,
        '4 Split-Context Workers\n2 files per call → flags missing\ncontext (3.56 FAs, 10.83 nitpicks)',
        edge=ORANGE, fill='#FFF8F3')
    box(68.5, 2.8, 29.0, 9.5,
        'Full-Context Verifier\nRestores all 4 files → filters\n87.5% FAs & 97.4% nitpicks',
        edge=GREEN, fill='#F2FAF6')
    arrow(29.8, 17.5, 34.0, 18.5, BLUE)
    arrow(29.8, 8.5, 34.0, 7.5, ORANGE)
    arrow(65.2, 7.5, 67.6, 7.5, GREEN)

    save(fig, name)


def figure1():
    name = 'figure1_delivered_recall_by_architecture'
    arms = ['A_cl', 'A_cx', 'mean_A', 'B_cl', 'B_cx', 'mean_B', 'C_cl', 'C_cx', 'mean_C', 'D_same', 'D_cross']
    fig, ax = plt.subplots(figsize=(8.2, 5.2))
    fig.subplots_adjust(left=.28, right=.97, top=.80, bottom=.14)
    fig.suptitle('Delivered recall reaches the ceiling across all architectures',
                 x=.03, ha='left', y=.97, va='top', fontsize=14.5, weight='bold')
    fig.text(.03, .885, 'Mean share of planted flaws detected on the 15 flawed packets, with 95% confidence intervals.',
             va='top', fontsize=11.2, color=GREY)
    for i, a in enumerate(arms):
        p = f'/arm_summary/{a}/delivered_recall/macro'
        m = point(name, NAMES[a] + ' recall', p + '/mean', unit='percent')
        lo = point(name, NAMES[a] + ' lower confidence bound', p + '/ci95/0', unit='percent')
        hi = point(name, NAMES[a] + ' upper confidence bound', p + '/ci95/1', unit='percent')
        color = BLUE if a.endswith('cx') else ORANGE if a.endswith('cl') else PURPLE
        ax.errorbar(m, i, xerr=[[m - lo], [hi - m]], fmt='o', color=color, capsize=3, markersize=6.5)
    ax.set_yticks(range(len(arms)), [SHORT[a] for a in arms])
    ax.set_ylim(len(arms) - .4, -.7)
    ax.set_xlim(.865, 1.055)
    ax.set_xticks([.90, .95, 1.00, 1.05])
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.axvline(1, color=GREY, ls=':', lw=1)
    grid(ax)
    ax.set_xlabel('Mean share of planted flaws detected per packet')
    save(fig, name)


def figure2():
    name = 'figure2_scoring_rule_sensitivity'
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.22, right=.97, top=.71, bottom=.21)
    fig.suptitle('Exact-keyword scoring inflates four-pass recall gains',
                 x=.03, ha='left', y=.97, va='top', fontsize=14.5, weight='bold')
    fig.text(.03, .885, 'Two-family mean delivered recall on the 15 flawed packets under four grading rules.',
             va='top', fontsize=11.2, color=GREY)
    rules = [('', 'Concept groups'), ('semantic_key_match/', 'Semantic coding'),
             ('raw_text/', 'Raw text'), ('literal_all_terms/', 'Literal all-terms')]
    for j, (tail, lab) in enumerate(rules):
        for a, off, col, marker in [('mean_A', -.12, BLUE, 'o'), ('mean_B', .12, ORANGE, 's')]:
            val = point(name, lab + ' ' + ('single-pass recall' if a == 'mean_A' else 'four-pass recall'),
                        f'/arm_summary/{a}/delivered_recall/{tail}macro/mean', unit='percent')
            ax.plot(val, j + off, marker, color=col, markersize=8)
    ax.set_yticks(range(4), [v[1] for v in rules])
    ax.set_ylim(3.6, -.6)
    ax.set_xlim(.43, 1.04)
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    grid(ax)
    ax.legend(handles=[Line2D([], [], color=BLUE, marker='o', ls='', label='Single pass'),
                       Line2D([], [], color=ORANGE, marker='s', ls='', label='Four-pass union')],
              loc='lower left', bbox_to_anchor=(0, 1.02), ncol=2, frameon=False)
    ax.set_xlabel('Two-family mean delivered recall')
    d = point(name, 'Literal scaling contrast', '/literal_all_terms/mean_B_minus_mean_A/estimate_pp',
              'data/stage2_literal_sensitivity.json')
    p = point(name, 'Literal Holm probability', '/literal_all_terms/mean_B_minus_mean_A/holm_p',
              'data/stage2_literal_sensitivity.json')
    fig.text(.03, .02, f'Literal all-terms contrast: +{d:.2f} percentage points (Holm p = {p:.3f}).', fontsize=10.8, color=GREY)
    save(fig, name)


def figure3():
    name = 'figure3_false_alarms_discovery_vs_delivered'
    arms = ['A_cl', 'A_cx', 'B_cl', 'B_cx', 'C_cl', 'C_cx', 'D_same', 'D_cross']
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.28, right=.97, top=.71, bottom=.16)
    fig.suptitle('Full-context verification filters out split-context false alarms',
                 x=.03, ha='left', y=.97, va='top', fontsize=14.5, weight='bold')
    fig.text(.03, .885, 'Mean false alarms per packet across all 18 packets (discovery vs. delivered).',
             va='top', fontsize=11.2, color=GREY)
    metric = 'false_alarms_per_packet'
    for i, a in enumerate(arms):
        for stage, off, col, marker in [('discovery', -.12, ORANGE, 'o'), ('delivered', .12, BLUE, 's')]:
            val = point(name, NAMES[a] + ' false alarms ' + stage,
                        f'/arm_summary/{a}/{metric}/{stage}/all_18/mean')
            ax.plot(val, i + off, marker, color=col, markersize=7.5)
    ax.set_yticks(range(len(arms)), [SHORT[a] for a in arms])
    ax.set_ylim(len(arms) - .3, -.6)
    ax.set_xlim(-.12, 4.0)
    grid(ax)
    ax.set_xlabel('False alarms per packet')
    ax.legend(handles=[Line2D([], [], color=ORANGE, marker='o', ls='', label='Discovery'),
                       Line2D([], [], color=BLUE, marker='s', ls='', label='Delivered')],
              loc='lower left', bbox_to_anchor=(0, 1.02), ncol=2, frameon=False)
    save(fig, name)


def figure4():
    name = 'figure4_surface_nitpicks_discovery_vs_delivered'
    arms = ['A_cl', 'A_cx', 'B_cl', 'B_cx', 'C_cl', 'C_cx', 'D_same', 'D_cross']
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.28, right=.97, top=.71, bottom=.16)
    fig.suptitle('Full-context verification removes split-context surface nitpicks',
                 x=.03, ha='left', y=.97, va='top', fontsize=14.5, weight='bold')
    fig.text(.03, .885, 'Mean surface nitpicks per packet across all 18 packets (discovery vs. delivered).',
             va='top', fontsize=11.2, color=GREY)
    metric = 'surface_nitpicks_per_packet'
    for i, a in enumerate(arms):
        for stage, off, col, marker in [('discovery', -.12, ORANGE, 'o'), ('delivered', .12, BLUE, 's')]:
            val = point(name, NAMES[a] + ' surface nitpicks ' + stage,
                        f'/arm_summary/{a}/{metric}/{stage}/all_18/mean')
            ax.plot(val, i + off, marker, color=col, markersize=7.5)
    ax.set_yticks(range(len(arms)), [SHORT[a] for a in arms])
    ax.set_ylim(len(arms) - .3, -.6)
    ax.set_xlim(-.25, 12.0)
    grid(ax)
    ax.set_xlabel('Surface nitpicks per packet')
    ax.legend(handles=[Line2D([], [], color=ORANGE, marker='o', ls='', label='Discovery'),
                       Line2D([], [], color=BLUE, marker='s', ls='', label='Delivered')],
              loc='lower left', bbox_to_anchor=(0, 1.02), ncol=2, frameon=False)
    save(fig, name)


def figure5():
    name = 'figure5_net_tokens_and_cost_by_architecture'
    arms = ['A_cx', 'mean_A', 'C_cx', 'A_cl', 'B_cx', 'D_cross', 'D_same', 'B_cl', 'C_cl']
    fig, ax = plt.subplots(figsize=(8.2, 5.0))
    fig.subplots_adjust(left=.35, right=.97, top=.80, bottom=.15)
    fig.suptitle('Single full-packet passes use far fewer tokens than multi-call setups',
                 x=.03, ha='left', y=.97, va='top', fontsize=14.5, weight='bold')
    fig.text(.03, .885, 'Mean net tokens per packet across all 18 packets (unbilled list USD in parentheses).',
             va='top', fontsize=11.2, color=GREY)
    labels = []
    for i, a in enumerate(arms):
        p = f'/arm_summary/{a}/tokens_per_packet/with_verifier/mean'
        val = point(name, NAMES[a] + ' net tokens', p + '/net')
        usd = point(name, NAMES[a] + ' unbilled list USD', p + '/list_price_usd_unbilled')
        ax.barh(i, val, color=BLUE if a.endswith('cx') else ORANGE if a.endswith('cl') else PURPLE, height=.58)
        labels.append(f'{SHORT[a]} (${usd:.3f})')
    ax.set_yticks(range(len(arms)), labels)
    ax.set_ylim(len(arms) - .3, -.6)
    ax.set_xlim(0, 100000)
    ax.set_xticks([0, 25000, 50000, 75000, 100000], ['0', '25k', '50k', '75k', '100k'])
    grid(ax)
    ax.set_xlabel('Net tokens per packet (verifier included when present)')
    save(fig, name)


def figure6():
    name = 'figure6_net_audit_value_by_penalty'
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.12, right=.97, top=.66, bottom=.15)
    fig.suptitle('False alarms drive verified sliced net audit value',
                 x=.03, ha='left', y=.97, va='top', fontsize=14.5, weight='bold')
    fig.text(.03, .885, 'Verified sliced net audit value V = TP − w·FA per flawed packet across penalty weights w.',
             va='top', fontsize=11.2, color=GREY)
    weights = [float(w) for w in R['net_audit_value']['weights']]
    series = [
        ('C_cx', 'Codex · 4 slices', BLUE, 'o'),
        ('D_same', '2+2 · Same-family verifier', PURPLE, 's'),
        ('D_cross', '2+2 · Cross-family verifier', GREEN, '^'),
        ('mean_C', 'Mean · 4 slices', GREY, 'D'),
        ('C_cl', 'Claude · 4 slices', ORANGE, 'v'),
    ]
    for a, lab, col, marker in series:
        vals = [point(name, NAMES[a] + f' net value at weight {w:.2f}',
                      f'/net_audit_value/weights/{str(w)}/verified_arms/{a}/mean') for w in weights]
        ax.plot(weights, vals, color=col, marker=marker, ms=6.5, lw=1.8, label=lab)
    ax.set_xlim(-.04, 2.04)
    ax.set_xticks(weights)
    ax.set_ylim(1.72, 3.04)
    grid(ax)
    ax.set_xlabel('False-alarm penalty w (true-positive units)')
    ax.set_ylabel('V = TP − w × FA')
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.02), ncol=3, frameon=False, fontsize=10.2)
    save(fig, name)


def exports():
    ALTS['figure0_audit_conceptual_map'] = (
        'Conceptual map schematic showing the two audit mechanisms: the grading pathway '
        'comparing an exact-keyword checklist against grouped-term and blind semantic scoring '
        'on the same plain-English diagnosis, and the architecture pathway comparing a single '
        'full-context pass against split-context workers paired with a full-context verifier.'
    )
    introductions = {
        'figure1_delivered_recall_by_architecture': 'Horizontal dot-and-interval chart of delivered recall across the eleven audit architectures. Recall values are fractions, with 1.0 denoting 100%. ',
        'figure2_scoring_rule_sensitivity': 'Horizontal comparison chart of single-pass versus four-pass delivered recall across four scoring rules on the same audit reports. Recall values are fractions, with 1.0 denoting 100%. ',
        'figure3_false_alarms_discovery_vs_delivered': 'Horizontal dot chart of discovery and delivered false alarms per packet across eight audit architectures. ',
        'figure4_surface_nitpicks_discovery_vs_delivered': 'Horizontal dot chart of discovery and delivered surface nitpicks per packet across eight audit architectures. ',
        'figure5_net_tokens_and_cost_by_architecture': 'Horizontal bar chart of net tokens and unbilled list USD per packet across nine audit architectures. ',
        'figure6_net_audit_value_by_penalty': 'Line chart of verified sliced net audit value per flawed packet across false-alarm penalty weights. ',
    }
    for name, intro in introductions.items():
        ALTS[name] = intro + '; '.join(rec['label'] + ' ' + display(rec['value'], rec['unit']) for rec in SERIES if rec['figure'] == name) + '.'
    cost_context = []
    for a in ['mean_B', 'mean_C']:
        z = R['arm_summary'][a]['tokens_per_packet']['with_verifier']['mean']['net']
        cost_context.append(NAMES[a] + ' net token mean ' + format(z, '.5f'))
    ALTS['figure5_net_tokens_and_cost_by_architecture'] = (
        ALTS['figure5_net_tokens_and_cost_by_architecture'].rstrip('.')
        + '; additional resource context: ' + '; '.join(cost_context) + '.'
    )
    z = R['arm_summary']['B_cl']['visible_nitpick_share']['discovery']
    ALTS['figure4_surface_nitpicks_discovery_vs_delivered'] += f' Context: Claude full-pass nitpick token fraction {z:.6f}.'
    (OUT/'figure_alt.json').write_text(json.dumps(ALTS, indent=2) + '\n')
    article = []
    datafile = OUT/'figure_data.json'
    if datafile.exists():
        article = json.loads(datafile.read_text()).get('article', [])
    payload = dict(
        date='2026-11-01',
        text_sources=(json.loads(datafile.read_text()).get('text_sources', []) if datafile.exists() else []),
        sources=[dict(path=p, sha256=h) for p, h in HASHES.items()],
        series=SERIES,
        article=article,
    )
    datafile.write_text(json.dumps(payload, indent=2) + '\n')
    write_sidecar(payload)
    all_figs = ['figure0_audit_conceptual_map'] + list(introductions)
    thumbs = []
    for name in all_figs:
        with Image.open(OUT/f'{name}.png') as im:
            thumbs.append(ImageOps.contain(im.convert('RGB'), (480, 600)))
    sheet = Image.new('RGB', (sum(im.width for im in thumbs) + 20 * (len(thumbs) + 1), max(im.height for im in thumbs) + 55), '#EEF0F2')
    x = 20
    for i, im in enumerate(thumbs):
        sheet.paste(im, (x, 35))
        ImageDraw.Draw(sheet).text((x, 12), f'EXHIBIT {i}', fill=INK)
        x += im.width + 20
    sheet.save(OUT/'contact_sheet.png')
    (OUT/'README.md').write_text('''# Frozen audit exhibits

Date: 2026-11-01. Generate with `python3 -B code/generate_figures.py`.
Source observations: `data/results.json` and `data/stage2_literal_sensitivity.json`.
Article-only bindings also use `data/stage2_scored_records.json` and the key vault;
all source paths and SHA-256 fingerprints are in `figure_data.json`.

Render parameters: DejaVu Sans, 140 dpi PNG, Pillow WebP quality 78 / method 6,
SVG vector export. Each figure is a standalone single-panel chart or schematic with
width/height <= 1.80. The overlap checker runs before every figure save and refuses
any problem. WebP files must be below 200 KB. PNG, WebP and SVG copies go to the named
article and methodology image directories; SVG also goes beside the article HTML.
''')


def write_sidecar(payload):
    side = {'sources': payload['sources'], 'plotted': [], 'article': payload.get('article', [])}
    for i, rec in enumerate(payload['series']):
        side[f'plotted_{i:03d}'] = abs(rec['value'])
        side['plotted'].append(dict(label=rec['label'], value=abs(rec['value']), signed_value=rec['value'],
                                    source=rec['source'], pointer=rec['pointer']))
    for i, rec in enumerate(payload.get('article', [])):
        side[f'headline_{i:03d}'] = abs(rec['value'])
    (OUT/'sidecar_results.json').write_text(json.dumps(side, indent=2) + '\n')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    figure0()
    figure1()
    figure2()
    figure3()
    figure4()
    figure5()
    figure6()
    exports()
