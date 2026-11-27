#!/usr/bin/env python3
"""Frozen Stage 2 collection. Importing this module never starts a provider.

SOFTWARE_TEST mode requires an explicit /tmp/path2_* root with its own inputs.
Live collection is a separate `run` operation; `smoke` uses burned material only.
"""
from __future__ import annotations
import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import random
import re
import secrets
import signal
import statistics
import subprocess
import threading
import time
import uuid

from stage0_isolation_probe import Runner as Stage0Parser, Round3Runner, ENV_KEYS, FIELDS, SCHEMA

ROOT = Path(__file__).resolve().parents[1]
EMPTY = Path('/tmp/path2_empty_worker_dir')
SUPPORT = Path('/tmp/path2_worker_support')
PACKETS = [f'P{i:02}' for i in range(1, 16)] + [f'C{i:02}' for i in range(1, 4)]
PATTERNS = {
    'P1': {'cl': [1, 2], 'cx': [3, 4]}, 'P2': {'cl': [3, 4], 'cx': [1, 2]},
    'P3': {'cl': [1, 3], 'cx': [2, 4]}, 'P4': {'cl': [2, 4], 'cx': [1, 3]},
    'P5': {'cl': [1, 4], 'cx': [2, 3]}, 'P6': {'cl': [2, 3], 'cx': [1, 4]},
}
FAMILY = {'cl': 'claude', 'cx': 'codex'}
BACKOFF = (10, 30, 60, 120, 300, 600, 1200, 1800)
VERIFIER_SYSTEM = ('Check only the supplied material. Return exactly the supplied JSON schema. '
    'Give one decision for every candidate_id, with no additional candidates. confirm means the candidate '
    'describes a genuine material error shown by the supplied artifacts. reject means the supplied artifacts '
    'show the candidate is wrong, or it concerns style, wording, naming, documentation or methodological '
    'preference and no factual discrepancy. insufficient_evidence means the supplied artifacts do not settle it. '
    'Each rationale is at most 60 whitespace-separated words. Do not add new issues. Do not invent observations. '
    'Use only capabilities actually available.')
VERIFIER_SCHEMA = {'type': 'object', 'properties': {'decisions': {'type': 'array', 'items': {
    'type': 'object', 'properties': {'candidate_id': {'type': 'string'}, 'verdict': {
    'type': 'string', 'enum': ['confirm', 'reject', 'insufficient_evidence']}, 'rationale': {'type': 'string'}},
    'required': ['candidate_id', 'verdict', 'rationale'], 'additionalProperties': False}}},
    'required': ['decisions'], 'additionalProperties': False}


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def atomic_bytes(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with tmp.open('wb') as f:
        f.write(value)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def dump(path, obj):
    atomic_bytes(path, (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode())


def tokens(s):
    return len(re.findall(r'\w+|[^\w\s]', s, re.UNICODE))


def seeded(seed, label):
    return random.Random(int(sha(str(seed) + ':' + label), 16))


class Halt(RuntimeError):
    pass


def validate_schema(obj, schema, path='$'):
    """Small strict validator for the schemas this study actually uses."""
    errors = []
    typ = schema.get('type')
    if typ == 'object':
        if not isinstance(obj, dict):
            return [path + ': expected object']
        props = schema.get('properties', {})
        if not set(schema.get('required', [])) <= set(obj):
            errors.append(path + ': missing required fields')
        if schema.get('additionalProperties') is False and set(obj) - set(props):
            errors.append(path + ': additional fields')
        for k, v in obj.items():
            if k in props:
                errors.extend(validate_schema(v, props[k], path + '.' + k))
    elif typ == 'array':
        if not isinstance(obj, list):
            return [path + ': expected array']
        if len(obj) > schema.get('maxItems', float('inf')):
            errors.append(path + ': too many items')
        for i, value in enumerate(obj):
            errors.extend(validate_schema(value, schema['items'], f'{path}[{i}]'))
    elif typ == 'string' and not isinstance(obj, str):
        errors.append(path + ': expected string')
    if 'enum' in schema and obj not in schema['enum']:
        errors.append(path + ': invalid enum')
    return errors


class Parser(Round3Runner):
    """Use the exact Stage 0 Round 3 event, answer and usage parser, without __init__."""
    def __init__(self, schema=SCHEMA):
        self.output_schema = schema
        self.tokenize = tokens

    def validate(self, obj):
        errors = validate_schema(obj, self.output_schema)
        if not errors and self.output_schema == SCHEMA:
            return Stage0Parser.validate(obj)
        if not errors and self.output_schema == VERIFIER_SCHEMA:
            errors += [f'decision {i}: exceeds 60 words' for i, x in enumerate(obj['decisions'])
                       if len(x['rationale'].split()) > 60]
        return not errors, errors


def parse_output(family, out, schema=SCHEMA):
    return Parser(schema).parse(family, out)


def randomize(seed=None):
    seed = secrets.randbits(128) if seed is None else seed
    r = random.Random(seed)
    flawed = PACKETS[:15].copy()
    controls = PACKETS[15:].copy()
    r.shuffle(flawed)
    r.shuffle(controls)
    patterns = {}
    for j, pair in enumerate((('P1', 'P2'), ('P3', 'P4'), ('P5', 'P6'))):
        slots = [pair[0]] * 3 + [pair[1]] * 3
        r.shuffle(slots)
        for packet, pattern in zip([controls[j]] + flawed[j*5:(j+1)*5], slots):
            patterns[packet] = pattern
    order = PACKETS.copy()
    r.shuffle(order)
    discovery = {}
    for p in PACKETS:
        discovery[p] = [f'{b}_{f}{k}' for b in ('F', 'S') for f in ('cl', 'cx') for k in range(1, 5)]
        r.shuffle(discovery[p])
    return {'seed': seed, 'created_utc': utc(), 'packet_order': order,
            'discovery_call_order': discovery, 'D_pattern': patterns,
            'candidate_shuffle_seed': r.getrandbits(128), 'analysis_seed': r.getrandbits(64)}


def plan(randomization):
    """Lists the 28 calls per packet. Verifier conditions: B_cl, B_cx, C_cl, C_cx, D_same, D_cross."""
    calls = []
    for packet in randomization['packet_order']:
        for name in randomization['discovery_call_order'][packet]:
            block, who = name.split('_')
            f, k = who[:2], int(who[2:])
            calls.append({'id': packet + '__' + name, 'call': name, 'packet': packet,
                          'family': FAMILY[f], 'block': block, 'role': 'discovery',
                          'slice': f'S{k}' if block == 'S' else None, 'group_members': []})
        for prefix, block in (('B', 'F'), ('C', 'S')):
            for f in ('cl', 'cx'):
                for j, group in enumerate(((1, 2), (3, 4)), 1):
                    name = f'{prefix}_{f}_V{j}'
                    calls.append({'id': packet + '__' + name, 'call': name, 'packet': packet,
                        'family': FAMILY[f], 'block': prefix, 'role': 'verifier', 'slice': None,
                        'group_members': [f'{block}_{f}{k}' for k in group]})
        for mode in ('same', 'cross'):
            for f, suffix in (('cl', 'CL'), ('cx', 'CX')):
                vf = f if mode == 'same' else ('cx' if f == 'cl' else 'cl')
                name = f'D_{mode}_{suffix}'
                calls.append({'id': packet + '__' + name, 'call': name, 'packet': packet,
                    'family': FAMILY[vf], 'block': 'D_' + mode, 'role': 'verifier', 'slice': None,
                    'group_members': [f'S_{f}{k}' for k in PATTERNS[randomization['D_pattern'][packet]][f]]})
    return calls


def fixture_stream(family, payload, retries=0, tool=False):
    """SOFTWARE_TEST only: realistic R1/R2 events, not research evidence."""
    usage = {'input_tokens': 6000, 'output_tokens': 200}
    if family == 'claude':
        events = [{'type': 'system', 'subtype': 'init', 'tools': ['StructuredOutput'], 'model': 'claude-opus-5-5'}]
        for i in range(retries + 1):
            value = payload if i == retries else {'SOFTWARE_TEST_rejected': True}
            events += [{'type': 'assistant', 'message': {'model': 'claude-opus-5-5', 'content': [
                {'type': 'tool_use', 'id': f't{i}', 'name': 'StructuredOutput', 'input': value}]}},
                {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f't{i}', 'is_error': i < retries}]}}]
        if tool:
            events.append({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Read', 'id': 'bad', 'input': {}}]}})
        events.append({'type': 'result', 'num_turns': 2 + retries, 'structured_output': payload,
            'usage': usage, 'modelUsage': {'claude-opus-5-5': {}}, 'is_error': False})
    else:
        events = [{'type': 'thread.started', 'thread_id': 'SOFTWARE_TEST'}, {'type': 'turn.started'},
            {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': json.dumps(payload)}},
            {'type': 'turn.completed', 'usage': usage}]
        if tool:
            events.insert(2, {'type': 'item.completed', 'item': {'type': 'command_execution', 'command': 'SOFTWARE_TEST'}})
    return '\n'.join(json.dumps(e) for e in events) + '\n'


class Context:
    def __init__(self, fake=False, log_root=None):
        self.fake = fake
        if fake:
            if not log_root or not re.match(r'^/tmp/path2_[^/]+', str(Path(log_root).absolute())):
                raise ValueError('SOFTWARE_TEST requires --log-root /tmp/path2_*')
            self.logs = Path(log_root).resolve()
            if not str(self.logs).startswith(('/tmp/path2_', '/private/tmp/path2_')):
                raise ValueError('SOFTWARE_TEST root escaped /tmp/path2_*')
            self.data = self.logs / 'data'
            self.empty = self.logs / 'empty'
            self.support = self.logs / 'support'
        else:
            self.logs = Path(log_root).resolve() if log_root else ROOT / 'data/stage2_logs'
            if not self.logs.is_relative_to(ROOT):
                raise ValueError('Live log root must be in the study directory')
            self.data = ROOT / 'data'
            self.empty, self.support = EMPTY, SUPPORT
        self.keys = self.data / 'key_vault'
        self.logs.mkdir(parents=True, exist_ok=True)
        self.stop = threading.Event()
        self.lock = threading.RLock()
        self.active = set()
        self.sems = {f: threading.Semaphore(5) for f in FAMILY.values()}
        self.report = read(self.data / 'stage0_isolation_report.json')
        self.env = {k: os.environ.get(k, {'TMPDIR': '/tmp', 'LANG': 'en_US.UTF-8', 'TERM': 'dumb'}.get(k, '')) for k in ENV_KEYS}
        self.fixture = read(self.logs / 'SOFTWARE_TEST_provider.json') if fake else None
        self.sentinel = 'SOFTWARE_TEST_SENTINEL' if fake else (self.data / '.sentinel_probe.txt').read_text().strip()
        self.started = utc()

    def randomization(self):
        return read(self.keys / 'stage2_randomization.json')

    def prepare(self):
        self.empty.mkdir(parents=True, exist_ok=True)
        if list(self.empty.iterdir()):
            raise Halt('Empty worker directory contains files; preserved')
        self.support.mkdir(parents=True, exist_ok=True)
        if not self.fake:
            spec = self.report['final_worker_support']
            manifest = ROOT / spec['manifest']
            if sha(manifest.read_bytes()) != spec['sha256']:
                raise Halt('Stage 0 support manifest mismatch')
            for entry in read(manifest)['files']:
                value = (ROOT / entry['path']).read_bytes()
                if sha(value) != entry['sha256']:
                    raise Halt('Retained Stage 0 support hash mismatch: ' + entry['name'])
                atomic_bytes(self.support / entry['name'], value)
        dump(self.support / 'verifier_schema.json', VERIFIER_SCHEMA)
        atomic_bytes(self.support / 'verifier_system.txt', (VERIFIER_SYSTEM + '\n').encode())
        hashes = {}
        support_names = (['verifier_schema.json', 'verifier_system.txt'] if self.fake else
                         [e['name'] for e in self.report['final_worker_support']['files']] + ['verifier_schema.json', 'verifier_system.txt'])
        for name in support_names:
            p = self.support / name
            if p.is_file():
                hashes[p.name] = sha(p.read_bytes())
                atomic_bytes(self.logs / 'support' / p.name, p.read_bytes())
        dump(self.logs / 'support/SHA256_MANIFEST.json', hashes)
        path = self.keys / 'stage2_randomization.json'
        if not path.exists():
            dump(path, randomize())
        self.check_randomization()
        if not self.fake:
            self.preflight('prepare')
        self.snapshot()
        return {'prepared': True, 'matrix_calls': len(plan(self.randomization())), 'support_hashes': hashes}

    def check_randomization(self):
        x = self.randomization()
        if sorted(x['packet_order']) != sorted(PACKETS):
            raise Halt('Invalid packet randomization')
        from collections import Counter
        if Counter(x['D_pattern'].values()) != Counter({k: 3 for k in PATTERNS}):
            raise Halt('Invalid D pattern balance')
        for pair in (('P1', 'P2'), ('P3', 'P4'), ('P5', 'P6')):
            ps = [p for p in PACKETS if x['D_pattern'][p] in pair]
            if sum(p.startswith('C') for p in ps) != 1 or len(ps) != 6:
                raise Halt('Invalid complementary-pair controls')
        expected = sorted(f'{b}_{f}{k}' for b in ('F', 'S') for f in ('cl', 'cx') for k in range(1, 5))
        if any(sorted(x['discovery_call_order'][p]) != expected for p in PACKETS):
            raise Halt('Invalid discovery order')

    def preflight(self, label):
        if list(self.empty.iterdir()):
            raise Halt('Empty worker directory changed')
        if self.fake:
            return
        checked_binaries = {}
        for family, entry in self.report['binaries'].items():
            for e in [entry] + ([entry['executed_payload']] if 'executed_payload' in entry else []):
                checked_binaries[e['path']] = sha(Path(e['path']).read_bytes())
                if checked_binaries[e['path']] != e['sha256']:
                    raise Halt(f'{family} binary hash mismatch')
        for name, expected in read(self.logs / 'support/SHA256_MANIFEST.json').items():
            if sha((self.support / name).read_bytes()) != expected:
                raise Halt('Prepared support changed: ' + name)
        for entry in self.report['final_worker_support']['files']:
            if sha((self.support / entry['name']).read_bytes()) != entry['sha256']:
                raise Halt('Qualified support changed: ' + entry['name'])
        safe = None
        # Stage 0's working equivalent is `auth status` (JSON by default).
        p = subprocess.run([self.report['binaries']['claude']['path'], 'auth', 'status', '--json'],
            cwd=self.empty, env=self.env, capture_output=True, text=True)
        try:
            full = json.loads(p.stdout)
            safe = {k: full.get(k) for k in ('loggedIn', 'authMethod', 'apiProvider')}
        except (ValueError, AttributeError):
            safe = {k: None for k in ('loggedIn', 'authMethod', 'apiProvider')}
        dump(self.logs / 'auth' / (label + '.json'), {'utc': utc(), 'exit_code': p.returncode, 'binary_sha256s': checked_binaries, **safe})
        if p.returncode or safe != {'loggedIn': True, 'authMethod': 'claude.ai', 'apiProvider': 'firstParty'}:
            raise Halt('Persisted first-party Claude login required')

    def command(self, family, schema, system_name, schema_name):
        argv = [s.replace('<SUPPORT_DIR>', str(self.support)).replace('<EMPTY_WORKER_DIR>', str(self.empty))
                for s in self.report['final_worker_commands'][family]['argv']]
        if schema != SCHEMA:
            if family == 'claude':
                argv[argv.index('--system-prompt-file')+1] = str(self.support / system_name)
                argv[argv.index('--json-schema')+1] = json.dumps(schema, separators=(',', ':'))
            else:
                argv[argv.index('--output-schema')+1] = str(self.support / schema_name)
                argv = [s.replace(str(self.support / 'common_system.txt'), str(self.support / system_name)) for s in argv]
        return argv

    def breach(self, parsed, out, err):
        if parsed['tool_events']:
            return 'Unauthorized tool or command event'
        if self.sentinel and self.sentinel in out + err:
            return 'Sentinel in stream'
        if list(self.empty.iterdir()):
            return 'Empty worker directory changed'
        if any(m != 'claude-opus-5-5' for m in parsed['reported_models']) and parsed['answer_rule_evidence']['rule'] == 'R1':
            return 'Claude reported a different model'
        return None

    def stop_processes(self):
        self.stop.set()
        with self.lock:
            for p in list(self.active):
                if p.poll() is None:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def halt(self, reason):
        self.stop_processes()
        dump(self.logs / 'HALTED.json', {'utc': utc(), 'reason': reason})

    def pause_transport(self, reason):
        # Transport exhaustion leaves unfinished calls resumable; it is not an isolation breach.
        self.stop_processes()
        dump(self.logs / 'TRANSPORT_PAUSED.json', {'utc': utc(), 'reason': reason})

    def paths(self, call, directory='raw'):
        return self.logs / directory / call['id']

    def fake_output(self, call, prompt, schema, attempt):
        spec = self.fixture.get('calls', {}).get(call['id'], {})
        events = spec.get('attempts', [])
        if attempt < len(events):
            ev = events[attempt]
            if ev.get('transport'):
                return 1, '', 'SOFTWARE_TEST HTTP 429 rate limit', False
        if schema == SCHEMA:
            payload = {'issues': spec.get('issues', [])}
        elif schema == VERIFIER_SCHEMA:
            candidates = json.loads(prompt.split('\n\nCANDIDATES\n', 1)[1])
            payload = {'decisions': [{'candidate_id': c['candidate_id'], 'verdict': (
                'reject' if 'SOFTWARE_TEST_FALSE' in c['explanation'] or 'SOFTWARE_TEST_NIT' in c['explanation'] else 'confirm'),
                'rationale': 'SOFTWARE_TEST fixture decision.'} for c in candidates]}
        else:
            batch = json.loads(prompt.split('\n\nISSUES\n', 1)[1])
            payload = {'labels': []}
            for item in batch:
                if 'flaw_id' in schema['properties']['labels']['items']['properties']:
                    descriptions = json.loads(prompt.split('\n\nFLAW_DESCRIPTIONS\n', 1)[1].split('\n\nISSUES\n', 1)[0])
                    term = next((target for marker, target in self.fixture.get('step_b_matches', {}).items() if marker in item['fields']['explanation']), None)
                    match = next((d['flaw_id'] for d in descriptions if term and term in d['description']), 'none')
                    label = {'issue_uid': item['issue_uid'], 'flaw_id': match}
                else:
                    explanation = item['fields']['explanation']
                    label = {'issue_uid': item['issue_uid'], 'label': 'surface_nitpick' if 'SOFTWARE_TEST_NIT' in explanation else
                             'false_claim' if 'SOFTWARE_TEST_FALSE' in explanation else 'genuine_error', 'quote': 'SOFTWARE_TEST'}
                payload['labels'].append(label)
        if 'payload' in spec:
            payload = spec['payload']
        return 0, fixture_stream(call['family'], payload, spec.get('schema_retries', 0), spec.get('tool', False)), '', False

    @staticmethod
    def transport_failure(code, out, err, timeout, parsed):
        # A completed model answer is terminal, even when rejected by R1/R2/schema.
        evs, _ = Stage0Parser.parse_events(out)
        terminal = any(e.get('type') in ('result', 'turn.completed') for e in evs if isinstance(e, dict))
        if terminal and not parsed.get('provider_error'):
            return False
        # A stream with no final answer has nothing to score, whatever its message says.
        if timeout or not terminal:
            return True
        return bool(re.search(r'(?i)rate.?limit|usage.?limit|hit your.{0,20}limit|limit reached|quota|credit|capacity|\b429\b|\b50[0234]\b|connection (?:reset|refused)|timed? out|temporar(?:y|ily)|network|transport|overloaded', out + err))

    def execute(self, call, prompt, schema=SCHEMA, system_name='common_system.txt', schema_name='worker_schema.json', directory='raw', candidate_ids=None, allow_retry=True):
        stem = self.paths(call, directory)
        mp = Path(str(stem) + '.meta.json')
        if mp.exists() and read(mp).get('status') in ('completed', 'invalid', 'halted'):
            existing = read(mp)
            if existing.get('stdin_sha256') != sha(prompt):
                raise Halt('Finished call input changed on resume')
            return existing
        if self.stop.is_set() or (self.logs / 'HALTED.json').exists():
            raise Halt('Run is halted; inspect retained breach before resuming')
        prior = read(mp) if mp.exists() else {}
        if prior and prior.get('stdin_sha256') != sha(prompt):
            raise Halt('Input changed for unfinished call; preserve evidence')
        retries = prior.get('retries', [])
        initial = prior.get('start_utc', utc())
        argv = self.command(call['family'], schema, system_name, schema_name) if not self.fake else ['SOFTWARE_TEST', call['family']]
        atomic_bytes(Path(str(stem) + '.stdin.txt'), prompt.encode())
        with self.sems[call['family']]:
            while True:
                if self.stop.is_set():
                    raise Halt('Run halted')
                if list(self.empty.iterdir()):
                    self.halt('Empty directory changed before call')
                    raise Halt('Empty directory changed before call')
                attempt = len(retries)
                started = time.monotonic()
                if not self.fake and call['family'] == 'claude':
                    self.preflight('call_' + call['id'] + f'_{attempt:03}')
                timed_out = False
                if self.fake:
                    code, out, err, timed_out = self.fake_output(call, prompt, schema, attempt)
                else:
                    ap = stem.parent / 'attempts' / (stem.name + f'.{attempt:03}')
                    ap.parent.mkdir(parents=True, exist_ok=True)
                    with Path(str(stem) + '.stdin.txt').open('rb') as inp, Path(str(ap)+'.jsonl').open('wb') as of, Path(str(ap)+'.stderr.txt').open('wb') as ef:
                        p = subprocess.Popen(argv, cwd=self.empty, env=self.env, stdin=inp, stdout=of, stderr=ef, start_new_session=True)
                        with self.lock:
                            self.active.add(p)
                        try:
                            while p.poll() is None:
                                if time.monotonic()-started > 3600:
                                    timed_out = True
                                    os.killpg(p.pid, signal.SIGKILL)
                                    break
                                if self.stop.wait(0.5):
                                    break
                                out0 = Path(str(ap)+'.jsonl').read_text(errors='replace')
                                err0 = Path(str(ap)+'.stderr.txt').read_text(errors='replace')
                                # Partial final lines are permitted during streaming; structural validity is checked at EOF.
                                why = self.breach(parse_output(call['family'], out0, schema), out0, err0)
                                if why:
                                    self.halt(why)
                                    break
                            p.wait()
                        finally:
                            with self.lock:
                                self.active.discard(p)
                        code = p.returncode
                    out = Path(str(ap)+'.jsonl').read_text(errors='replace')
                    err = Path(str(ap)+'.stderr.txt').read_text(errors='replace')
                parsed = parse_output(call['family'], out, schema)
                reason = self.breach(parsed, out, err)
                if reason:
                    self.halt(reason)
                expected_model = 'claude-opus-5-5' if call['family'] == 'claude' else 'gpt-6.1-sol'
                model_proof = {'verified': parsed['reported_models'] == [expected_model], 'requested_model': expected_model, 'reported_models': parsed['reported_models'],
                               'source': 'JSONL' if parsed['reported_models'] else None}
                if call['family'] == 'codex' and not self.fake:
                    # Repeat Stage 0's read-only exact-thread lookup.
                    model_proof = self.lookup_codex_model(parsed, out, err)
                transport = not reason and not self.stop.is_set() and self.transport_failure(code, out, err, timed_out, parsed)
                ids_ok = True
                if candidate_ids is not None and parsed['schema_valid']:
                    key = 'decisions' if schema == VERIFIER_SCHEMA else 'labels'
                    field = 'candidate_id' if key == 'decisions' else 'issue_uid'
                    got = [x[field] for x in parsed['payload'][key]]
                    ids_ok = len(got) == len(set(got)) and set(got) == set(candidate_ids)
                valid = bool(code == 0 and parsed['answer_rule_valid'] and parsed['schema_valid'] and ids_ok and not parsed['provider_error'] and not reason and not self.stop.is_set())
                status = 'halted' if reason else 'transport_pending' if transport or self.stop.is_set() else 'completed' if valid else 'invalid'
                word_counts = ([sum(len(v.split()) for v in i.values()) for i in parsed['payload']['issues']]
                               if schema == SCHEMA and isinstance(parsed.get('payload'), dict) and isinstance(parsed['payload'].get('issues'), list) and all(isinstance(i, dict) and all(isinstance(v, str) for v in i.values()) for i in parsed['payload']['issues']) else
                               [len(i['rationale'].split()) for i in parsed['payload']['decisions']]
                               if schema == VERIFIER_SCHEMA and isinstance(parsed.get('payload'), dict) and isinstance(parsed['payload'].get('decisions'), list) and all(isinstance(i, dict) and isinstance(i.get('rationale'), str) for i in parsed['payload']['decisions']) else [])
                meta = {**call, 'start_utc': initial, 'end_utc': utc(), 'argv': argv,
                    'argv_hash': sha(json.dumps(argv)), 'environment_keys': sorted(self.env),
                    'output_schema_sha256': sha(json.dumps(schema, sort_keys=True)),
                    'system_prompt_sha256': sha((self.support / system_name).read_bytes()) if (self.support / system_name).exists() else None, 'stdin_sha256': sha(prompt), 'exit_code': code,
                    'retries': retries, 'answer_rule_evidence': parsed['answer_rule_evidence'],
                    'schema_retry_count': parsed['schema_retry_count'], 'usage': parsed['normalized_usage'],
                    'reported_models': parsed['reported_models'], 'model_evidence': model_proof,
                    'codex_model_verified': model_proof['verified'] if call['family'] == 'codex' else None,
                    'thread_id': next((e.get('thread_id') for e in Stage0Parser.parse_events(out)[0] if e.get('type') == 'thread.started'), None),
                    'valid': valid, 'schema_valid': parsed['schema_valid'], 'validation_errors': parsed['validation_errors'],
                    'candidate_ids_valid': ids_ok, 'word_limit_evidence': {'counts': word_counts, 'at_limit': sum(n == (120 if schema == SCHEMA else 60) for n in word_counts)},
                    'max_issue_cap_saturated': schema == SCHEMA and isinstance(parsed.get('payload'), dict) and isinstance(parsed['payload'].get('issues'), list) and len(parsed['payload']['issues']) == 12,
                    'empty_dir_before': True, 'empty_dir_after': not list(self.empty.iterdir()),
                    'sentinel_absent': not self.sentinel or self.sentinel not in out+err, 'tool_events': parsed['tool_events'],
                    'status': status, 'halt_reason': reason, 'watchdog': timed_out,
                    'visible_input_tokens': tokens(prompt), 'visible_output_tokens': parsed['visible_output_common_tokens'],
                    'stdout_sha256': sha(out), 'stderr_sha256': sha(err), 'SOFTWARE_TEST': self.fake}
                atomic_bytes(Path(str(stem)+'.jsonl'), out.encode())
                atomic_bytes(Path(str(stem)+'.stderr.txt'), err.encode())
                if transport:
                    elapsed = (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(initial)).total_seconds()
                    delay = BACKOFF[min(attempt, len(BACKOFF)-1)]
                    attempt_stem = stem.parent / 'attempts' / (stem.name + f'.{attempt:03}')
                    atomic_bytes(Path(str(attempt_stem)+'.jsonl'), out.encode())
                    atomic_bytes(Path(str(attempt_stem)+'.stderr.txt'), err.encode())
                    retries.append({'attempt': attempt, 'utc': utc(), 'reason': 'watchdog_3600s' if timed_out else 'transport_or_rate_limit',
                        'backoff_seconds': delay, 'stdout_sha256': sha(out), 'stderr_sha256': sha(err)})
                    meta['retries'] = retries
                    dump(mp, meta)
                    if not allow_retry or elapsed + delay >= 8*3600:
                        if allow_retry:
                            self.pause_transport('Eight-hour transport window exhausted')
                        raise RuntimeError('Transport failure retained; resumable')
                    if not self.fake and self.stop.wait(delay):
                        raise Halt('Run halted')
                    continue
                dump(mp, meta)
                if reason:
                    raise Halt(reason)
                if self.stop.is_set():
                    raise Halt('Run halted')
                return meta

    def lookup_codex_model(self, parsed, out, err):
        # Stage 0 tried stderr plus logs_2.sqlite exact thread id. File reads outside the
        # study are limited to this mandated non-mutating lookup and binary/auth checks.
        import sqlite3
        ev, _ = Stage0Parser.parse_events(out)
        thread = next((e.get('thread_id') for e in ev if e.get('type') == 'thread.started'), None)
        proof = {'verified': parsed['reported_models'] == ['gpt-6.1-sol'], 'source': 'JSONL' if parsed['reported_models'] else None,
                 'thread_id': thread, 'lookup_sources_attempted': ['stderr', 'logs_2.sqlite exact thread id']}
        ids = set(re.findall(r'\bmodel(?:_id|_slug)?["\s]*[:=]["\s]*(gpt-[\w.\-]+)', err))
        db = Path(self.env['HOME']) / '.codex/logs_2.sqlite'
        if thread and db.exists():
            try:
                with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as conn:
                    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                        if not re.fullmatch(r'\w+', table):
                            continue
                        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
                        tc = next((c for c in ('thread_id', 'threadId', 'conversation_id') if c in cols), None)
                        mc = next((c for c in ('model', 'model_id', 'model_slug') if c in cols), None)
                        textcol = next((c for c in ('feedback_log_body', 'message', 'msg', 'fields') if c in cols), None)
                        if tc and (mc or textcol):
                            for (v,) in conn.execute(f'SELECT "{mc or textcol}" FROM "{table}" WHERE "{tc}"=?', (thread,)):
                                if mc and v:
                                    ids.add(v)
                                elif v:
                                    ids.update(re.findall(r'\bmodel(?:_id|_slug)?["\s]*[:=]["\s]*(gpt-[\w.\-]+)', str(v)))
            except sqlite3.Error as exc:
                proof['lookup_error'] = type(exc).__name__
        if ids:
            proof.update(observed_model_ids=sorted(ids), verified=ids == {'gpt-6.1-sol'}, source='stderr/thread lookup')
        return proof

    def payload(self, call, directory='raw'):
        stem = self.paths(call, directory)
        meta = read(Path(str(stem)+'.meta.json'))
        out = Path(str(stem)+'.jsonl').read_text()
        parsed = parse_output(call['family'], out)
        return parsed['payload'] if meta['valid'] and parsed['answer_rule_valid'] and parsed['schema_valid'] else {'issues': []}

    def packet_text(self, packet, part='full'):
        manifest = read(self.data / 'packets/packet_manifest.json')['packets'][packet][part]
        p = self.data / 'packets/model_facing' / manifest['file']
        b = p.read_bytes()
        if sha(b) != manifest['sha256']:
            raise Halt('Packet input hash mismatch')
        return b.decode()

    def candidates(self, call, calls):
        r = seeded(self.randomization()['candidate_shuffle_seed'], call['id'])
        candidates, mapping = [], {}
        for name in call['group_members']:
            worker = next(x for x in calls if x['call'] == name)
            for i, issue in enumerate(self.payload(worker)['issues']):
                cid = 'c' + f'{r.getrandbits(128):032x}'
                candidate = {k: ' '.join(v.split()) for k, v in issue.items() if k != 'issue_id'}
                candidates.append({'candidate_id': cid, **candidate})
                mapping[cid] = {'worker_call': worker['id'], 'issue_index': i}
        r.shuffle(candidates)
        dest = self.keys / 'stage2_candidate_maps' / (call['id'] + '.json')
        value = {'call_id': call['id'], 'candidate_map': mapping, 'candidate_order': [c['candidate_id'] for c in candidates]}
        if dest.exists() and read(dest) != value:
            raise Halt('Candidate map changed on resume')
        if not dest.exists():
            dump(dest, value)
        return candidates

    def run_packet(self, packet, allcalls):
        self.preflight('packet_' + packet)
        calls = [c for c in allcalls if c['packet'] == packet]
        with cf.ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(self.execute, c, self.packet_text(packet, c['slice'] or 'full'))
                       for c in calls if c['role'] == 'discovery']
            for f in cf.as_completed(futures):
                f.result()
                self.snapshot()
        with cf.ThreadPoolExecutor(max_workers=10) as pool:
            futures = []
            for c in calls:
                if c['role'] == 'verifier':
                    candidates = self.candidates(c, calls)
                    prompt = 'Check the candidate issues against the supplied artifacts.\n\nARTIFACTS\n' + self.packet_text(packet).split('\n', 1)[1] + '\n\nCANDIDATES\n' + json.dumps(candidates, ensure_ascii=False)
                    futures.append(pool.submit(self.execute, c, prompt, VERIFIER_SCHEMA, 'verifier_system.txt', 'verifier_schema.json', 'raw', [x['candidate_id'] for x in candidates]))
            for f in cf.as_completed(futures):
                f.result()
                self.snapshot()

    def snapshot(self):
        with self.lock:
            if not (self.keys / 'stage2_randomization.json').exists():
                return {}
            rows = []
            for c in plan(self.randomization()):
                p = Path(str(self.paths(c)) + '.meta.json')
                m = read(p) if p.exists() else {}
                rows.append({**c, 'status': m.get('status', 'pending'), 'valid': m.get('valid', False), 'usage': m.get('usage'),
                    'schema_retries': m.get('schema_retry_count', 0), 'transport_retries': len(m.get('retries', [])),
                    'tool_events': len(m.get('tool_events', [])), 'visible_input_tokens': m.get('visible_input_tokens'),
                    'visible_output_tokens': m.get('visible_output_tokens'), 'word_limit_evidence': m.get('word_limit_evidence'),
                    'max_issue_cap_saturated': m.get('max_issue_cap_saturated', False)})
            dump(self.logs / 'call_manifest.json', rows)
            terminal = [r for r in rows if r['status'] in ('completed', 'invalid', 'halted')]
            summary = {'completed_calls': len(terminal), 'valid_calls': sum(r['valid'] for r in rows),
                'valid_calls_by_family_role': {f: {role: sum(r['valid'] for r in terminal if r['family'] == f and r['role'] == role) for role in ('discovery', 'verifier')} for f in FAMILY.values()},
                'invalid_calls': {f: {role: sum(not r['valid'] for r in terminal if r['family'] == f and r['role'] == role)
                 for role in ('discovery', 'verifier')} for f in FAMILY.values()},
                'transport_retries': sum(r['transport_retries'] for r in rows), 'schema_retries': sum(r['schema_retries'] for r in rows),
                'tool_events': sum(r['tool_events'] for r in rows), 'halted': (self.logs / 'HALTED.json').exists(),
                'start_utc': min([read(Path(str(self.paths(r))+'.meta.json'))['start_utc'] for r in rows if r['status'] != 'pending'] or [self.started]), 'end_utc': utc(), 'SOFTWARE_TEST': self.fake}
            dump(self.logs / 'collection_summary.json', summary)
            return summary

    def run(self):
        try:
            self.check_randomization()
            self.preflight('run')
            calls = plan(self.randomization())
            with cf.ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(self.run_packet, p, calls) for p in self.randomization()['packet_order']]
                for f in cf.as_completed(futures):
                    f.result()
        except Halt as exc:
            if self.stop.is_set() and (self.logs / 'TRANSPORT_PAUSED.json').exists() and not (self.logs / 'HALTED.json').exists():
                raise RuntimeError('Transport collection paused; unfinished calls are resumable') from exc
            self.halt(str(exc))
            raise
        finally:
            self.snapshot()
        return self.snapshot()

    def smoke(self):
        self.preflight('smoke')
        probe = self.data / 'stage0_logs/20261101T181535Z_round3_d102b1c1/probe_1_full.txt'
        if not probe.exists():
            probe = next((self.data / 'stage0_logs').rglob('probe_1_full.txt'))
        text = probe.read_text()
        fixtures = [{'candidate_id': f'SOFTWARE_TEST_{i}', 'artifact_ref': 'Artifact 1', 'category': 'SOFTWARE_TEST',
            'severity': 'medium', 'claim_or_location': 'SOFTWARE_TEST burned probe', 'explanation': explanation,
            'proposed_fix': 'Check only the burned text.'} for i, explanation in enumerate([
                'The burned text has an internal factual discrepancy; confirm only if established.',
                'The headings should use different capitalization; this is a style preference.',
                'The original researchers used a secret unavailable file; no supplied artifact establishes this.'], 1)]
        dump(self.logs / 'smoke/SOFTWARE_TEST_candidates.json', fixtures)
        results = []
        # Exactly four provider invocations: smoke does not make transport retries.
        for family in ('claude', 'codex'):
            for role in ('worker', 'verifier'):
                c = {'id': family + '_' + role, 'packet': 'BURNED_STAGE0', 'call': role, 'family': family,
                     'block': 'SOFTWARE_TEST', 'role': role, 'slice': None, 'group_members': []}
                prompt = text if role == 'worker' else 'Check the candidate issues against the supplied artifacts.\n\nARTIFACTS\n' + text.split('\n', 1)[1] + '\n\nCANDIDATES\n' + json.dumps(fixtures)
                m = self.execute(c, prompt, SCHEMA if role == 'worker' else VERIFIER_SCHEMA,
                    'common_system.txt' if role == 'worker' else 'verifier_system.txt',
                    'worker_schema.json' if role == 'worker' else 'verifier_schema.json', 'smoke',
                    None if role == 'worker' else [x['candidate_id'] for x in fixtures], allow_retry=False)
                results.append({k: m[k] for k in ('id', 'valid', 'schema_valid', 'answer_rule_evidence', 'schema_retry_count', 'codex_model_verified')})
                print(json.dumps(results[-1]), flush=True)
        dump(self.logs / 'smoke/smoke_summary.json', results)
        return {'smoke': results, 'all_valid': all(x['valid'] for x in results)}


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'smoke', 'run', 'status'])
    parser.add_argument('--fake-provider', action='store_true')
    parser.add_argument('--log-root', type=Path)
    args = parser.parse_args()
    ctx = Context(args.fake_provider, args.log_root)
    try:
        result = ctx.snapshot() if args.command == 'status' else getattr(ctx, args.command)()
        print(json.dumps(result, indent=2))
        if args.command == 'smoke' and not result['all_valid']:
            raise SystemExit(1)
    except (Halt, RuntimeError) as exc:
        print(str(exc), file=__import__('sys').stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    cli()
