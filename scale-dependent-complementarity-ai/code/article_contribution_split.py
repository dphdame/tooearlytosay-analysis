#!/usr/bin/env python3
"""Accounting behind the article's per-adopter split of the four-choice elasticity.

Reads the locked results and estimates nothing. Run: python3 -B code/article_contribution_split.py
The counterfactual block re-integrates the four-choice model at printed parameters, moving
one input at a time; it is not written back to any results file.
"""
import json
from pathlib import Path

import numpy as np
from scipy.special import expit, roots_hermite, roots_legendre

ROOT = Path(__file__).resolve().parents[1]
quarters = json.loads((ROOT / 'data/results.json').read_text())['nber_table3_authentic']['quotable']['quarters']
ALPHA, PRICE_O = 0.222, 20

for q in ('2024Q2', '2026Q1'):
    r = quarters[q]
    scale = -ALPHA * PRICE_O / r['s_j']
    pos, neg = scale * r['positive_tail_derivative'], scale * r['negative_mass_derivative']
    print(f'{q}: positive {pos:+.3f}, nonpositive {neg:+.3f}, sum {pos + neg:+.3f}, s_A {r["s_j"]:.6f}')
    assert abs(pos + neg - r['cross_price_elasticity']) < 1e-9
print(f'Anthropic adoption ratio {quarters["2026Q1"]["s_j"] / quarters["2024Q2"]["s_j"]:.2f}')

SIGMA_O, SIGMA_A, RHO, SIGMA_GAMMA = 6.0, 5.54, 0.889, 5.08
x, w = roots_hermite(240)
x, w = x * np.sqrt(2), w / np.sqrt(np.pi)
common = np.sqrt((1 + RHO) / 2) * x[:, None]
difference = np.sqrt((1 - RHO) / 2) * x[None, :]
taste_O = SIGMA_O * (common + difference)
taste_A = SIGMA_A * (common - difference)
taste_weight = w[:, None] * w[None, :]
y, v = roots_legendre(12)


def four_choice(delta_O, delta_A, gamma):
    edges = np.unique(np.r_[np.arange(-10, 10.01, .5), -gamma / SIGMA_GAMMA])
    z = (edges[:-1, None] + edges[1:, None]) / 2 + np.diff(edges)[:, None] * y / 2
    shock_weight = (np.diff(edges)[:, None] * v / 2 * np.exp(-z * z / 2) / np.sqrt(2 * np.pi)).ravel()
    net = gamma + SIGMA_GAMMA * z.ravel()
    O, A = delta_O + taste_O, delta_A + taste_A
    log_h = np.logaddexp(0, np.logaddexp(O, A))
    only_O, only_A, neither = np.exp(O - log_h), np.exp(A - log_h), np.exp(-log_h)
    p = expit((O + A - log_h)[..., None] + net)
    derivative = neither[..., None] * p * (1 - p) - (only_O * only_A)[..., None] * (1 - p) ** 2
    adopt_A = p + only_A[..., None] * (1 - p)
    weight = taste_weight[..., None] * shock_weight
    keep = net > 0
    positive = float(np.sum(weight[..., keep] * derivative[..., keep]))
    total = float(np.sum(weight * derivative))
    share = float(np.sum(weight * adopt_A))
    return dict(elasticity=-ALPHA * PRICE_O * total / share, positive=positive, nonpositive=total - positive)


start = four_choice(-16.0, -18.0, -4.10)
end = four_choice(-12.1, -14.3, -6.44)
only_delta = four_choice(-12.1, -14.3, -4.10)
only_gamma = four_choice(-16.0, -18.0, -6.44)
for name, q, r in (('start', '2024Q2', start), ('end', '2026Q1', end)):
    assert abs(r['elasticity'] - quarters[q]['cross_price_elasticity']) < 1e-6, name
    assert abs(r['positive'] - quarters[q]['positive_tail_derivative']) < 1e-9, name
for name, r in (('2024Q2', start), ('only standalone means move', only_delta),
                ('only pair mean moves', only_gamma), ('2026Q1', end)):
    print(f"{name}: elasticity {r['elasticity']:+.3f}, positive {r['positive']:.7f}, nonpositive {r['nonpositive']:.7f}")
change = end['elasticity'] - start['elasticity']
share_last = (end['elasticity'] - only_delta['elasticity']) / change
share_first = (only_gamma['elasticity'] - start['elasticity']) / change
print(f'pair-mean share of the elasticity change: {share_last:.2f} if moved last, {share_first:.2f} if moved first')
assert 0.5 < share_last < 1 and 0.5 < share_first < 1
assert only_gamma['positive'] < start['positive'] < only_delta['positive']

# Spread behind Table 2, and where the Figure 3 reference draws sit within it.
stability = json.loads((ROOT / 'data/results_robustness.json').read_text())['estimator_stability']
panels = stability['power']['panels']


def fitted(model, parameter):
    return np.array([p['models'][model]['best']['parameters'][parameter] for p in panels])


slope, dispersion, restricted = fitted('encompassing', 'kappa_hat'), fitted('encompassing', 'sigma_gamma_hat'), fitted('Eq17', 'sigma_gamma_hat')
print(f'30 power panels: slope {slope.min():.2f} to {slope.max():.2f}, residual dispersion {dispersion.min():.2f} to {dispersion.max():.2f}, '
      f'restricted dispersion {restricted.min():.3f} to {restricted.max():.3f}')
for row in stability['reference_walk']:
    if row['Q'] == 81 and row['sigma_u_DGP'] == 1.0:
        value = row['models']['Eq17']['best']['parameters']['sigma_gamma_hat']
        print(f"{row['panel']} (seed {row['seed']}): restricted dispersion {value:.3f}")
        assert value <= restricted.min() + 1e-9
