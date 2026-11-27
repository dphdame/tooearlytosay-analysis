#!/usr/bin/env python3
"""Compute the frozen descriptive and confirmatory analyses, with no provider calls.

Only scored records, call manifest, Stage 0 overhead, key, randomization and optional
list prices are read. SOFTWARE_TEST mode reads/writes only its temporary root.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import itertools as it
import json
import math
from pathlib import Path
import re

import numpy as np
from scipy import optimize, stats

from stage2_run_matrix import ROOT, PACKETS, PATTERNS, dump, read, sha

ARMS = ['A_cl', 'A_cx', 'mean_A', 'B_cl', 'B_cx', 'mean_B', 'C_cl', 'C_cx', 'mean_C', 'D_same', 'D_cross']
VARIANTS = ['primary_allocated', 'all_slice', 'literal_all_terms', 'raw_text', 'semantic_key_match']
STAGES = ['discovery', 'delivered']
EXCLUDED = {'F10', 'F14', 'F28', 'F33', 'F39', 'F44'}
BOOT = 10000


def finite(x):
    if isinstance(x, dict):
        return {k: finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [finite(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def macro(x):
    x = np.asarray(x, float)
    if not len(x):
        return {'mean': None, 'sd': None, 'ci95': [None, None], 'n': 0}
    mean = float(x.mean())
    sd = float(x.std(ddof=1)) if len(x) > 1 else None
    half = stats.t.ppf(.975, len(x)-1)*sd/math.sqrt(len(x)) if len(x) > 1 else None
    return {'mean': mean, 'sd': sd, 'ci95': [mean-half, mean+half] if half is not None else [None, None], 'n': len(x)}


def paired(differences, percent=True, exact=True):
    d = np.asarray(differences, float)*(100 if percent else 1)
    n = len(d)
    m = macro(d)
    mean, sd = m['mean'], m['sd']
    se = sd/math.sqrt(n) if sd is not None else None
    t = mean/se if se else None
    p = float(2*stats.t.sf(abs(t), n-1)) if t is not None else (1.0 if mean == 0 else 0.0) if n > 1 else None
    out = {'estimate_pp' if percent else 'estimate': mean, 'se': se, 'ci95': m['ci95'], 't': t, 'df': n-1,
           'p': p, 'd_z': mean/sd if sd else None}
    if exact and n and n <= 18:
        # 2^15, including zero differences, with the protocol's absolute-mean tolerance.
        bits = (np.arange(2**n, dtype=np.uint32)[:, None] >> np.arange(n)) & 1
        flip_means = ((bits.astype(float)*2-1) @ d)/n
        out['sign_flip_p'] = float(np.mean(np.abs(flip_means) >= abs(mean)-1e-12*(100 if percent else 1)))
    else:
        out['sign_flip_p'] = None
    if percent:
        for margin in (10, 15):
            if se:
                tost = max(float(stats.t.sf((mean+margin)/se, n-1)), float(stats.t.cdf((mean-margin)/se, n-1)))
            else:
                tost = 0.0 if abs(mean) < margin else 1.0
            out[f'tost_{margin}_p'] = tost
    return out


def holm(ps):
    order = np.argsort(ps)
    result = [0.0]*len(ps)
    largest = 0.0
    for j, i in enumerate(order):
        largest = max(largest, min(1.0, (len(ps)-j)*ps[i]))
        result[int(i)] = largest
    return result


def infer_outcome(stat, positive, negative, use_holm=True):
    p = stat['holm_p'] if use_holm else stat['p']
    stat['outcome'] = 'Superior' if p < .05 else 'Equivalent' if stat['tost_15_p'] < .05 else 'Inconclusive'
    stat['superior_side'] = (positive if stat['estimate_pp'] > 0 else negative) if stat['outcome'] == 'Superior' else None
    stat['equivalent_at_10pp'] = stat['tost_10_p'] < .05
    return stat


class Results:
    def __init__(self, data, logs):
        self.data, self.logs = data, logs
        paths = [data/'stage2_scored_records.json', logs/'call_manifest.json', data/'stage0_isolation_report.json',
                 data/'key_vault/answer_key.json', data/'key_vault/stage2_randomization.json']
        self.inputs = {str(p): sha(p.read_bytes()) for p in paths}
        self.scored, self.manifest, stage0, key, self.randomization = [read(p) for p in paths]
        if len(self.manifest) != 504 or len(self.scored['calls']) != 504 or any(c['status'] not in ('completed', 'invalid') for c in self.manifest):
            raise ValueError('Complete terminal 504-call input required')
        if self.scored['arms_inputs']['randomization'] != self.randomization:
            raise ValueError('Scoring/randomization mismatch')
        if self.scored['meta']['answer_key_sha256'] != self.inputs[str(data/'key_vault/answer_key.json')]:
            raise ValueError('Scoring/key mismatch')
        self.flaws = key['flaws']
        self.by_flaw = {f['flaw_id']: f for f in self.flaws}
        self.pflaws = {p: [f['flaw_id'] for f in self.flaws if f['packet'] == p] for p in PACKETS}
        self.packets = [p for p in PACKETS if self.pflaws[p]]
        self.calls = {c['id']: c for c in self.scored['calls']}
        self.issues = {i['issue_uid']: i for i in self.scored['issues']}
        self.detections = {(d['call_id'], d['flaw_id']): d for d in self.scored['flaw_detections']}
        self.overhead = {family: float(np.median([c['usage']['input_total'] + c['usage']['output'] for c in stage0['overhead'][family]['calls']]))
                         for family in ('claude', 'codex')}
        self.seed = self.randomization['analysis_seed']
        self.rng = np.random.default_rng(self.seed)
        self.bootstrap_indices = self.rng.integers(0, len(self.packets), size=(BOOT, len(self.packets)))
        self.price_path = data/'stage2_list_prices.json'
        self.prices = read(self.price_path) if self.price_path.exists() else None
        if self.prices is not None:
            self.inputs[str(self.price_path)] = sha(self.price_path.read_bytes())
        self.cache = {}

    def units(self, arm, packet, pattern=None):
        def family_units(prefix, family):
            workers = [f'{prefix}_{family}{k}' for k in range(1, 5)]
            if prefix == 'F' and arm.startswith('A_'):
                return [(1/4, [w], []) for w in workers]
            block = 'B' if prefix == 'F' else 'C'
            return [(1, workers, [f'{block}_{family}_V1', f'{block}_{family}_V2'])]
        if arm.startswith('mean_'):
            letter = arm[-1]
            return [(w/2, workers, verifiers) for family in ('cl', 'cx')
                    for w, workers, verifiers in self.units(letter+'_'+family, packet)]
        if arm[0] in ('A', 'B', 'C'):
            return family_units('S' if arm[0] == 'C' else 'F', arm[-2:])
        pattern = pattern or self.randomization['D_pattern'][packet]
        workers = [f'S_{f}{k}' for f in ('cl', 'cx') for k in PATTERNS[pattern][f]]
        return [(1, workers, [arm+'_CL', arm+'_CX'])]

    def selected_issues(self, packet, workers, verifiers, stage):
        own = [self.issues[i] for w in workers for i in self.calls[packet+'__'+w]['issue_uids']]
        if stage == 'discovery' or not verifiers:
            return own
        return [i for i in own if any(self.calls[packet+'__'+v]['valid'] and i['verifier_verdicts'].get(v) == 'confirm' for v in verifiers)]

    def issue_hit(self, issue, fid, variant):
        f = self.by_flaw[fid]
        allocated = issue['slice'] is None or issue['slice'] in f['findable_slices']
        if variant == 'primary_allocated':
            return fid in issue['primary_credit']
        if variant == 'all_slice':
            return fid in issue['all_slice_credit']
        if variant == 'literal_all_terms':
            return allocated and fid in issue['literal_all_terms_hits']
        if variant == 'semantic_key_match':
            return fid in issue['primary_credit'] or allocated and issue['semantic_flaw_id'] == fid
        # Delivered raw sensitivity can only retain structured issues actually sent to a verifier.
        return allocated and fid in issue['raw_text_hits']

    def hit(self, arm, packet, stage='delivered', variant='primary_allocated', pattern=None):
        key = (arm, packet, stage, variant, pattern)
        if key in self.cache:
            return self.cache[key]
        value = dict.fromkeys(self.pflaws[packet], 0.0)
        for weight, workers, verifiers in self.units(arm, packet, pattern):
            own = self.selected_issues(packet, workers, verifiers, stage)
            for fid in value:
                if stage == 'discovery':
                    found = any(self.detections[packet+'__'+w, fid][variant] for w in workers)
                elif not verifiers:
                    found = any(self.detections[packet+'__'+w, fid][variant] for w in workers)
                else:
                    found = any(self.issue_hit(i, fid, variant) for i in own)
                value[fid] += weight*found
        self.cache[key] = value
        return value

    def recall(self, arm, stage='delivered', variant='primary_allocated'):
        return np.array([np.mean(list(self.hit(arm, p, stage, variant).values())) for p in self.packets])

    def recall_summary(self, arm, stage, variant):
        hits = [self.hit(arm, p, stage, variant) for p in self.packets]
        numer = np.array([sum(h.values()) for h in hits])
        denom = np.array([len(h) for h in hits])
        b = self.bootstrap_indices
        boot = numer[b].sum(1)/denom[b].sum(1)
        return {'macro': macro(numer/denom), 'micro': {'fraction': float(numer.sum()/denom.sum()),
                'ci95': np.quantile(boot, [.025, .975]).tolist(), 'bootstrap_draws': BOOT, 'cluster': 'packet'}}

    def count(self, arm, packet, stage, label, token_count=False):
        out = 0.0
        for weight, workers, verifiers in self.units(arm, packet):
            own = self.selected_issues(packet, workers, verifiers, stage)
            out += weight*sum((i['visible_token_count'] if token_count else 1) for i in own if i['final_label'] in label)
        return out

    def count_table(self, arm, label, token_count=False):
        return {stage: {name: macro([self.count(arm, p, stage, label, token_count) for p in ps])
            for name, ps in [('flawed_15', self.packets), ('controls_3', PACKETS[15:]), ('all_18', PACKETS)]} for stage in STAGES}

    def token_metrics(self, arm, packet, verified):
        fields = ['input_total', 'uncached', 'cache_creation', 'cache_read', 'output', 'reasoning', 'total', 'net',
                  'visible_input_common_tokenizer', 'visible_output_common_tokenizer', 'visible_common_tokenizer', 'list_price_usd_unbilled']
        acc = dict.fromkeys(fields, 0.0)
        nulls = set()
        for weight, workers, verifiers in self.units(arm, packet):
            for name in workers + (verifiers if verified else []):
                call = self.calls[packet+'__'+name]
                usage = call['usage'] or {}
                mapping = {'input_total': 'input_total', 'uncached': 'input_uncached', 'cache_creation': 'cache_creation',
                           'cache_read': 'cache_read', 'output': 'output', 'reasoning': 'reasoning_thinking'}
                for field, source in mapping.items():
                    val = usage.get(source)
                    if val is None:
                        nulls.add(field)
                    else:
                        acc[field] += weight*val
                if usage.get('input_total') is None or usage.get('output') is None:
                    nulls.update(['total', 'net'])
                else:
                    total = usage['input_total']+usage['output']
                    acc['total'] += weight*total
                    acc['net'] += weight*(total-self.overhead[call['family']])
                for field, source in [('visible_input_common_tokenizer', 'visible_input_tokens'), ('visible_output_common_tokenizer', 'visible_output_tokens')]:
                    acc[field] += weight*(call.get(source) or 0)
                price = self.prices.get(call['family']) if self.prices else None
                # Optional price file schema: family -> these USD / million-token rates.
                if price and all(k in price for k in ('uncached_input_per_million', 'cache_creation_per_million', 'cache_read_per_million', 'output_per_million')):
                    cost = sum((usage.get(k) or 0)*price[pk] for k, pk in [('input_uncached', 'uncached_input_per_million'),
                        ('cache_creation', 'cache_creation_per_million'), ('cache_read', 'cache_read_per_million'), ('output', 'output_per_million')])/1e6
                    acc['list_price_usd_unbilled'] += weight*cost
                else:
                    nulls.add('list_price_usd_unbilled')
        acc['visible_common_tokenizer'] = acc['visible_input_common_tokenizer'] + acc['visible_output_common_tokenizer']
        return {k: None if k in nulls else v for k, v in acc.items()}

    def arm_summary(self):
        result = {}
        for arm in ARMS:
            row = {}
            for stage in STAGES:
                summary = self.recall_summary(arm, stage, 'primary_allocated')
                if arm.startswith(('C', 'D')) or arm == 'mean_C':
                    summary['primary_allocated'] = self.recall_summary(arm, stage, 'primary_allocated')
                    summary['all_slice'] = self.recall_summary(arm, stage, 'all_slice')
                for variant in VARIANTS[2:]:
                    summary[variant] = self.recall_summary(arm, stage, variant)
                row[stage+'_recall'] = summary
            if arm.startswith('D'):
                pattern_summaries = {}
                for variant in VARIANTS:
                    numer = np.array([np.mean([sum(self.hit(arm, p, 'discovery', variant, pattern=pat).values()) for pat in PATTERNS]) for p in self.packets])
                    denom = np.array([len(self.pflaws[p]) for p in self.packets])
                    boot = numer[self.bootstrap_indices].sum(1)/denom[self.bootstrap_indices].sum(1)
                    pattern_summaries[variant] = {'macro': macro(numer/denom),
                        'micro': {'fraction': float(numer.sum()/denom.sum()), 'ci95': np.quantile(boot, [.025, .975]).tolist()},
                        'per_packet': dict(zip(self.packets, (numer/denom).tolist()))}
                row['discovery_all_6_patterns'] = {**pattern_summaries['primary_allocated'], **pattern_summaries}
                row['realized'] = {'pattern_by_packet': self.randomization['D_pattern'],
                                   'discovery': self.recall_summary(arm, 'discovery', 'primary_allocated')}
            row['false_alarms_per_packet'] = self.count_table(arm, ['false_alarm'])
            row['surface_nitpicks_per_packet'] = self.count_table(arm, ['surface_nitpick'])
            for label in ('verified_preexisting_issue', 'semantic_key_match'):
                row['verified_preexisting' if label == 'verified_preexisting_issue' else label] = {
                    stage: {'count': sum(self.count(arm, p, stage, [label]) for p in PACKETS)} for stage in STAGES}
            row['visible_nitpick_tokens_per_packet'] = self.count_table(arm, ['surface_nitpick'], True)
            row['visible_nitpick_share'] = {}
            row['worker_call_level_visible_nitpick_tokens_mean'] = {}
            row['worker_call_level_visible_nitpick_share'] = {}
            for stage in STAGES:
                nit = sum(self.count(arm, p, stage, ['surface_nitpick'], True) for p in PACKETS)
                all_tokens = sum(self.count(arm, p, stage, ['key_match', 'semantic_key_match', 'verified_preexisting_issue', 'false_alarm', 'surface_nitpick'], True) for p in PACKETS)
                row['visible_nitpick_share'][stage] = nit/all_tokens if all_tokens else None
                # Arm-weighted mean over worker-call contributions; includes zero-issue workers.
                count = sum(sum(weight*len(workers) for weight, workers, _ in self.units(arm, p)) for p in PACKETS)
                row['worker_call_level_visible_nitpick_tokens_mean'][stage] = nit/count
                weighted_shares = 0.0
                for p in PACKETS:
                    for weight, workers, verifiers in self.units(arm, p):
                        for worker in workers:
                            own = self.selected_issues(p, [worker], verifiers, stage)
                            denominator = sum(i['visible_token_count'] for i in own)
                            numerator = sum(i['visible_token_count'] for i in own if i['final_label'] == 'surface_nitpick')
                            weighted_shares += weight*(numerator/denominator if denominator else 0.0)
                row['worker_call_level_visible_nitpick_share'][stage] = {'mean': weighted_shares/count, 'empty_report_share': 0.0}
            row['tokens_per_packet'] = {}
            for label, verified in [('discovery_only', False), ('with_verifier', True)]:
                per_packet = {p: self.token_metrics(arm, p, verified) for p in PACKETS}
                row['tokens_per_packet'][label] = {'mean': {k: float(np.mean([v[k] for v in per_packet.values()])) if all(v[k] is not None for v in per_packet.values()) else None for k in next(iter(per_packet.values()))}, 'per_packet': per_packet}
            row['tokens_per_packet']['price_source_missing'] = self.prices is None
            result[arm] = row
        return result

    def token_ratios(self):
        ratios = {}
        for stage, verified in [('discovery_only', False), ('with_verifier', True)]:
            ratios[stage] = {}
            for arm in ARMS:
                vals = []
                for p in PACKETS:
                    n = self.token_metrics(arm, p, verified)['net']
                    d = self.token_metrics('mean_A', p, verified)['net']
                    if n is not None and d is not None and d > 0:
                        vals.append(n/d)
                ratios[stage][arm+'_to_mean_A'] = {'median_per_packet_net_ratio': float(np.median(vals)) if len(vals) == 18 else None}
        vals = []
        for p in PACKETS:
            n, d = self.token_metrics('D_cross', p, True)['net'], self.token_metrics('mean_C', p, True)['net']
            if n is not None and d is not None and d > 0:
                vals.append(n/d)
        ratio = float(np.median(vals)) if len(vals) == 18 else None
        ratios['D_cross_to_mean_C'] = {'median_per_packet_net_ratio': ratio,
            'label': 'matched' if ratio is not None and .80 <= ratio <= 1.25 else 'unmatched'}
        return ratios

    def confirmatory(self):
        pairs = [('mean_B', 'mean_A'), ('mean_C', 'mean_B'), ('D_cross', 'mean_C')]
        results = {a+'_minus_'+b: paired(self.recall(a)-self.recall(b)) for a, b in pairs}
        for (a, b), hp in zip(pairs, holm([x['p'] for x in results.values()])):
            stat = results[a+'_minus_'+b]
            stat['holm_p'] = hp
            infer_outcome(stat, a, b)
        cl, cx = self.recall('C_cl'), self.recall('C_cx')
        selected, choices = [], {}
        for j, p in enumerate(self.packets):
            left = np.delete(cl, j).mean()
            right = np.delete(cx, j).mean()
            family = 'mean_C' if math.isclose(left, right, rel_tol=0, abs_tol=1e-12) else 'C_cl' if left > right else 'C_cx'
            choices[p] = family
            selected.append(cl[j] if family == 'C_cl' else cx[j] if family == 'C_cx' else (cl[j]+cx[j])/2)
        stat = paired(self.recall('D_cross')-selected)
        stat['per_packet_chosen_family'] = choices
        results['loo_D_cross_minus_better_C'] = infer_outcome(stat, 'D_cross', 'LOO_better_C', False)
        return results

    def full_tensor(self, packet):
        return np.array([[[int(self.detections[packet+'__F_'+fam+str(w), f]['primary_allocated'])
            for w in range(1, 5)] for fam in ('cl', 'cx')] for f in self.pflaws[packet]], float)

    def mechanism1(self):
        arrays = [self.full_tensor(p) for p in self.packets]
        scores4, scores2 = [], []
        for y in arrays:
            same4 = y.max(2).mean(0)
            mix4 = np.mean([np.maximum(y[:, 0, list(a)].max(1), y[:, 1, list(b)].max(1)).mean()
                for a in it.combinations(range(4), 2) for b in it.combinations(range(4), 2)])
            same2 = np.array([np.mean([y[:, f, list(a)].max(1).mean() for a in it.combinations(range(4), 2)]) for f in range(2)])
            mix2 = np.mean([np.maximum(y[:, 0, a], y[:, 1, b]).mean() for a in range(4) for b in range(4)])
            scores4.append([mix4, *same4])
            scores2.append([mix2, *same2])
        def subset_contrast(scores, mix_count, same_count):
            x = np.array(scores)
            contrasts = {'vs_Claude': x[:, 0]-x[:, 1], 'vs_Codex': x[:, 0]-x[:, 2], 'vs_mean_families': x[:, 0]-x[:, 1:].mean(1)}
            chosen, loo = [], []
            for j in range(len(x)):
                means = np.delete(x[:, 1:], j, axis=0).mean(0)
                side = 'mean' if math.isclose(means[0], means[1], rel_tol=0, abs_tol=1e-12) else 'claude' if means[0] > means[1] else 'codex'
                chosen.append(side)
                loo.append(x[j, 1] if side == 'claude' else x[j, 2] if side == 'codex' else x[j, 1:].mean())
            contrasts['vs_better_family_LOO'] = x[:, 0]-loo
            return {'mix_subsets': mix_count, 'same_subsets_per_family': same_count,
                'same_subsets_both_families': 2*same_count, 'contrasts': {k: paired(v) for k, v in contrasts.items()},
                'per_packet_chosen_family': dict(zip(self.packets, chosen)), 'per_packet_scores': dict(zip(self.packets, x.tolist()))}, contrasts
        four, d4 = subset_contrast(scores4, 36, 1)
        two, d2 = subset_contrast(scores2, 16, 6)
        four['same_workers_per_family'] = 4
        result = {'mix_vs_same_4x': four, 'mix_vs_same_2x': two,
            'scale_difference_4x_minus_2x': {k: paired(d4[k]-d2[k]) for k in d4}}
        result['correlations'] = self.correlations(arrays)
        result['variance_decomposition'] = self.variance_decomposition(arrays)
        return result

    @staticmethod
    def pair_table(y, pairs):
        table = np.zeros((2, 2))
        for (a, w), (b, v) in pairs:
            for left, right in zip(y[:, a, w].astype(int), y[:, b, v].astype(int)):
                table[left, right] += 1
        return table

    @staticmethod
    def phi(table):
        a, b, c, d = table[0, 0], table[0, 1], table[1, 0], table[1, 1]
        den = math.sqrt((a+b)*(c+d)*(a+c)*(b+d))
        return (a*d-b*c)/den if den else None

    @staticmethod
    def tetrachoric(table):
        n = table.sum()
        p0, q0 = table[0].sum()/n, table[:, 0].sum()/n
        if min(p0, q0) <= 0 or max(p0, q0) >= 1:
            return None
        a, b = stats.norm.ppf([p0, q0])
        target = table[0, 0]/n
        def value(rho):
            return stats.multivariate_normal.cdf([a, b], mean=[0, 0], cov=[[1, rho], [rho, 1]], rng=np.random.default_rng(0))-target
        lo, hi = value(-.9999), value(.9999)
        if lo >= 0:
            return -1.0
        if hi <= 0:
            return 1.0
        return float(optimize.brentq(value, -.9999, .9999, xtol=1e-6))

    def correlations(self, arrays):
        classes = {'within_Claude': [((0, a), (0, b)) for a, b in it.combinations(range(4), 2)],
            'within_Codex': [((1, a), (1, b)) for a, b in it.combinations(range(4), 2)],
            'cross_family': [((0, a), (1, b)) for a in range(4) for b in range(4)]}
        out = {}
        for name, pairs in classes.items():
            # Estimate phi per worker pair across flaws, then average pair estimates.
            by_packet_pair = np.array([[self.pair_table(y, [pair]) for pair in pairs] for y in arrays])
            pooled_pair = by_packet_pair.sum(0)
            phis = [self.phi(t) for t in pooled_pair]
            actual = [p for p in phis if p is not None]
            boot = []
            for ix in self.bootstrap_indices:
                tables = by_packet_pair[ix].sum(0)
                vals = [v for t in tables if (v := self.phi(t)) is not None]
                if vals:
                    boot.append(np.mean(vals))
            table = pooled_pair.sum(0)
            a, b, c, d = table.flat
            odds = ((a+.5)*(d+.5))/((b+.5)*(c+.5))
            # Symmetrize conditional misses to avoid arbitrary ordering within family.
            misses, total_misses = 2*a, 2*a+b+c
            out[name] = {'phi': {'mean': float(np.mean(actual)) if actual else None,
                'ci95': np.quantile(boot, [.025, .975]).tolist() if boot else [None, None],
                'per_pair': phis, 'bootstrap_cluster': 'packet', 'bootstrap_draws': BOOT},
                'pair_table': table.tolist(), 'conditional_miss': {'rate': misses/total_misses if total_misses else None,
                    'definition': 'P(second misses | first misses), pooled across both ordered directions'},
                'odds_ratio': odds, 'yule_q': (odds-1)/(odds+1), 'tetrachoric': self.tetrachoric(table),
                'pooled_from_pair_tables': True}
        return out

    @staticmethod
    def moments(arrays):
        """LPM covariance method of moments for crossed/nested random intercepts.

        Y_p,f,a,w = mu + packet_p + flaw_pf + family_a + family_flaw_pfa + e_pfaw.
        Moment equations use distinct observations with each shared-effect mask.
        Equal observation weighting, unconstrained components; negative estimates
        remain visible rather than silently imposing nonnegative variances.
        """
        y = np.concatenate([a.reshape(-1) for a in arrays])
        n = len(y)
        packet = np.concatenate([np.full(a.size, p) for p, a in enumerate(arrays)])
        flaw = np.concatenate([np.repeat(np.arange(len(a))+sum(len(b) for b in arrays[:p]), 8) for p, a in enumerate(arrays)])
        family = np.tile(np.repeat([0, 1], 4), sum(len(a) for a in arrays))
        z = y-y.mean()
        # Use off-diagonal covariance equations and a diagonal variance equation.
        sums = defaultdict(lambda: [0.0, 0])
        for i in range(n):
            for j in range(i+1, n):
                sp = int(packet[i] == packet[j])
                sf = int(flaw[i] == flaw[j])
                sa = int(family[i] == family[j])
                key = (sp, sf, sa, sf*sa, 0)
                sums[key][0] += z[i]*z[j]
                sums[key][1] += 1
        sums[(1, 1, 1, 1, 1)] = [float(z@z), n]
        design = np.array(list(sums), float)
        vals = np.array([v[0]/v[1] for v in sums.values()])
        weights = np.sqrt([v[1] for v in sums.values()])
        estimate = np.linalg.lstsq(design*weights[:, None], vals*weights, rcond=None)[0]
        return estimate

    def variance_decomposition(self, arrays):
        names = ['packet', 'flaw_within_packet', 'family', 'family_specific_flaw_variance', 'worker_residual']
        point = self.moments(arrays)
        # Vectorized pair categories make 10,000 packet bootstraps practical below.
        # Repeated packets are independent bootstrap clusters, retaining within-cluster flaws.
        boot = self.fast_mom_bootstrap(arrays)
        return {'method': 'Linear probability random-intercept covariance method of moments; weighted moment equations; unconstrained components',
            'model': 'Y_pfaw = mu + packet_p + flaw_pf + family_a + family_flaw_pfa + worker_residual_pfaw',
            'components': {name: {'estimate': float(point[j]), 'ci95': np.quantile(boot[:, j], [.025, .975]).tolist()} for j, name in enumerate(names)},
            'bootstrap_cluster': 'packet', 'bootstrap_draws': BOOT,
            'negative_components_retained': True, 'family_levels': 2,
            'interpretation_note': 'Only this model pair is represented; two family levels limit generalization.'}

    def fast_mom_bootstrap(self, arrays):
        # Compile uncentered product and sum moments for pair categories by source packet pair.
        categories = [(0, 0, 0, 0, 0), (0, 0, 1, 0, 0), (1, 0, 0, 0, 0), (1, 0, 1, 0, 0),
                      (1, 1, 0, 0, 0), (1, 1, 1, 1, 0), (1, 1, 1, 1, 1)]
        vectors = []
        for y in arrays:
            flat = y.reshape(-1)
            fam = np.tile(np.repeat([0, 1], 4), len(y))
            flaw = np.repeat(np.arange(len(y)), 8)
            d = np.zeros((len(categories), 4))  # count, xy, x+y, reserved
            for i in range(len(flat)):
                d[6, :3] += [1, flat[i]**2, 2*flat[i]]
                for j in range(i+1, len(flat)):
                    sf, sa = int(flaw[i] == flaw[j]), int(fam[i] == fam[j])
                    k = categories.index((1, sf, sa, sf*sa, 0))
                    d[k, :3] += [1, flat[i]*flat[j], flat[i]+flat[j]]
            vectors.append((d, np.array([flat[fam == f].sum() for f in (0, 1)]), len(flat)//2))
        estimates = []
        for ix in self.bootstrap_indices:
            d = sum((vectors[i][0] for i in ix), np.zeros((7, 4)))
            totals = sum((vectors[i][1] for i in ix), np.zeros(2))
            per_family_n = sum(vectors[i][2] for i in ix)
            total_sum = totals.sum()
            mean = total_sum/(2*per_family_n)
            # Across independent bootstrap clusters, including duplicates as distinct packets.
            for j, i in enumerate(ix):
                s, n = vectors[i][1], vectors[i][2]
                for k in ix[j+1:]:
                    t, m = vectors[k][1], vectors[k][2]
                    d[0, :3] += [2*n*m, s[0]*t[1]+s[1]*t[0], m*s.sum()+n*t.sum()]
                    d[1, :3] += [2*n*m, s@t, m*s.sum()+n*t.sum()]
            use = d[:, 0] > 0
            target = d[use, 1]/d[use, 0]-mean*d[use, 2]/d[use, 0]+mean**2
            design = np.asarray(categories, float)[use]
            weight = np.sqrt(d[use, 0])
            estimates.append(np.linalg.lstsq(design*weight[:, None], target*weight, rcond=None)[0])
        return np.array(estimates)

    def mechanism2(self):
        out = {'delivered_recall': paired(self.recall('D_cross')-self.recall('D_same'))}
        for label, name in [('false_alarm', 'delivered_false_alarms_per_packet'), ('surface_nitpick', 'delivered_nitpicks_per_packet')]:
            out[name] = {}
            for group, packets in [('flawed_15', self.packets), ('controls_3', PACKETS[15:]), ('all_18', PACKETS)]:
                diffs = [self.count('D_cross', p, 'delivered', [label])-self.count('D_same', p, 'delivered', [label]) for p in packets]
                out[name][group] = paired(diffs, percent=False)
        roc = {}
        for arm in ('D_same', 'D_cross'):
            row = {}
            for label, name in [('false_alarm', 'false_alarm_rejection_rate'), ('surface_nitpick', 'nitpick_rejection_rate'), ('TP', 'true_positive_retention_rate')]:
                row[name] = {}
                for group, ps in [('flawed_15', self.packets), ('controls_3', PACKETS[15:]), ('all_18', PACKETS)]:
                    numer, denom, perpacket = [], [], []
                    for p in ps:
                        if label == 'TP':
                            d = sum(self.hit(arm, p, 'discovery').values())
                            v = sum(self.hit(arm, p, 'delivered').values())
                        else:
                            d = self.count(arm, p, 'discovery', [label])
                            v = self.count(arm, p, 'delivered', [label])
                        n = v if label == 'TP' else d-v
                        numer.append(n)
                        denom.append(d)
                        perpacket.append(n/d if d else None)
                    vals = [x for x in perpacket if x is not None]
                    row[name][group] = {'pooled': sum(numer)/sum(denom) if sum(denom) else None,
                        'packet_mean': float(np.mean(vals)) if vals else None, 'packets_with_denominator': len(vals),
                        'per_packet': dict(zip(ps, perpacket))}
            roc[arm] = row
        out['conditions'] = roc
        for metric in ('false_alarm_rejection_rate', 'nitpick_rejection_rate', 'true_positive_retention_rate'):
            out[metric] = {}
            for group, ps in [('flawed_15', self.packets), ('controls_3', PACKETS[15:]), ('all_18', PACKETS)]:
                x = roc['D_cross'][metric][group]
                s = roc['D_same'][metric][group]
                ds = [x['per_packet'][p]-s['per_packet'][p] for p in ps if x['per_packet'][p] is not None and s['per_packet'][p] is not None]
                out[metric][group] = {'pooled_difference': x['pooled']-s['pooled'] if x['pooled'] is not None and s['pooled'] is not None else None,
                    'packet_mean_contrast': paired(ds, percent=False) if ds else None}
        out['roc_shift'] = {arm: {aggregation: {'TP_retention': row['true_positive_retention_rate']['all_18'][aggregation],
            'FA_rejection': row['false_alarm_rejection_rate']['all_18'][aggregation]} for aggregation in ('pooled', 'packet_mean')}
            for arm, row in roc.items()}
        out['retention_unit_note'] = 'True positives are unique detected planted flaws; issue false alarms and nitpicks retain raw duplicate counts.'
        return out

    def net_audit_value(self):
        result = {'level': 'Holm-free descriptive; no headline weight', 'w_TP': 1,
            'note': 'Raw additive FA counts cancel in the discovery interaction, so w does not move it there. V uses true-positive and false-alarm counts per packet, so w is false alarms per true positive; V(neither)=0. minus_P_both_detect is per flaw; the interaction at w=0 equals minus the per-packet count of flaws both workers detect.', 'weights': {}}
        pairsets = {'F_same_Claude': [('F_cl'+str(a), 'F_cl'+str(b)) for a, b in it.combinations(range(1, 5), 2)],
            'F_same_Codex': [('F_cx'+str(a), 'F_cx'+str(b)) for a, b in it.combinations(range(1, 5), 2)],
            'F_cross_family': [('F_cl'+str(a), 'F_cx'+str(b)) for a in range(1, 5) for b in range(1, 5)]}
        for w in (0.0, .25, .50, 1.0, 2.0):
            row = {'F_pairs': {}, 'verified_arms': {}}
            pair_interactions = {}
            for name, pairs in pairsets.items():
                interactions, boths, values = [], [], []
                for p in self.packets:
                    ints, overlap, vals = [], [], []
                    for a, b in pairs:
                        ya = np.array([self.detections[p+'__'+a, f]['primary_allocated'] for f in self.pflaws[p]])
                        yb = np.array([self.detections[p+'__'+b, f]['primary_allocated'] for f in self.pflaws[p]])
                        ca, cb = self.calls[p+'__'+a], self.calls[p+'__'+b]
                        fa = sum(self.issues[i]['final_label'] == 'false_alarm' for i in ca['issue_uids'])
                        fb = sum(self.issues[i]['final_label'] == 'false_alarm' for i in cb['issue_uids'])
                        va, vb, both = ya.sum()-w*fa, yb.sum()-w*fb, np.maximum(ya, yb).sum()-w*(fa+fb)
                        interaction = both-va-vb
                        if w == 0 and not math.isclose(interaction, -float(np.logical_and(ya, yb).sum()), abs_tol=1e-12):
                            raise AssertionError('Union interaction identity failed')
                        ints.append(interaction)
                        overlap.append(np.logical_and(ya, yb).mean())
                        vals.append(both)
                    interactions.append(np.mean(ints))
                    boths.append(np.mean(overlap))
                    values.append(np.mean(vals))
                pair_interactions[name] = np.array(interactions)
                row['F_pairs'][name] = {'interaction': macro(interactions), 'V_both': macro(values),
                    'minus_P_both_detect': -float(np.mean(boths)), 'w0_identity_checked_1e_12': w == 0}
            row['F_pairs']['F_same_mean_families'] = {'interaction': macro((pair_interactions['F_same_Claude']+pair_interactions['F_same_Codex'])/2)}
            vals = {}
            for arm in ('C_cl', 'C_cx', 'D_same', 'D_cross', 'mean_C'):
                v = np.array([sum(self.hit(arm, p).values())-w*self.count(arm, p, 'delivered', ['false_alarm']) for p in self.packets])
                vals[arm] = v
                row['verified_arms'][arm] = macro(v)
            row['D_cross_minus_D_same'] = paired(vals['D_cross']-vals['D_same'], percent=False)
            row['D_cross_minus_mean_C'] = paired(vals['D_cross']-vals['mean_C'], percent=False)
            result['weights'][str(w)] = row
        return result

    def disaggregated(self):
        eras = self.scored['arms_inputs']['packet_era']
        axes = {'by_mechanic': {f['flaw_id']: f['mechanic'] for f in self.flaws},
                'by_slice_span': {f['flaw_id']: f['slice_span'] for f in self.flaws},
                'by_era': {f['flaw_id']: eras[f['packet']]['era'] for f in self.flaws}}
        out = {}
        for name, mapping in axes.items():
            out[name] = {}
            for group in sorted(set(mapping.values())):
                fs = [f for f, g in mapping.items() if g == group]
                out[name][group] = {'n_flaws': len(fs), 'arms': {arm: {stage: float(np.mean([
                    self.hit(arm, self.by_flaw[f]['packet'], stage)[f] for f in fs])) for stage in STAGES} for arm in ARMS}}
                if group in ('script_handoff', 'filter_operator'):
                    out[name][group]['single_pattern_note'] = 'Each mechanic tests one structural edit pattern across its five instances: PRIMARY_INPUT swap or > versus >=.'
        author = {}
        for subset, exclude in [('all_45', set()), ('strictly_independent_39', EXCLUDED)]:
            table = {}
            for family in ('claude', 'codex'):
                fs = [f for f in self.flaws if f['author_family'] == family and f['flaw_id'] not in exclude]
                workers = {}
                for auditor, short in [('claude', 'cl'), ('codex', 'cx')]:
                    values = [self.detections[f['packet']+'__F_'+short+str(w), f['flaw_id']]['primary_allocated'] for f in fs for w in range(1, 5)]
                    workers[auditor] = float(np.mean(values)) if values else None
                table[family] = {'n_flaws': len(fs), 'F_workers_by_auditor': workers, 'arms': {arm: {stage: float(np.mean([
                    self.hit(arm, f['packet'], stage)[f['flaw_id']] for f in fs])) if fs else None for stage in STAGES} for arm in ARMS}}
            author[subset] = table
        author['partial_independence_note'] = 'F10,F14,F28,F33,F39,F44 exclude specifications influenced by the other family review/collision check; all-45 estimates are partially author-contaminated. Scoring remains author-aware without an independent human checker.'
        out['author_x_auditor'] = author
        out['era_table'] = eras
        return out

    def diagnostics(self):
        floor_ceiling = {arm: {stage: {'floor_fraction': float(np.mean(self.recall(arm, stage) == 0)),
            'ceiling_fraction': float(np.mean(self.recall(arm, stage) == 1)), 'n_packets': len(self.packets)} for stage in STAGES} for arm in ARMS}
        perworker = {}
        for block in ('F', 'S'):
            for fam in ('cl', 'cx'):
                for w in range(1, 5):
                    name = f'{block}_{fam}{w}'
                    vals = [float(np.mean([self.detections[p+'__'+name, f]['primary_allocated'] for f in self.pflaws[p]])) for p in self.packets]
                    perworker[name] = {'per_packet': dict(zip(self.packets, vals)), 'distribution': macro(vals)}
        off = {f['flaw_id']: {'count': sum(f['flaw_id'] in i['off_allocation_slice_hits'] for i in self.issues.values()),
               'highlighted': f['flaw_id'] in ('F14', 'F26', 'F34')} for f in self.flaws}
        byblock = {f['flaw_id']: {block: {fam: sum(self.detections[f['packet']+f'__{block}_{short}{w}', f['flaw_id']]['primary_allocated'] for w in range(1, 5))
            for fam, short in [('claude', 'cl'), ('codex', 'cx')]} for block in ('F', 'S')} for f in self.flaws}
        families = {}
        for fam in ('claude', 'codex'):
            calls = [c for c in self.scored['calls'] if c['family'] == fam]
            families[fam] = {'schema_retries': sum(c['schema_retry_count'] for c in calls),
                'calls_with_schema_retry': sum(c['schema_retry_count'] > 0 for c in calls),
                'schema_retry_rate': sum(c['schema_retry_count'] > 0 for c in calls)/len(calls),
                'invalid_calls': sum(not c['valid'] for c in calls),
                'invalid_by_role': {role: sum(not c['valid'] for c in calls if c['role'] == role) for role in ('discovery', 'verifier')},
                'word_limit_saturation_events': sum((c.get('word_limit_evidence') or {}).get('at_limit', 0) for c in calls),
                'max_issue_cap_saturation_events': sum(c['max_issue_cap_saturated'] for c in calls),
                'word_limit_failures': sum(any('120 words' in e or '60 words' in e for e in c['validation_errors']) for c in calls)}
        by_arm = {}
        for arm in ARMS:
            ids = {p+'__'+name for p in PACKETS for _, ws, vs in self.units(arm, p) for name in ws+vs}
            calls = [self.calls[i] for i in ids]
            by_arm[arm] = {'unique_calls': len(calls), 'invalid_calls': sum(not c['valid'] for c in calls),
                'schema_retries': sum(c['schema_retry_count'] for c in calls),
                'word_limit_saturation_events': sum((c.get('word_limit_evidence') or {}).get('at_limit', 0) for c in calls),
                'max_issue_cap_saturation_events': sum(c['max_issue_cap_saturated'] for c in calls)}
        return {'per_worker_recall_distribution': perworker, 'floor_ceiling': floor_ceiling,
            'floor_ceiling_note': 'Floor/ceiling compression can reduce power and mask between-arm differences; report these rates before interpreting contrasts. No result authorizes extra packets.',
            'per_flaw_detection_counts_by_block': byblock, 'off_allocation_slice_hits': off,
            'schema_retries_by_family': families, 'arm_call_diagnostics': by_arm,
            'coder_kappa': self.scored['coder_agreement'], 'false_credit_check': self.scored['coder_agreement']['false_credit_check'],
            'input_hash_inventory': self.inputs, 'collection_input_hash_inventory': self.scored['meta']['raw_input_sha256s']}

    def compute(self):
        result = {'arm_summary': self.arm_summary(), 'token_ratios': self.token_ratios(),
            'confirmatory': self.confirmatory(), 'mechanism1': self.mechanism1(), 'mechanism2': self.mechanism2(),
            'net_audit_value': self.net_audit_value(), 'disaggregated': self.disaggregated(), 'diagnostics': self.diagnostics(),
            'meta': {'seed': self.seed, 'randomization_seed': self.randomization['seed'], 'bootstrap_draws': BOOT,
                'script_sha256s': {name: sha((Path(__file__).parent/name).read_bytes()) for name in
                    ('stage2_run_matrix.py', 'stage2_score_outputs.py', 'stage2_compute_results.py', 'stage2_matcher.py', 'stage0_isolation_probe.py')},
                'input_sha256s': self.inputs, 'price_source_missing': self.prices is None,
                'SOFTWARE_TEST': self.scored['meta']['SOFTWARE_TEST'],
                'evidence_basis': 'Authentic packaged empirical datasets; 45 scripted mutations deliberately planted in audit packets, not errors attributed to original publications or a natural-error distribution.',
                'limits': 'One model pair, short audit packets, observed resource budgets. D_cross versus mean_C is bundled; it identifies neither mechanism alone. Descriptive scale comparisons do not identify demand-side complementarity, rate-limit overflow, or subscription usage effects.'}}
        result = finite(result)
        dump(self.data/'results.json', result)
        return result


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fake-provider', action='store_true')
    p.add_argument('--log-root', type=Path)
    args = p.parse_args()
    if args.fake_provider:
        if not args.log_root or not re.match(r'^/tmp/path2_[^/]+', str(args.log_root.absolute())):
            raise ValueError('SOFTWARE_TEST requires /tmp/path2_*')
        logs = args.log_root.resolve()
        if not str(logs).startswith(('/tmp/path2_', '/private/tmp/path2_')):
            raise ValueError('SOFTWARE_TEST root escaped temporary tree')
        data = logs/'data'
    else:
        data = ROOT/'data'
        logs = args.log_root.resolve() if args.log_root else data/'stage2_logs'
    result = Results(data, logs).compute()
    print(json.dumps({'results': str(data/'results.json'), 'SOFTWARE_TEST': result['meta']['SOFTWARE_TEST'], 'confirmatory': result['confirmatory']}, indent=2))


if __name__ == '__main__':
    cli()
