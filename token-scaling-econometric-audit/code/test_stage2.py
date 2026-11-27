#!/usr/bin/env python3
"""SOFTWARE_TEST fixtures only. No real study outputs or provider requests."""
from __future__ import annotations
from collections import Counter
import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from stage2_run_matrix import (Context, PACKETS, PATTERNS, SCHEMA, VERIFIER_SCHEMA, FIELDS,
    Halt, dump, read, sha, randomize, plan, fixture_stream, parse_output)
from stage2_score_outputs import rubric, kappa
from stage2_compute_results import holm, paired, Results

CODE = Path(__file__).resolve().parent


def issue(term, artifact='Artifact 1', severity='medium'):
    return dict(zip(FIELDS, ['SOFTWARE_TEST_issue', artifact, 'SOFTWARE_TEST', severity,
        'SOFTWARE_TEST location', term, 'SOFTWARE_TEST correction']))


def fixture(root):
    data = root/'data'
    flaws, groups, packets, calls = [], {}, {}, {}
    mechanics = ['denominator_or_n', 'rhs_variable', 'coefficient_sign', 'coefficient_value',
                 'script_handoff', 'filter_operator', 'covariance', 'scale', 'label_swap']
    for j, p in enumerate(PACKETS):
        packets[p] = {}
        for part in ('full', 'S1', 'S2', 'S3', 'S4'):
            text = 'SOFTWARE_TEST audit instruction\nSOFTWARE_TEST artifacts only. Artifact 1: values alpha beta gamma.\n'
            path = data/'packets/model_facing'/f'{p}_{part}.txt'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            packets[p][part] = {'file': path.name, 'sha256': sha(text)}
        for block in ('F', 'S'):
            for fam in ('cl', 'cx'):
                for w in range(1, 5):
                    hits = []
                    if j < 15:
                        if block == 'F':
                            hitnums = ({1: [0], 2: [0], 3: [1], 4: []} if fam == 'cl' else {1: [1], 2: [2], 3: [], 4: []})[w]
                        else:
                            hitnums = {1: [0], 2: [1] if fam == 'cl' else [], 3: [2], 4: []}[w]
                        hits = [issue('SOFTWARE_TEST_fact_'+str(j*3+k+1)) for k in hitnums]
                    if w == 4:
                        hits.append(issue('SOFTWARE_TEST_FALSE wrong factual claim' if fam == 'cl' else 'SOFTWARE_TEST_NIT style preference', severity='medium' if fam == 'cl' else 'low'))
                    calls[p+f'__{block}_{fam}{w}'] = {'issues': hits}
        if j < 15:
            for k in range(3):
                fid = f'F{j*3+k+1:02}'
                term = 'SOFTWARE_TEST_fact_'+str(j*3+k+1)
                flaws.append({'flaw_id': fid, 'packet': p, 'author_family': 'claude' if j*3+k < 22 else 'codex',
                    'mechanic': mechanics[(j*3+k)%9], 'mutated_artifact': 'A1', 'witness_artifact': 'A2',
                    'detection_terms': [term], 'findable_slices': [f'S{k+1}'], 'slice_span': 'single_slice',
                    'objective_basis': term, 'detection_criteria': term})
                groups[fid] = [[term]]
    calls['P01__F_cl4']['issues'].append(issue('SOFTWARE_TEST_SEM'))
    calls['C01__F_cl4']['issues'].append(issue('SOFTWARE_TEST_PREEXISTING'))
    calls['P01__S_cl4']['issues'].append(issue('SOFTWARE_TEST_fact_1'))
    dump(data/'key_vault/answer_key.json', {'flaws': flaws})
    dump(data/'key_vault/stage2_detection_groups.json', {'groups': groups, 'answer_key_sha256': sha((data/'key_vault/answer_key.json').read_bytes())})
    dump(data/'packets/packet_manifest.json', {'packets': packets})
    dump(data/'key_vault/clean_baselines/dataset_provenance.json', {p: {'TITLE': 'SOFTWARE_TEST (2001)', 'SOURCE': 'SOFTWARE_TEST publication (2001)'} for p in PACKETS})
    dump(data/'stage0_isolation_report.json', {'overhead': {f: {'calls': [{'usage': {'input_total': 100, 'output': 10}}]} for f in ('claude', 'codex')}})
    dump(data/'key_vault/stage2_randomization.json', randomize(1337))
    dump(root/'SOFTWARE_TEST_provider.json', {'SOFTWARE_TEST': True, 'calls': calls, 'step_b_matches': {'SOFTWARE_TEST_SEM': 'SOFTWARE_TEST_fact_1'}})
    return Context(True, root)


class MatrixTests(unittest.TestCase):
    def test_count_and_every_group(self):
        r = randomize(42)
        rows = plan(r)
        self.assertEqual(len(rows), 504)
        self.assertEqual(len({c['id'] for c in rows}), 504)
        for p in PACKETS:
            calls = {c['call']: c for c in rows if c['packet'] == p}
            self.assertEqual(len(calls), 28)
            self.assertEqual(sum(c['role'] == 'discovery' for c in calls.values()), 16)
            self.assertEqual(Counter(c['family'] for c in calls.values()), {'claude': 14, 'codex': 14})
            for prefix, block in [('B', 'F'), ('C', 'S')]:
                for family, provider in [('cl', 'claude'), ('cx', 'codex')]:
                    for j, members in [(1, [1, 2]), (2, [3, 4])]:
                        c = calls[f'{prefix}_{family}_V{j}']
                        self.assertEqual(c['group_members'], [f'{block}_{family}{k}' for k in members])
                        self.assertEqual(c['family'], provider)
            for mode in ('same', 'cross'):
                for family, suffix in [('cl', 'CL'), ('cx', 'CX')]:
                    c = calls[f'D_{mode}_{suffix}']
                    self.assertEqual(c['group_members'], [f'S_{family}{k}' for k in PATTERNS[r['D_pattern'][p]][family]])
                    provider = ('claude' if family == 'cl' else 'codex') if mode == 'same' else ('codex' if family == 'cl' else 'claude')
                    self.assertEqual(c['family'], provider)

    def test_pattern_balance(self):
        for seed in range(100):
            r = randomize(seed)
            self.assertEqual(Counter(r['D_pattern'].values()), Counter({p: 3 for p in PATTERNS}))
            for pair in [('P1', 'P2'), ('P3', 'P4'), ('P5', 'P6')]:
                ps = [p for p, pattern in r['D_pattern'].items() if pattern in pair]
                self.assertEqual(sum(p.startswith('C') for p in ps), 1)
                self.assertEqual(sum(p.startswith('P') for p in ps), 5)

    def test_r1_accept_and_reject(self):
        payload = {'issues': [issue('SOFTWARE_TEST')]}
        for retries in range(3):
            parsed = parse_output('claude', fixture_stream('claude', payload, retries))
            self.assertTrue(parsed['answer_rule_valid'])
            self.assertTrue(parsed['schema_valid'])
            self.assertEqual(parsed['schema_retry_count'], retries)
            self.assertEqual(parsed['payload'], payload)
            self.assertEqual(parsed['normalized_usage']['input_total'], 6000)
        self.assertFalse(parse_output('claude', fixture_stream('claude', payload, 3))['answer_rule_valid'])
        events = [json.loads(s) for s in fixture_stream('claude', payload, 1).splitlines()]
        events[2]['message']['content'][0]['is_error'] = False
        self.assertFalse(parse_output('claude', '\n'.join(map(json.dumps, events)))['answer_rule_valid'])
        events[0]['tools'] = ['StructuredOutput', 'Read']
        self.assertFalse(parse_output('claude', '\n'.join(map(json.dumps, events)))['answer_rule_valid'])
        self.assertTrue(parse_output('claude', fixture_stream('claude', payload, tool=True))['tool_events'])
        self.assertFalse(parse_output('claude', fixture_stream('claude', {'issues': [issue('word '*121)]}))['schema_valid'])
        wrong_terminal = [json.loads(s) for s in fixture_stream('claude', payload).splitlines()]
        wrong_terminal[-1]['structured_output'] = {'issues': []}
        self.assertFalse(parse_output('claude', '\n'.join(map(json.dumps, wrong_terminal)))['answer_rule_valid'])


    def test_r3_rejected_payload_model_text_only(self):
        accepted = {'issues': []}
        events = [json.loads(s) for s in fixture_stream('claude', accepted, 1).splitlines()]
        events[1]['message']['content'][0]['input'] = {'issues': [issue('SOFTWARE_TEST_raw_only')]}
        events[2]['message']['content'][0]['content'] = 'SOFTWARE_TEST_harness_not_model'
        parsed = parse_output('claude', '\n'.join(map(json.dumps, events)))
        self.assertTrue(parsed['answer_rule_valid'])
        self.assertEqual(parsed['payload'], accepted)
        units = json.dumps(parsed['raw_model_text_units'])
        self.assertIn('SOFTWARE_TEST_raw_only', units)
        self.assertNotIn('SOFTWARE_TEST_harness_not_model', units)

    def test_r2_accept_and_reject(self):
        payload = {'issues': []}
        stream = fixture_stream('codex', payload)
        self.assertTrue(parse_output('codex', stream)['answer_rule_valid'])
        self.assertFalse(parse_output('codex', stream+'{"type":"turn.completed","usage":{}}\n')['answer_rule_valid'])
        self.assertFalse(parse_output('codex', fixture_stream('codex', payload, tool=True))['answer_rule_valid'])
        self.assertFalse(parse_output('codex', stream+'SOFTWARE_TEST malformed\n')['answer_rule_valid'])
        self.assertFalse(parse_output('codex', fixture_stream('codex', {'issues': [], 'extra': 1}))['schema_valid'])
        p = {'decisions': [{'candidate_id': 'SOFTWARE_TEST', 'verdict': 'confirm', 'rationale': 'word '*61}]}
        self.assertFalse(parse_output('codex', fixture_stream('codex', p), VERIFIER_SCHEMA)['schema_valid'])

    def test_statistics_known_values(self):
        self.assertEqual(holm([.01, .04, .03]), [.03, .06, .06])
        x = paired([.25]*15)
        self.assertAlmostEqual(x['estimate_pp'], 25)
        self.assertEqual(x['sign_flip_p'], 2/(2**15))
        self.assertEqual(paired([1, 1e-13])['sign_flip_p'], 1.0)
        self.assertIsNone(x['d_z'])
        self.assertEqual(paired([0]*15)['tost_10_p'], 0)
        self.assertEqual(kappa(['a', 'b'], ['a', 'b'])['kappa'], 1)
        self.assertEqual(rubric(issue('ordinary text', severity='high')), 'material')
        self.assertEqual(rubric(issue('ordinary text', severity='low')), 'nitpick')


    def test_macro_micro_packet_weighting(self):
        r = Results.__new__(Results)
        r.packets = ['SOFTWARE_TEST_a', 'SOFTWARE_TEST_b', 'SOFTWARE_TEST_c']
        values = {'SOFTWARE_TEST_a': {'f1': 1, 'f2': 1}, 'SOFTWARE_TEST_b': {'f3': 0, 'f4': 0, 'f5': 0},
                  'SOFTWARE_TEST_c': {'f6': 1, 'f7': 1, 'f8': 0, 'f9': 0}}
        r.hit = lambda arm, packet, stage, variant: values[packet]
        r.bootstrap_indices = np.array(list(__import__('itertools').product(range(3), repeat=3)))
        result = r.recall_summary('SOFTWARE_TEST', 'discovery', 'primary_allocated')
        self.assertAlmostEqual(result['macro']['mean'], .5)
        self.assertAlmostEqual(result['micro']['fraction'], 4/9)


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='path2_stage2_test_', dir='/tmp')
        self.root = Path(self.temp.name)
        self.ctx = fixture(self.root)
        self.ctx.prepare()

    def tearDown(self):
        self.temp.cleanup()

    def first_call(self):
        return plan(self.ctx.randomization())[0]

    def test_halt_tool_model_sentinel_empty(self):
        c = self.first_call()
        self.ctx.fixture['calls'][c['id']]['tool'] = True
        with self.assertRaises(Halt):
            self.ctx.execute(c, 'SOFTWARE_TEST')
        self.assertTrue(read(self.root/'HALTED.json'))
        self.assertEqual(read(Path(str(self.ctx.paths(c))+'.meta.json'))['status'], 'halted')
        parsed = parse_output('claude', fixture_stream('claude', {'issues': []}))
        self.assertIsNotNone(self.ctx.breach(parsed, 'SOFTWARE_TEST_SENTINEL', ''))
        parsed['reported_models'] = ['claude-fallback']
        self.assertIsNotNone(self.ctx.breach(parsed, '', ''))
        (self.ctx.empty/'SOFTWARE_TEST_changed').write_text('SOFTWARE_TEST')
        self.assertIsNotNone(self.ctx.breach(parse_output('codex', fixture_stream('codex', {'issues': []})), '', ''))

    def test_resume_skips_finished(self):
        c = self.first_call()
        self.ctx.execute(c, 'SOFTWARE_TEST')
        with patch.object(self.ctx, 'fake_output', side_effect=AssertionError('finished call rerun')):
            self.ctx.execute(c, 'SOFTWARE_TEST')

    def test_transport_vs_schema(self):
        c = self.first_call()
        self.ctx.fixture['calls'][c['id']]['attempts'] = [{'transport': True}]
        m = self.ctx.execute(c, 'SOFTWARE_TEST')
        self.assertEqual(len(m['retries']), 1)
        self.assertTrue(m['valid'])
        other = plan(self.ctx.randomization())[1]
        self.ctx.fixture['calls'][other['id']]['payload'] = {'bad_schema': True}
        m = self.ctx.execute(other, 'SOFTWARE_TEST')
        self.assertFalse(m['valid'])
        self.assertEqual(m['retries'], [])
        self.assertEqual(m['status'], 'invalid')
        with patch.object(self.ctx, 'fake_output', side_effect=AssertionError('invalid call rerun')):
            self.ctx.execute(other, 'SOFTWARE_TEST')


    def test_transport_exhaustion_is_resumable(self):
        c = self.first_call()
        prompt = 'SOFTWARE_TEST old transport window'
        mp = Path(str(self.ctx.paths(c))+'.meta.json')
        dump(mp, {'status': 'transport_pending', 'start_utc': '2000-01-01T00:00:00+00:00',
                  'stdin_sha256': sha(prompt), 'retries': []})
        self.ctx.fixture['calls'][c['id']]['attempts'] = [{'transport': True}]
        with self.assertRaises(RuntimeError):
            self.ctx.execute(c, prompt)
        self.assertTrue((self.root/'TRANSPORT_PAUSED.json').exists())
        self.assertFalse((self.root/'HALTED.json').exists())
        resumed = Context(True, self.root)
        self.assertTrue(resumed.execute(c, prompt)['valid'])
        self.assertFalse(resumed.snapshot()['halted'])

    def test_fake_cli_end_to_end(self):
        def command(script, *args):
            result = subprocess.run([sys.executable, '-B', str(CODE/script), *args, '--fake-provider', '--log-root', str(self.root)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout[-1000:]+result.stderr[-4000:])
        command('stage2_run_matrix.py', 'run')
        self.assertEqual(read(self.root/'collection_summary.json')['valid_calls'], 504)
        before = {p.name: sha(p.read_bytes()) for p in (self.root/'raw').glob('*.meta.json')}
        command('stage2_run_matrix.py', 'run')
        self.assertEqual(before, {p.name: sha(p.read_bytes()) for p in (self.root/'raw').glob('*.meta.json')})
        command('stage2_score_outputs.py')
        command('stage2_compute_results.py')
        result = read(self.root/'data/results.json')
        a = result['arm_summary']
        self.assertAlmostEqual(a['mean_A']['discovery_recall']['macro']['mean'], 5/24)
        self.assertAlmostEqual(a['B_cl']['discovery_recall']['macro']['mean'], 2/3)
        self.assertAlmostEqual(a['mean_C']['delivered_recall']['micro']['fraction'], 5/6)
        self.assertAlmostEqual(a['D_cross']['discovery_all_6_patterns']['macro']['mean'], 5/6)
        self.assertEqual(a['B_cl']['false_alarms_per_packet']['discovery']['all_18']['mean'], 1)
        self.assertEqual(a['B_cl']['false_alarms_per_packet']['delivered']['all_18']['mean'], 0)
        self.assertAlmostEqual(result['confirmatory']['mean_B_minus_mean_A']['estimate_pp'], 100*11/24)
        self.assertAlmostEqual(result['confirmatory']['mean_B_minus_mean_A']['holm_p'], 0, places=12)
        self.assertEqual(result['confirmatory']['mean_B_minus_mean_A']['sign_flip_p'], 2/(2**15))
        for w, values in result['net_audit_value']['weights'].items():
            self.assertAlmostEqual(values['F_pairs']['F_same_Claude']['interaction']['mean'], -3/18, places=12)
            self.assertAlmostEqual(values['F_pairs']['F_cross_family']['interaction']['mean'], -3/48, places=12)
        self.assertTrue(result['meta']['SOFTWARE_TEST'])
        self.assertTrue(result['meta']['price_source_missing'])
        self.assertIsNone(a['A_cl']['tokens_per_packet']['with_verifier']['mean']['list_price_usd_unbilled'])
        scored = read(self.root/'data/stage2_scored_records.json')
        self.assertEqual(len(scored['calls']), 504)
        semantic = next(i for i in scored['issues'] if i['fields']['explanation'] == 'SOFTWARE_TEST_SEM')
        self.assertEqual(semantic['final_label'], 'semantic_key_match')
        self.assertEqual(semantic['semantic_flaw_id'], 'F01')
        preexisting = next(i for i in scored['issues'] if i['fields']['explanation'] == 'SOFTWARE_TEST_PREEXISTING')
        self.assertEqual(preexisting['final_label'], 'verified_preexisting_issue')
        self.assertEqual(preexisting['step_b'], {'claude': None, 'codex': None})
        off = next(i for i in scored['issues'] if i['call_id'] == 'P01__S_cl4' and i['fields']['explanation'] == 'SOFTWARE_TEST_fact_1')
        self.assertEqual(off['primary_credit'], [])
        self.assertEqual(off['all_slice_credit'], ['F01'])
        self.assertEqual(off['off_allocation_slice_hits'], ['F01'])
        self.assertEqual(sum(i['final_label'] == 'false_alarm' for i in scored['issues']), 36)
        self.assertEqual(sum(i['final_label'] == 'surface_nitpick' for i in scored['issues']), 36)
        ids = [cid for p in (self.root/'data/key_vault/stage2_candidate_maps').glob('*.json') for cid in read(p)['candidate_map']]
        self.assertEqual(len(ids), len(set(ids)))
        # Coders and verifiers see no call/arm/packet IDs, source issue IDs or answer-key names.
        for p in list((self.root/'coders').glob('*.stdin.txt'))+list((self.root/'raw').glob('*_V*.stdin.txt')):
            text = p.read_text()
            self.assertNotRegex(text, r'\b[PC]\d{2}\b|F_cl[1-4]|S_cx[1-4]|SOFTWARE_TEST_issue|answer_key')
        # The two moment implementations must agree on the same source sample.
        r = Results(self.root/'data', self.root)
        arrays = [r.full_tensor(p) for p in r.packets]
        r.bootstrap_indices = np.array([np.arange(15)])
        self.assertTrue(np.allclose(r.moments(arrays), r.fast_mom_bootstrap(arrays)[0], atol=1e-12))


if __name__ == '__main__':
    unittest.main(verbosity=2)
