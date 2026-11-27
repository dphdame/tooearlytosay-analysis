#!/usr/bin/env python3
"""Additive post-Gate-3 integration check; never rewrite frozen research results.

Run with python3 -B. Import the original probability function and parameter arrays
unchanged. Reproduce comparisons 3 and 4, including their paired influence-function
MCSEs, exactly before evaluating a fixed four-million-draw common-random stream.
"""
import hashlib
import json
from pathlib import Path

from verify_scale_complementarity import (
    CHOICES, CORR, DELTA, GAMMA, QUARTERS, SEED, SIGMA, SIGMA_G,
    full_probabilities, np,
)

ROOT = Path(__file__).resolve().parents[1]
DRAWS = 4_000_000
CHUNK = 200_000
FROZEN = (
    'code/verify_scale_complementarity.py',
    'code/verify_encompassing_robustness.py',
    'data/results.json',
    'data/results_robustness.json',
)


def fingerprints():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in FROZEN}


def conditional(p):
    # Identical to paper_checks.conditional, including reduction order.
    a = p @ CHOICES[:, 1]
    b = p[:, 6]
    value = b.mean() / a.mean()
    influence = (b - value * a) / a.mean()
    return value, influence


def summarize(probabilities, comparisons):
    start, is0 = conditional(probabilities[0])
    rows = []
    n = len(probabilities[0])
    for p, comparison in zip(probabilities[1:], comparisons):
        end, is1 = conditional(p)
        decline = 1 - end / start
        mcse = float(np.std(-is1 / start + end * is0 / start**2,
                           ddof=1) / np.sqrt(n))
        rows.append(dict(name=comparison['name'], computed=float(decline),
                         mcse=mcse, target=comparison['target'],
                         gap_to_target_points=float(100 * (comparison['target'] - decline)),
                         end_conditional=float(end), definition=comparison['note']))
    return dict(draws=n, start_conditional=float(start), comparisons=rows)


def main():
    before = fingerprints()
    frozen = json.loads((ROOT / 'data/results.json').read_text())
    source = frozen['nber_table3_authentic']['paper_reproduction_checks']
    comparisons = source['comparisons'][3:5]
    rng = np.random.default_rng(SEED)
    L = np.linalg.cholesky(CORR * SIGMA[:, None] * SIGMA[None, :])
    only_g = GAMMA[0].copy()
    only_g[1] = GAMMA[7, 1]
    # Draw in bounded chunks. Retain only adoption and pair probabilities,
    # rather than the ten Gaussian coordinates or all eleven choices.
    chunks = [[], [], []]
    baseline = None
    for offset in range(0, DRAWS, CHUNK):
        z = rng.normal(size=(min(CHUNK, DRAWS - offset), 10))
        theta = z[:, :4] @ L.T
        gamma = z[:, 4:] * SIGMA_G
        ps = [full_probabilities(theta, gamma, 0),
              full_probabilities(theta, gamma, 7, delta=DELTA[0]),
              full_probabilities(theta, gamma, 7, delta=DELTA[0], mean_gamma=only_g)]
        if offset == 0:
            baseline = summarize(ps, comparisons)
            for got, saved in zip(baseline['comparisons'], comparisons):
                for key in ('computed', 'mcse'):
                    if got[key] != saved[key]:
                        raise RuntimeError(f'Baseline {saved["name"]}/{key}: '
                                           f'{got[key]!r} != {saved[key]!r}')
            if baseline['start_conditional'] != source['fixed_preference_counterfactual']['start_conditional']:
                raise RuntimeError('Baseline start conditional did not reproduce exactly')
            print('PASS: original values and MCSEs reproduced exactly', flush=True)
        for saved_chunks, p in zip(chunks, ps):
            saved_chunks.append(np.c_[p @ CHOICES[:, 1], p[:, 6]])
    # Apply the same mean/ratio and sample-SD influence method to all draws.
    # Two-column arrays avoid a four-million-by-eleven allocation.
    pairs = [np.concatenate(c) for c in chunks]
    def cond_pair(pair):
        a, b = pair.T
        value = b.mean() / a.mean()
        return value, (b - value * a) / a.mean()
    start, is0 = cond_pair(pairs[0])
    rows = []
    for pair, comparison in zip(pairs[1:], comparisons):
        end, is1 = cond_pair(pair)
        decline = 1 - end / start
        mcse = float(np.std(-is1 / start + end * is0 / start**2, ddof=1) / np.sqrt(DRAWS))
        rows.append(dict(name=comparison['name'], computed=float(decline), mcse=mcse,
                         target=comparison['target'],
                         gap_to_target_points=float(100 * (comparison['target'] - decline)),
                         end_conditional=float(end), definition=comparison['note']))
    if fingerprints() != before:
        raise RuntimeError('Frozen input changed during integration')
    output = dict(
        scope='Additive post-Gate-3 calculation at frozen rounded Table 3 utility parameters; '
              'integration precision only, not parameter uncertainty, empirical acceptance, '
              'a re-estimation, or a replacement of frozen results.',
        seed=SEED, draws=DRAWS, chunk_size=CHUNK, source_sha256=before,
        start_quarter=QUARTERS[0], end_quarter=QUARTERS[7],
        definitions=dict(
            conditional='P(OpenAI given Anthropic) = E[P(Anthropic/OpenAI)] / E[P(Anthropic adoption)] in the eleven-choice model.',
            decline='1 - end_conditional/start_conditional; same theta/gamma draws in all scenarios; delta fixed at 2024Q2.',
            mcse='Same paired iid delta-method influence function as paper_checks: sample SD of -IF_end/start + end*IF_start/start**2, ddof=1, divided by sqrt(draws).',
            budget='Fixed four million draws from the harness seed; first 200000 reproduce the frozen block exactly; no outcome-dependent stopping or seed selection.'),
        baseline_reproduction=dict(exact_match=True, **baseline),
        start_conditional=float(start), comparisons=rows,
    )
    dest = ROOT / 'data/results_decline_high_precision.json'
    dest.write_text(json.dumps(output, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: output[k] for k in ('draws', 'seed', 'start_conditional', 'comparisons')}, indent=2))


if __name__ == '__main__':
    main()
