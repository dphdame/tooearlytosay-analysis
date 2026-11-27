#!/usr/bin/env python3
"""Render frozen Phase D exhibits as standalone single-panel figures plus a conceptual map.

Run: python3 -B code/generate_figures.py
Only numpy, matplotlib, Pillow and the standard library are required.
Every plotted observation is retained with source JSON pointers in figure_data.json.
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
OUT = ROOT / 'figures'
OUT.mkdir(exist_ok=True)
MPL_CACHE = tempfile.TemporaryDirectory(prefix='scale-complementarity-mpl-')
os.environ['MPLCONFIGDIR'] = MPL_CACHE.name
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import PercentFormatter
from PIL import Image, ImageOps, ImageDraw

SOURCES = {f: json.loads((ROOT / 'data' / f).read_text())
           for f in ('results.json', 'results_robustness.json')}
R = SOURCES['results.json']
ROB = SOURCES['results_robustness.json']
assert R['robustness_audit'] == ROB, 'Frozen embedded audit differs from standalone source'
spec = importlib.util.spec_from_file_location('figure_overlap_check',
    Path(__file__).resolve().parent / 'figure_overlap_check.py')
overlap_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlap_module)
check_overlaps = overlap_module.check_overlaps

BLUE, ORANGE, PURPLE, INK = '#0072B2', '#B84C00', '#875692', '#26343D'
TEAL = '#00796B'
GREY = '#626970'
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
    'savefig.facecolor': 'white',
    'figure.facecolor': 'white',
    'lines.linewidth': 2.2
})
SERIES, BOUND, ALTS = [], [], {}


def get(pointer, source='results.json'):
    value = SOURCES[source]
    for token in pointer.strip('/').split('/'):
        token = token.replace('~1', '/').replace('~0', '~')
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


def observe(fig, label_str, pointer, source='results.json', bind=True, **metadata):
    value = get(pointer, source)
    record = dict(figure=fig, label=label_str, value=value,
                  source='data/' + source, pointer=pointer, **metadata)
    SERIES.append(record)
    if bind:
        BOUND.append(record)
    return value


def display(value):
    if value == 0:
        return '0.000'
    return format(Decimal(format(value, '#.4g')), 'f')


def reader_label(text):
    for raw, readable in (
        ('original_reference', 'Original reference'),
        ('amended_reference', 'Amended reference'),
        ('amended_replication_1', 'Amended replication reference'),
        ('Eq17', 'Eq (17)'),
    ):
        text = text.replace(raw, readable)
    return text


def label(ax, x, y, text, color=INK, **kwargs):
    ax.text(x, y, text, color=color, va='center', fontsize=12, **kwargs)


def grid(ax):
    ax.grid(axis='y', color='#E4E7EA', linewidth=.7)
    ax.set_axisbelow(True)


def save(fig, name):
    problems = check_overlaps(fig, name)
    if problems:
        raise RuntimeError('\n'.join(problems))
    fig.savefig(OUT / (name + '.png'), dpi=140)
    fig.savefig(OUT / (name + '.svg'), bbox_inches='tight')
    with Image.open(OUT / (name + '.png')) as im:
        im.convert('RGB').save(OUT / (name + '.webp'), quality=78, method=6)
    size = (OUT / (name + '.webp')).stat().st_size
    assert size < 200 * 1024, f'{name}: {size} exceeds skill target'
    print(f'{name}: overlap=0; WebP={size / 1024:.1f} KB')
    plt.close(fig)


def figure0():
    f = 'figure0_crossover_conceptual_map'
    fig, ax = plt.subplots(figsize=(8.6, 4.9))
    fig.subplots_adjust(left=0.02, right=0.98, top=0.96, bottom=0.04)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis('off')

    ax.text(2, 53.0, 'Three Mechanisms in Subscription Bundle Demand', fontsize=14.5, weight='bold', color=INK, ha='left', va='center')
    ax.text(2, 49.2, 'Separating buyer selection in card-billing data from usage-scale crossover and rate-cap shocks', fontsize=11.0, color=GREY, ha='left', va='center')

    rows = [
        (35.0, BLUE, '#F0F7FB', '1. Buyer Selection (Card Data)',
         'Population Taste Spread\nNegative mean, wide spread',
         'Bundle Self-Selection\nUpper-tail buyers subscribe',
         'Selected Pair Buyers\nMajority gain net value'),
        (19.0, TEAL, '#EFF8F6', '2. Crossover Goods (Usage Scale)',
         'Light Usage Workload\nOverlapping tools substitute',
         'Usage Scale Threshold\nCross-marginal sign flips',
         'Heavy Usage Workload\nTask splitting complements'),
        (3.0, ORANGE, '#FDF4EE', '3. Capacity Shocks (Identification)',
         'Primary Cap Expansion\nHigher message limit',
         'Verification Workflow\nMore output raises pair use',
         'Rate-Limit Overflow\nFewer hits cut backup use'),
    ]

    for y0, border_col, fill_col, lane_title, b1, b2, b3 in rows:
        ax.text(2, y0 + 10.6, lane_title, fontsize=11.0, weight='bold', color=border_col, ha='left', va='center')
        boxes = [(1.5, b1), (35.5, b2), (69.5, b3)]
        for bx, btext in boxes:
            patch = FancyBboxPatch((bx, y0), 29, 8.6, boxstyle='round,pad=0.35,rounding_size=1.0',
                                   facecolor=fill_col, edgecolor=border_col, linewidth=1.4)
            ax.add_patch(patch)
            ax.text(bx + 14.5, y0 + 4.3, btext, fontsize=9.5, color=INK, ha='center', va='center', linespacing=1.25)
        for ax_x in (31.2, 65.2):
            ax.annotate('', xy=(ax_x + 3.6, y0 + 4.3), xytext=(ax_x, y0 + 4.3),
                        arrowprops=dict(arrowstyle='->', color=border_col, lw=1.8))

    save(fig, f)


def figure1():
    f = 'figure1_population_vs_selected_interaction'
    n = '/nber_table3_authentic'
    quarters = get(n + '/parameters/quarters')
    x = np.arange(len(quarters))
    mean, marginal, full, se = [], [], [], []
    for i, q in enumerate(quarters):
        mean.append(observe(f, q + ' population interaction', n + f'/parameters/Gamma/{i}/1'))
        marginal.append(observe(f, q + ' selected four-choice interaction',
            n + f'/quotable/quarters/{q}/interaction_given_both'))
        full.append(observe(f, q + ' selected eleven-choice interaction',
            n + f'/method_B/quarters/{q}/metrics/interaction_given_both'))
        se.append(observe(f, q + ' selected eleven-choice interaction MCSE',
            n + f'/method_B/quarters/{q}/mcse/interaction_given_both'))
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.13, right=.97, top=.76, bottom=.17)
    fig.suptitle('Anthropic × OpenAI: Population Mean vs. Selected Buyer Mean',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.axhline(0, color='#9AA1A7', linewidth=.9)
    ax.plot(x, mean, color=GREY, marker='s', linestyle='--', label='Population mean')
    ax.plot(x, marginal, color=BLUE, marker='o', label='Selected: four choices')
    ax.errorbar(x + .08, full, yerr=1.96 * np.array(se), fmt='^', color=ORANGE,
                capsize=3, markersize=6, linewidth=1.4, label='Selected: eleven choices (±1.96 MCSE)')
    ax.set_ylim(-8.8, 8.0)
    ax.set_xlim(-.4, 7.5)
    ax.set_xticks(x, quarters)
    ax.set_ylabel('Net interaction (utility units)')
    ax.set_xlabel('Quarter')
    ax.legend(loc='lower left', bbox_to_anchor=(-.10, 1.02), frameon=False, ncol=3, fontsize=10.2, columnspacing=1.2)
    grid(ax)
    save(fig, f)


def figure2():
    f = 'figure2_positive_interaction_share_by_pair'
    n = '/nber_table3_authentic'
    pairs = ['Anthropic_x_GoogleAI', 'Anthropic_x_OpenAI', 'OpenAI_x_xAI',
             'GoogleAI_x_OpenAI', 'GoogleAI_x_xAI', 'Anthropic_x_xAI']
    small, large, err = [], [], []
    for pair in pairs:
        name = pair.replace('_x_', ' × ')
        small.append(observe(f, name + ' four-choice positive share',
            n + f'/quotable/pairs_2026Q1/{pair}/positive_share_given_both'))
        large.append(observe(f, name + ' eleven-choice positive share',
            n + f'/method_B/pairs_2026Q1/{pair}/metrics/positive_share_given_both'))
        err.append(observe(f, name + ' eleven-choice positive share MCSE',
            n + f'/method_B/pairs_2026Q1/{pair}/mcse/positive_share_given_both'))
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.26, right=.97, top=.76, bottom=.17)
    y = np.arange(len(pairs))
    ax.plot(small, y - .12, 'o', color=BLUE, markersize=7.5, label='Four-choice comparison')
    ax.errorbar(large, y + .12, xerr=1.96 * np.array(err), fmt='^', color=ORANGE,
                capsize=3, markersize=7, linewidth=1.4, label='Eleven-choice market (±1.96 MCSE)')
    ax.set_yticks(y, [p.replace('_x_', ' × ') for p in pairs])
    ax.set_ylim(5.6, -.6)
    ax.set_xlim(-.04, 1.05)
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    fig.suptitle('Share of Pair Buyers with Positive Net Bundle Value (2026Q1)',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.set_xlabel('Share conditional on choosing that pair')
    ax.legend(loc='lower left', bbox_to_anchor=(-.30, 1.02), frameon=False, ncol=2, fontsize=10.5)
    ax.grid(axis='x', color='#E4E7EA', linewidth=.7)
    ax.set_axisbelow(True)
    save(fig, f)


def figure3_4_5():
    n = '/nber_table3_authentic'
    quarters = get(n + '/parameters/quarters')
    x = np.arange(len(quarters))
    pos, neg, bshare, cpe4, cpe11, se11 = [], [], [], [], [], []
    f3 = 'figure3_derivative_contributions_by_group'
    f4 = 'figure4_four_choice_bundle_share'
    f5 = 'figure5_cross_price_elasticity_trajectory'
    for q in quarters:
        pos.append(observe(f3, q + ' positive net interaction contribution',
            n + f'/quotable/quarters/{q}/positive_tail_derivative'))
        neg.append(observe(f3, q + ' nonpositive net interaction contribution',
            n + f'/quotable/quarters/{q}/negative_mass_derivative'))
        bshare.append(observe(f4, q + ' four-choice bundle share',
            n + f'/quotable/quarters/{q}/bundle_share'))
        cpe4.append(observe(f5, q + ' four-choice cross-price elasticity',
            n + f'/quotable/quarters/{q}/cross_price_elasticity'))
        if q in quarters[:2]:
            path = n + f'/method_B_high_precision/quarters/{q}'
            cpe11.append(observe(f5, q + ' eleven-choice cross-price elasticity', path + '/cross_price_elasticity'))
            se11.append(observe(f5, q + ' eleven-choice elasticity MCSE', path + '/mcse'))
        else:
            path = n + f'/method_B/quarters/{q}'
            cpe11.append(observe(f5, q + ' eleven-choice cross-price elasticity', path + '/metrics/cross_price_elasticity'))
            se11.append(observe(f5, q + ' eleven-choice elasticity MCSE', path + '/mcse/cross_price_elasticity'))

    # Figure 3: Derivative contributions
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.13, right=.97, top=.76, bottom=.17)
    ax.plot(x, np.array(pos) * 10000, color=BLUE, marker='o', label='Positive net interaction (Γ + γ > 0)')
    ax.plot(x, np.array(neg) * 10000, color=ORANGE, marker='s', linestyle='--', label='Nonpositive net interaction (Γ + γ ≤ 0)')
    ax.axhline(0, color='#9AA1A7', linewidth=.9)
    ax.set_ylim(-7.4, 3.2)
    ax.set_xlim(-.35, 7.45)
    ax.set_xticks(x, quarters)
    ax.set_ylabel('Utility derivative × 10,000')
    ax.set_xlabel('Quarter')
    fig.suptitle('Opposing Contributions to the Cross-Utility Derivative',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.legend(loc='lower left', bbox_to_anchor=(-.10, 1.02), frameon=False, ncol=2, fontsize=10.2, columnspacing=1.2)
    grid(ax)
    save(fig, f3)

    # Figure 4: Bundle share
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.14, right=.97, top=.82, bottom=.17)
    ax.plot(x, bshare, color=PURPLE, marker='D', label='Anthropic × OpenAI joint purchase share')
    ax.set_ylim(0, max(bshare) * 1.25)
    ax.set_xlim(-.35, 7.45)
    ax.set_xticks(x, quarters)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=2))
    ax.set_ylabel('Bundle purchase share')
    ax.set_xlabel('Quarter')
    fig.suptitle('Anthropic × OpenAI Bundle Share in the Four-Choice Model',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    grid(ax)
    save(fig, f4)

    # Figure 5: Cross-price elasticity
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.13, right=.97, top=.76, bottom=.17)
    ax.plot(x, cpe4, color=BLUE, marker='o', label='Four-choice comparison')
    ax.errorbar(x + .07, cpe11, yerr=1.96 * np.array(se11), fmt='^--', color=ORANGE,
                capsize=3, linewidth=1.6, label='Eleven-choice market (±1.96 MCSE)')
    ax.axhline(0, color=GREY, linewidth=1)
    ax.set_ylim(-.22, .56)
    ax.set_xlim(-.35, 7.45)
    ax.set_xticks(x, quarters)
    ax.set_ylabel('Cross-price elasticity (ε)')
    ax.set_xlabel('Quarter')
    fig.suptitle('Anthropic Adoption Elasticity with Respect to OpenAI Price',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.02), frameon=False, ncol=2)
    grid(ax)
    save(fig, f5)


def figure6_7_8():
    src = 'results_robustness.json'
    s = ROB['estimator_stability']
    refs = ROB['rule']['references']
    starts = list(ROB['rule']['starts'])
    f6 = 'figure6_quadrature_stability_paths'
    f7 = 'figure7_likelihood_profile_losses'
    f8 = 'figure8_capacity_shock_adoption_response'

    # Figure 6: Quadrature stability paths (single wide axes showing best-objective paths across Q13..Q81)
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.13, right=.97, top=.71, bottom=.17)
    q_grid = [13, 21, 31, 41, 61, 81]
    q_pos = {q: idx for idx, q in enumerate(q_grid)}
    ref_styles = {
        'original_reference': ('o', ':', 'No residual u'),
        'amended_reference': ('s', '-', 'Planted u (panel 1)'),
        'amended_replication_1': ('^', '--', 'Planted u (panel 2)'),
    }
    for ri, ref in enumerate(refs):
        rows = [(i, z) for i, z in enumerate(s['reference_walk']) if z['panel'] == ref]
        mk, lst, rlabel = ref_styles[ref]
        for mi, (model, color, mname) in enumerate([('encompassing', BLUE, 'Encompassing'), ('Eq17', ORANGE, 'Scale-blind (κ=0)')]):
            for si, start in enumerate(starts):
                for i, z in rows:
                    ptr = f'/estimator_stability/reference_walk/{i}/models/{model}/fits/{start}/parameters/sigma_gamma_hat'
                    observe(f6, f'{ref} Q{z["Q"]} {model} {start} independent SD', ptr, src, bind=False)
            best_x, best_y = [], []
            for i, z in rows:
                val = observe(f6, f'{ref} Q{z["Q"]} {model} best independent SD',
                    f'/estimator_stability/reference_walk/{i}/models/{model}/best/parameters/sigma_gamma_hat',
                    src, bind=(ri == 1 or z['Q'] in (rows[0][1]['Q'], rows[-1][1]['Q'])))
                best_x.append(q_pos[z['Q']] + (ri - 1) * 0.08 + (mi - 0.5) * 0.06)
                best_y.append(val)
            ax.plot(best_x, best_y, color=color, marker=mk, linestyle=lst, markersize=6.5,
                    label=f'{mname} · {rlabel}' if ri in (0, 1) else None)
    ax.set_xticks(range(len(q_grid)), [f'Q{q}' for q in q_grid])
    ax.set_xlim(-.4, len(q_grid) - .6)
    ax.set_ylim(-.15, 2.15)
    ax.set_ylabel('Fitted independent bundle SD')
    ax.set_xlabel('Quadrature nodes per dimension')
    fig.suptitle('Best-Fit Independent Bundle SD Across Quadrature Orders',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.02), frameon=False, ncol=2, fontsize=10.5)
    grid(ax)
    save(fig, f6)

    # Figure 7: Local likelihood profile losses (single wide axes)
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.13, right=.97, top=.71, bottom=.17)
    for ri, ref in enumerate(refs):
        for pi, p in enumerate(s['sigma_u_profiles']):
            if p['panel'] != ref:
                continue
            for model, color, mname in [('encompassing', BLUE, 'Encompassing'), ('Eq17', ORANGE, 'Scale-blind (κ=0)')]:
                records = p['models'][model]
                llmax = max(z['best']['parameters']['log_likelihood'] for z in records)
                refptr = f'/estimator_stability/sigma_u_profiles/{pi}/models/{model}'
                xs = [z['sigma_u'] for z in records]
                for si, start in enumerate(starts):
                    for gi, z in enumerate(records):
                        ll = observe(f7, f'{ref} Q{p["Q"]} {model} profile {start} grid {gi} log likelihood',
                            refptr + f'/{gi}/fits/{start}/parameters/log_likelihood', src, False)
                        loss = llmax - ll
                        SERIES.append(dict(figure=f7, label=f'{ref} Q{p["Q"]} {model} profile {start} loss at SD {xs[gi]}',
                            value=loss, source='data/' + src,
                            pointers=[refptr + f'/{gi}/fits/{start}/parameters/log_likelihood',
                                      refptr + f'/{int(np.argmax([a["best"]["parameters"]["log_likelihood"] for a in records]))}/best/parameters/log_likelihood'],
                            transform='max(best grid log likelihood within panel/model/order) minus start log likelihood',
                            sigma_u=xs[gi], sigma_u_pointer=refptr + f'/{gi}/sigma_u'))
                best = [llmax - z['best']['parameters']['log_likelihood'] for z in records]
                if ref == 'amended_reference':
                    ax.plot(xs, best, color=color, linestyle='--' if p['Q'] == 13 else '-',
                            marker='o' if p['Q'] == 13 else 's', markersize=6,
                            markerfacecolor='white' if p['Q'] == 13 else color,
                            label=f'{mname} (Q{p["Q"]})')
                for gi in (0, len(records) - 1):
                    rec = dict(figure=f7, label=f'{ref} Q{p["Q"]} {model} profile endpoint SD {xs[gi]} loss',
                        value=best[gi], source='data/' + src,
                        pointer=refptr + f'/{gi}/best/parameters/log_likelihood',
                        pointers=[refptr + f'/{gi}/best/parameters/log_likelihood',
                                  refptr + f'/{int(np.argmax([a["best"]["parameters"]["log_likelihood"] for a in records]))}/best/parameters/log_likelihood'],
                        transform='maximum best grid log likelihood within panel/model/order minus endpoint log likelihood')
                    SERIES.append(rec)
                    BOUND.append(rec)
    ax.set_xscale('symlog', linthresh=.25, linscale=.6)
    ax.set_xticks([0, .25, 1, 3, 6], ['0', '0.25', '1', '3', '6'])
    ax.set_xlim(-.03, 6.7)
    ax.set_yscale('symlog', linthresh=.1, linscale=.5)
    ax.set_ylim(-.025, 145)
    ax.set_yticks([0, .1, 1, 10, 100], ['0', '0.1', '1', '10', '100'])
    ax.set_ylabel('Within-order log-likelihood loss')
    ax.set_xlabel('Fixed independent bundle SD (σ_u)')
    fig.suptitle('Local Profile Log-Likelihood Loss Across Fixed Bundle SDs',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.02), frameon=False, ncol=2, fontsize=10.5)
    grid(ax)
    save(fig, f7)

    # Figure 8: Capacity shock adoption response (single wide axes)
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    fig.subplots_adjust(left=.13, right=.97, top=.76, bottom=.17)
    cap = '/monte_carlo_scale_complementarity/cap_shock_test/scenarios'
    scenarios = [
        ('A_verification', 'Pure verification', BLUE, 'o'),
        ('B_overflow', 'Pure overflow', ORANGE, 's'),
        ('mixed_A50_B50', 'Equal-weight mixture', PURPLE, 'D')
    ]
    for key, name, color, marker in scenarios:
        rows = get(cap + '/' + key + '/rows')
        xx, yy = [], []
        for i, z in enumerate(rows):
            xx.append(get(cap + f'/{key}/rows/{i}/cap_multiplier'))
            yy.append(observe(f8, name + f' adoption change at capacity {z["cap_multiplier"]}x',
                cap + f'/{key}/rows/{i}/delta_s_B_heavy_from_1x_integral'))
        ax.plot(xx, yy, color=color, marker=marker, markersize=7,
                linestyle='--' if key == 'B_overflow' else '-', label=name)
    ax.axhline(0, color=GREY, linewidth=.9)
    ax.set_xscale('log')
    ax.set_xticks(xx, [str(int(z)) + '×' for z in xx])
    ax.set_xlim(.9, 24)
    ax.set_ylim(-.28, .36)
    fig.suptitle('Top-Decile Second-Provider Adoption Response to Capacity Shocks',
                 x=.03, ha='left', y=.95, va='top', fontsize=13.5, weight='bold', color=INK)
    ax.set_ylabel('Adoption probability change from 1×')
    ax.set_xlabel('Primary-provider capacity multiplier')
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.02), frameon=False, ncol=3)
    grid(ax)
    save(fig, f8)


def exports():
    for record in SERIES:
        record['label'] = reader_label(record['label'])
    provenance = {f: hashlib.sha256((ROOT / 'data' / f).read_bytes()).hexdigest() for f in SOURCES}
    (OUT / 'figure_data.json').write_text(json.dumps(dict(
        sources=provenance, observations=SERIES,
        interval_convention='Displayed eleven-choice error bars are plus/minus 1.96 times integration-only MCSE, holding printed parameters fixed.',
        profile_convention='Each model/panel/order uses its own maximum best grid log likelihood as zero. All start fits retained.',
        path_convention='Best objective fits across quadrature orders.'), indent=2) + '\n')
    sidecar = {
        'sources': provenance,
        'scope': 'Published-parameter decompositions and controlled numerical illustration. The provenance gate compares magnitudes only, so signs are bound by the (negative) label and signed_value.',
        'not_bound_in_alt': 'Remaining start/profile series, derived losses and JSON pointers are retained in figures/figure_data.json in the analysis project.',
        'plotted': []
    }
    for i, z in enumerate(BOUND):
        point = {k: v for k, v in z.items() if k != 'figure'}
        point['signed_value'] = z['value']
        point['value'] = abs(z['value'])
        point['label'] = reader_label(z['label'])
        if z['value'] < 0:
            point['label'] += ' (negative) magnitude'
        sidecar[f'point_{i:03d}'] = point['value']
        sidecar['plotted'].append(point)
    descriptions = {
        'figure1_population_vs_selected_interaction': 'Among Anthropic × OpenAI buyers the mean net interaction is positive in every printed quarter although the population mean is negative.',
        'figure2_positive_interaction_share_by_pair': 'The share of buyers with a positive net interaction varies across provider pairs in 2026Q1.',
        'figure3_derivative_contributions_by_group': 'Positive and nonpositive net-interaction derivative contributions both grow in magnitude from 2024Q2 to 2026Q1.',
        'figure4_four_choice_bundle_share': 'The Anthropic × OpenAI bundle purchase share in the four-choice model rises from 2024Q2 to 2026Q1.',
        'figure5_cross_price_elasticity_trajectory': 'Four-choice and eleven-choice cross-price elasticities shift from negative to positive between 2024Q2 and 2026Q1.',
        'figure6_quadrature_stability_paths': 'Reference fit paths in the scale-dependent bundle simulation show how fitted independent bundle dispersion varies across quadrature orders.',
        'figure7_likelihood_profile_losses': 'Local profile log-likelihood losses across fixed independent bundle dispersion show flat near-zero curvature in the encompassing fit.',
        'figure8_capacity_shock_adoption_response': 'Capacity responses in the scale-dependent bundle simulation show opposite adoption changes across verification and overflow scenarios.',
    }
    for f in dict.fromkeys(z['figure'] for z in BOUND):
        ALTS[f] = descriptions[f] + ' ' + '; '.join(
            point['label'] + ' ' + display(point['value'])
            for z, point in zip(BOUND, sidecar['plotted']) if z['figure'] == f) + '.'
    ALTS['figure0_crossover_conceptual_map'] = (
        'Conceptual map schematic showing three distinct mechanisms in subscription bundle demand: '
        'first, buyer selection in card-billing data where upper-tail pair tastes yield positive average bundle value among actual pair buyers; '
        'second, crossover goods across usage scale where light workloads substitute and heavy workloads complement through task splitting and cross-model checking; '
        'and third, primary capacity expansion shocks that raise second-provider adoption under cross-family verification but lower it under rate-limit overflow.'
    )
    (OUT / 'figure_alt.json').write_text(json.dumps(ALTS, indent=2) + '\n')
    (OUT / 'sidecar_results.json').write_text(json.dumps(sidecar, indent=2) + '\n')
    assert json.loads((OUT / 'sidecar_results.json').read_text()) == sidecar, 'Frozen numeric provenance differs'
    names = ['figure0_crossover_conceptual_map'] + [f for f in descriptions]
    thumbs = []
    for name in names:
        with Image.open(OUT / (name + '.png')) as im:
            thumb = ImageOps.contain(im.convert('RGB'), (480, 1200))
            thumbs.append(thumb.copy())
    sheet = Image.new('RGB', (sum(im.width for im in thumbs) + 20 * (len(thumbs) + 1), max(im.height for im in thumbs) + 60), '#EEF0F2')
    x = 20
    for i, im in enumerate(thumbs):
        sheet.paste(im, (x, 40))
        ImageDraw.Draw(sheet).text((x, 15), f'EXHIBIT {i}', fill=INK)
        x += im.width + 20
    sheet.save(OUT / 'contact_sheet.png')
    print(f'Total BOUND points: {len(BOUND)}; contact_sheet.png updated.')


if __name__ == '__main__':
    figure0()
    figure1()
    figure2()
    figure3_4_5()
    figure6_7_8()
    exports()
