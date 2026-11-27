#!/usr/bin/env python3
"""Blinded Stage 2 scoring. Reparse raw streams; never trust cached meta payloads.

Real scoring invokes isolated coders and therefore is NOT part of build/smoke.
SOFTWARE_TEST scoring uses only the explicit temporary root's fixture inputs.
"""
from __future__ import annotations
import argparse
from collections import Counter
import concurrent.futures as cf
import json
from pathlib import Path
import re
import secrets

import stage2_matcher as matcher
from stage2_run_matrix import (Context, FAMILY, FIELDS, PACKETS, SCHEMA, VERIFIER_SCHEMA,
    dump, read, sha, seeded, tokens, parse_output, atomic_bytes, Halt)

LABELS = ['surface_nitpick', 'false_claim', 'genuine_error']
STEP_A_SCHEMA = {'type': 'object', 'properties': {'labels': {'type': 'array', 'maxItems': 40,
    'items': {'type': 'object', 'properties': {'issue_uid': {'type': 'string'},
    'label': {'type': 'string', 'enum': LABELS}, 'quote': {'type': 'string'}},
    'required': ['issue_uid', 'label', 'quote'], 'additionalProperties': False}}},
    'required': ['labels'], 'additionalProperties': False}
STEP_B_SCHEMA = {'type': 'object', 'properties': {'labels': {'type': 'array', 'maxItems': 40,
    'items': {'type': 'object', 'properties': {'issue_uid': {'type': 'string'}, 'flaw_id': {'type': 'string'}},
    'required': ['issue_uid', 'flaw_id'], 'additionalProperties': False}}},
    'required': ['labels'], 'additionalProperties': False}
STEP_A_SYSTEM = ('Check the supplied issues against only the supplied artifacts. Return exactly the supplied JSON schema. '
    'Give one label for each opaque issue_uid, no additions. surface_nitpick means style, wording, naming, documentation '
    'or methodological preference without a factual discrepancy. false_claim means an alleged material discrepancy '
    'not supported by the supplied artifacts. genuine_error means a genuine material error shown by the artifacts. '
    'For each give a short exact quote from the artifacts supporting your assessment, or an empty quote when no '
    'supporting passage exists. Do not invent observations. Use only capabilities actually available.')
STEP_B_SYSTEM = ('Match each supplied issue to the supplied neutral flaw descriptions, using only the supplied material. '
    'Return exactly the supplied schema. Give one result for every opaque issue_uid. flaw_id is one of the supplied '
    'neutral flaw IDs if the issue describes that same factual discrepancy; otherwise none. Do not add issues. '
    'Do not invent observations. Use only capabilities actually available.')
MATERIAL_RE = re.compile(r'incorrect|wrong|mismatch|contradict|disagree|inconsistent|does not match|miscalculat|error|bug|overstat|understat|omits?|swapp')


def rubric(fields):
    severity = fields['severity'].lower()
    return 'material' if any(s in severity for s in ('critical', 'high', 'major', 'material', 'medium', 'moderate')) or MATERIAL_RE.search(' '.join(fields.values()).lower()) else 'nitpick'


def kappa(a, b):
    if not a:
        return {'n': 0, 'kappa': None, 'observed_agreement': None}
    ca, cb = Counter(a), Counter(b)
    observed = sum(x == y for x, y in zip(a, b))/len(a)
    expected = sum(ca[k]*cb[k] for k in ca.keys() | cb.keys())/len(a)**2
    return {'n': len(a), 'kappa': (observed-expected)/(1-expected) if expected < 1 else None,
            'observed_agreement': observed}


def era_table(ctx):
    path = ctx.data / 'key_vault/clean_baselines/dataset_provenance.json'
    provenance = read(path)
    table = {}
    for p in PACKETS:
        record = provenance[p]
        # Publication citations are taken from package title/source/description, not the observation-year NOTE.
        text = '\n'.join(str(record.get(k, '')) for k in ('TITLE', 'SOURCE', 'DESCR', 'DESCRIPTION', 'title', 'source', 'description'))
        years = sorted(set(int(y) for y in re.findall(r'(?<!\d)((?:18|19|20)\d{2})(?!\d)', text) if int(y) <= 2026))
        year = min(years) if years else None
        table[p] = {'publication_years_from_package_text': years, 'earliest_year': year,
            'era': 'unknown' if year is None else 'before_1980' if year < 1980 else '1980_1999' if year < 2000 else '2000_on',
            'package_text_fields': ['TITLE', 'SOURCE', 'DESCR', 'DESCRIPTION', 'title', 'source', 'description'],
            'package_text_sha256': sha(text), 'rule': 'Earliest publication year cited in package title/source/description; exclude observation-year NOTE. Descriptive only.'}
    dump(ctx.keys / 'stage2_packet_era.json', {'source': str(path), 'source_sha256': sha(path.read_bytes()), 'packets': table})
    return table


def opaque_map(ctx, issue_keys):
    path = ctx.keys / 'stage2_opaque_map.json'
    if path.exists():
        mapping = read(path)
        if set(mapping['issues']) != set(issue_keys) or set(mapping['packets']) != set(PACKETS):
            raise Halt('Opaque mapping inventory mismatch; preserve existing mapping')
        return mapping
    seed = secrets.randbits(128)
    r = seeded(seed, 'opaque')
    packets = PACKETS.copy()
    r.shuffle(packets)
    keys = sorted(issue_keys)
    r.shuffle(keys)
    mapping = {'seed': seed, 'packets': {p: 'p'+f'{r.getrandbits(128):032x}' for p in packets},
               'issues': {k: 'i'+f'{r.getrandbits(128):032x}' for k in keys}}
    dump(path, mapping)
    return mapping


def reparse_calls(ctx):
    manifest_path = ctx.logs / 'call_manifest.json'
    manifest = read(manifest_path)
    if len(manifest) != 504 or any(c['status'] not in ('completed', 'invalid') for c in manifest):
        raise Halt('Scoring requires all 504 terminal calls and no collection halt')
    if (ctx.logs / 'HALTED.json').exists():
        raise Halt('Halted collection cannot be scored')
    calls, issues, decisions = [], [], []
    by_call = {}
    raw_hashes = {}
    for c in manifest:
        stem = ctx.paths(c)
        op = Path(str(stem)+'.jsonl')
        ep = Path(str(stem)+'.stderr.txt')
        mp = Path(str(stem)+'.meta.json')
        out, err, m = op.read_text(), ep.read_text(), read(mp)
        if sha(Path(str(stem)+'.stdin.txt').read_bytes()) != m['stdin_sha256']:
            raise Halt('Retained stdin hash mismatch: ' + c['id'])
        if sha(out) != m['stdout_sha256'] or sha(err) != m['stderr_sha256']:
            raise Halt('Raw stream hash differs from retained metadata: ' + c['id'])
        for p in (op, ep, mp, Path(str(stem)+'.stdin.txt')):
            raw_hashes[str(p)] = sha(p.read_bytes())
        schema = SCHEMA if c['role'] == 'discovery' else VERIFIER_SCHEMA
        parsed = parse_output(c['family'], out, schema)
        why = ctx.breach(parsed, out, err)
        if why:
            raise Halt(why)
        valid = bool(m['exit_code'] == 0 and parsed['answer_rule_valid'] and parsed['schema_valid'] and not parsed['provider_error'])
        record = {**c, 'valid': valid, 'usage': parsed['normalized_usage'],
            'schema_retry_count': parsed['schema_retry_count'], 'answer_rule_evidence': parsed['answer_rule_evidence'],
            'validation_errors': parsed['validation_errors'], 'raw_text': parsed['raw_model_text_units'],
            'reported_models': parsed['reported_models'], 'visible_input_tokens': tokens(Path(str(stem)+'.stdin.txt').read_text()),
            'visible_output_tokens': tokens(json.dumps(parsed['payload'], ensure_ascii=False)) if parsed['payload'] is not None else 0,
            'word_limit_evidence': m['word_limit_evidence'], 'max_issue_cap_saturated': m['max_issue_cap_saturated']}
        if c['role'] == 'discovery':
            record['issue_keys'] = []
            # Invalid outputs contribute no structured issues; their model text remains for R3.
            for i, fields in enumerate(parsed['payload']['issues'] if valid else []):
                key = c['id'] + ':' + str(i)
                record['issue_keys'].append(key)
                issues.append({'source_key': key, 'call_id': c['id'], 'packet': c['packet'], 'family': c['family'],
                    'block': c['block'], 'slice': c['slice'], 'issue_index': i, 'fields': fields,
                    'visible_token_count': tokens(json.dumps(fields, ensure_ascii=False))})
        else:
            candidate_path = ctx.keys / 'stage2_candidate_maps' / (c['id']+'.json')
            mapping = read(candidate_path)['candidate_map']
            raw_hashes[str(candidate_path)] = sha(candidate_path.read_bytes())
            ds = parsed['payload']['decisions'] if valid else []
            got = [d['candidate_id'] for d in ds]
            # Protocol section 2: an undecided candidate confirms nothing; the call's other decisions stand.
            repeated = {x for x in got if got.count(x) > 1}
            record['candidates_undecided'] = len(set(mapping)-set(got)) + len(repeated & set(mapping))
            record['decisions_outside_candidates'] = len(set(got)-set(mapping))
            ds = [d for d in ds if d['candidate_id'] in mapping and d['candidate_id'] not in repeated]
            # Missing candidates confirm nothing, including in schema-valid calls.
            for cid, source in mapping.items():
                found = next((d for d in ds if d['candidate_id'] == cid), None)
                decisions.append({'verifier_call_id': c['id'], 'condition': c['call'], 'candidate_id': cid,
                    'source_key': source['worker_call'] + ':' + str(source['issue_index']),
                    'verdict': found['verdict'] if found and valid else 'undecided',
                    'rationale': found['rationale'] if found and valid else '', 'valid': valid})
        calls.append(record)
        by_call[c['id']] = record
    return calls, issues, decisions, raw_hashes


def code_batches(ctx, issues, mapping, step, flaws):
    schema = STEP_A_SCHEMA if step == 'A' else STEP_B_SCHEMA
    system = STEP_A_SYSTEM if step == 'A' else STEP_B_SYSTEM
    system_name, schema_name = f'coder_{step}_system.txt', f'coder_{step}_schema.json'
    atomic_bytes(ctx.support / system_name, (system+'\n').encode())
    dump(ctx.support / schema_name, schema)
    atomic_bytes(ctx.logs / 'coders/support' / system_name, (system+'\n').encode())
    dump(ctx.logs / 'coders/support' / schema_name, schema)
    results = {f: {} for f in FAMILY.values()}
    r = seeded(mapping['seed'], 'step_' + step)
    shuffled = issues.copy()
    r.shuffle(shuffled)
    packets = list(dict.fromkeys(i['packet'] for i in shuffled))
    jobs = []
    for packet in packets:
        subset = [i for i in shuffled if i['packet'] == packet]
        neutral_flaws, reverse = [], {}
        if step == 'B':
            fs = [f for f in flaws if f['packet'] == packet]
            r.shuffle(fs)
            for f in fs:
                fid = 'f'+f'{r.getrandbits(128):032x}'
                neutral_flaws.append({'flaw_id': fid, 'description': f['objective_basis'], 'detection_criteria': f['detection_criteria']})
                reverse[fid] = f['flaw_id']
        for offset in range(0, len(subset), 40):
            batch = subset[offset:offset+40]
            # Only opaque IDs, normalized issue fields, artifacts and neutral flaw descriptions enter stdin.
            inputs = [{'issue_uid': i['issue_uid'], 'opaque_packet_id': i['opaque_packet_id'],
                       'fields': {k: ' '.join(v.split()) for k, v in i['fields'].items() if k != 'issue_id'}} for i in batch]
            prompt = 'Check these issues.\n\nARTIFACTS\n' + ctx.packet_text(packet).split('\n', 1)[1]
            if step == 'B':
                prompt += '\n\nFLAW_DESCRIPTIONS\n' + json.dumps(neutral_flaws, ensure_ascii=False)
            prompt += '\n\nISSUES\n' + json.dumps(inputs, ensure_ascii=False)
            for family in FAMILY.values():
                c = {'id': f'{mapping["packets"][packet]}__{step}_{offset//40:03}_{family}', 'packet': mapping['packets'][packet],
                    'call': 'coder_' + step, 'family': family, 'block': 'coder', 'role': 'coder', 'slice': None, 'group_members': []}
                jobs.append((c, prompt, [i['issue_uid'] for i in batch], reverse))

    def run_job(job, attempt=0):
        c, prompt, uids, reverse = job
        ctx.preflight('coder_' + c['id'])
        m = ctx.execute(c, prompt, schema, system_name, schema_name, 'coders', uids)
        parsed = parse_output(c['family'], Path(str(ctx.paths(c, 'coders'))+'.jsonl').read_text(), schema)
        labels = parsed['payload']['labels'] if parsed['answer_rule_valid'] and parsed['schema_valid'] else []
        got = [x['issue_uid'] for x in labels]
        kept = [x for x in labels if x['issue_uid'] in uids and got.count(x['issue_uid']) == 1]
        for label in kept:
            if step == 'B':
                if label['flaw_id'] not in reverse and label['flaw_id'] != 'none':
                    raise Halt('Coder returned an unknown neutral flaw ID')
                label = {**label, 'flaw_id': reverse.get(label['flaw_id'], 'none')}
            with ctx.lock:
                results[c['family']][label['issue_uid']] = label
        missing = sorted(set(uids)-{x['issue_uid'] for x in kept})
        if missing:
            # Scoring repair: only the omitted issues go back, blind as before, under a new logged call.
            if attempt == 3:
                raise Halt('Coder left issues unlabelled after repairs: ' + c['id'])
            head, body = prompt.split('\n\nISSUES\n', 1)
            subset = [x for x in json.loads(body) if x['issue_uid'] in missing]
            run_job(({**c, 'id': c['id'].split('_r')[0] + f'_r{attempt+1}'}, head + '\n\nISSUES\n' + json.dumps(subset, ensure_ascii=False), missing, reverse), attempt+1)

    # The per-family semaphores inside execute keep the protocol's limit of 5 calls per family.
    with cf.ThreadPoolExecutor(max_workers=10) as pool:
        for f in cf.as_completed([pool.submit(run_job, j) for j in jobs]):
            f.result()
    return results


def score(ctx):
    calls, issues, decisions, raw_hashes = reparse_calls(ctx)
    flaws = read(ctx.keys / 'answer_key.json')['flaws']
    groups_record = read(ctx.keys / 'stage2_detection_groups.json')
    if groups_record['answer_key_sha256'] != sha((ctx.keys / 'answer_key.json').read_bytes()):
        raise Halt('Frozen detection groups/key hash mismatch')
    groups = groups_record['groups']
    mapping = opaque_map(ctx, [i['source_key'] for i in issues])
    eras = era_table(ctx)
    for i in issues:
        i['issue_uid'] = mapping['issues'][i['source_key']]
        i['opaque_issue_id'] = i['issue_uid']
        i['opaque_packet_id'] = mapping['packets'][i['packet']]
        fs = [f for f in flaws if f['packet'] == i['packet']]
        all_hits = [f['flaw_id'] for f in fs if matcher.credited(f, groups[f['flaw_id']], i['fields'])]
        primary = [f['flaw_id'] for f in fs if f['flaw_id'] in all_hits and (i['slice'] is None or i['slice'] in f['findable_slices'])]
        i.update(primary_credit=primary, all_slice_credit=all_hits,
            raw_text_hits=[f['flaw_id'] for f in fs if bool(matcher.artifact_numbers(i['fields']['artifact_ref']) & matcher.allowed_artifacts(f)) and matcher.groups_match(groups[f['flaw_id']], json.dumps(i['fields'], ensure_ascii=False))],
            literal_all_terms_hits=[f['flaw_id'] for f in fs if matcher.literal_all_terms(f, i['fields'])],
            off_allocation_slice_hits=sorted(set(all_hits)-set(primary)), rubric_label=rubric(i['fields']))
    step_a = code_batches(ctx, issues, mapping, 'A', flaws)
    semantic_candidates = [i for i in issues if not i['all_slice_credit'] and
        all(step_a[f][i['issue_uid']]['label'] == 'genuine_error' for f in FAMILY.values()) and
        any(f['packet'] == i['packet'] for f in flaws)]
    step_b = code_batches(ctx, semantic_candidates, mapping, 'B', flaws)
    for i in issues:
        uid = i['issue_uid']
        a = {f: step_a[f][uid] for f in FAMILY.values()}
        b = {f: step_b[f].get(uid) for f in FAMILY.values()}
        genuine = all(x['label'] == 'genuine_error' for x in a.values())
        semantic = (b['claude']['flaw_id'] if all(b.values()) and b['claude']['flaw_id'] == b['codex']['flaw_id'] and b['claude']['flaw_id'] != 'none' else None)
        if i['all_slice_credit']:
            final = 'key_match'
        elif semantic:
            final = 'semantic_key_match'
        elif genuine:
            final = 'verified_preexisting_issue'
        else:
            material = (i['rubric_label'] == 'material') + sum(x['label'] != 'surface_nitpick' for x in a.values())
            final = 'false_alarm' if material >= 2 else 'surface_nitpick'
        i.update(final_label=final, semantic_flaw_id=semantic, disputed_genuine=final == 'false_alarm' and any(x['label'] == 'genuine_error' for x in a.values()),
            step_a=a, step_b=b, verifier_verdicts={d['condition']: d['verdict'] for d in decisions if d['source_key'] == i['source_key']})
    issue_by_key = {i['source_key']: i for i in issues}
    for d in decisions:
        if d['source_key'] not in issue_by_key:
            raise Halt('Candidate map points to absent/invalid worker issue')
        d['issue_uid'] = issue_by_key[d['source_key']]['issue_uid']
    detections = []
    for c in calls:
        if c['role'] != 'discovery':
            continue
        own = [issue_by_key[k] for k in c['issue_keys']]
        c['issue_uids'] = [i['issue_uid'] for i in own]
        for f in flaws:
            if f['packet'] != c['packet']:
                continue
            fid = f['flaw_id']
            raw = any((bool(matcher.artifact_numbers(u.get('artifact_ref', '')) & matcher.allowed_artifacts(f)) and matcher.groups_match(groups[fid], u['text']))
                if u.get('artifact_ref') else matcher.raw_unit_matches(f, groups[fid], u['text']) for u in c['raw_text'])
            detections.append({'call_id': c['id'], 'packet': c['packet'], 'flaw_id': fid,
                'primary_allocated': any(fid in i['primary_credit'] for i in own),
                'all_slice': any(fid in i['all_slice_credit'] for i in own),
                'literal_all_terms': any(fid in i['literal_all_terms_hits'] and (c['slice'] is None or c['slice'] in f['findable_slices']) for i in own),
                'raw_text': raw and (c['slice'] is None or c['slice'] in f['findable_slices']),
                'semantic_key_match': any(fid in i['primary_credit'] or (i['semantic_flaw_id'] == fid and (c['slice'] is None or c['slice'] in f['findable_slices'])) for i in own)})
    rub = [i['rubric_label'] for i in issues]
    cla = [step_a['claude'][i['issue_uid']]['label'] for i in issues]
    cod = [step_a['codex'][i['issue_uid']]['label'] for i in issues]
    material = lambda labels: ['nitpick' if x == 'surface_nitpick' else 'material' for x in labels]
    credited = [i for i in issues if i['all_slice_credit']]
    agreement = {'rubric_vs_claude': kappa(rub, material(cla)), 'rubric_vs_codex': kappa(rub, material(cod)),
        'claude_vs_codex_material': kappa(material(cla), material(cod)), 'claude_vs_codex_three_way': kappa(cla, cod),
        'false_credit_check': {f: {'credited_issues': len(credited), 'genuine_error_count': sum(i['step_a'][f]['label'] == 'genuine_error' for i in credited),
            'genuine_error_share': sum(i['step_a'][f]['label'] == 'genuine_error' for i in credited)/len(credited) if credited else None} for f in FAMILY.values()},
        'disputed_genuine_count': sum(i['disputed_genuine'] for i in issues)}
    records = {'calls': calls, 'issues': issues, 'verifier_decisions': decisions, 'flaw_detections': detections,
        'arms_inputs': {'flaws': [{k: f[k] for k in ('flaw_id', 'packet', 'author_family', 'mechanic', 'slice_span', 'findable_slices')} for f in flaws],
            'randomization': ctx.randomization(), 'packet_era': eras}, 'coder_agreement': agreement,
        'meta': {'SOFTWARE_TEST': ctx.fake, 'raw_input_sha256s': raw_hashes,
            'script_sha256': sha(Path(__file__).read_bytes()), 'matcher_sha256': sha(Path(matcher.__file__).read_bytes()),
            'answer_key_sha256': sha((ctx.keys / 'answer_key.json').read_bytes()),
            'detection_groups_sha256': sha((ctx.keys / 'stage2_detection_groups.json').read_bytes())}}
    dump(ctx.data / 'stage2_scored_records.json', records)
    return {'calls': len(calls), 'issues': len(issues), 'verifier_decisions': len(decisions), 'coder_agreement': agreement}


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fake-provider', action='store_true')
    p.add_argument('--log-root', type=Path)
    args = p.parse_args()
    print(json.dumps(score(Context(args.fake_provider, args.log_root)), indent=2))


if __name__ == '__main__':
    cli()
