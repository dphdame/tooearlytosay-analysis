#!/usr/bin/env python3
"""Post-result diagnostic, not part of the frozen protocol or data/results.json.

Asks whether the primary matcher's credits are correct, since a lenient matcher could
itself produce a ceiling. Blind Claude and Codex coders match each credited issue to its
packet's flaw descriptions. Also breaks down false-alarm labels by coder agreement and
measures what the zero-credited over-limit call contained. Writes data/stage2_credit_audit.json.
"""
import concurrent.futures as cf
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import stage2_matcher as matcher
from stage2_run_matrix import Context, parse_output, seeded, dump, read, sha, Halt
from stage2_score_outputs import STEP_B_SCHEMA as SCHEMA

SYSTEM, SCHEMA_NAME = 'coder_B_system.txt', 'coder_B_schema.json'


def main():
    ctx = Context()
    scored = read(ctx.data / 'stage2_scored_records.json')
    flaws = read(ctx.keys / 'answer_key.json')['flaws']
    groups = read(ctx.keys / 'stage2_detection_groups.json')['groups']
    opaque = read(ctx.keys / 'stage2_opaque_map.json')
    r = seeded(opaque['seed'], 'credit_audit')
    issues = [i for i in scored['issues'] if i['all_slice_credit']]
    r.shuffle(issues)
    jobs, reverse = [], {}
    for packet in sorted({i['packet'] for i in issues}):
        fs = [f for f in flaws if f['packet'] == packet]
        r.shuffle(fs)
        neutral = []
        for f in fs:
            fid = 'f' + f'{r.getrandbits(128):032x}'
            reverse[fid] = f['flaw_id']
            neutral.append({'flaw_id': fid, 'description': f['objective_basis'], 'detection_criteria': f['detection_criteria']})
        subset = [i for i in issues if i['packet'] == packet]
        for off in range(0, len(subset), 40):
            batch = subset[off:off+40]
            items = [{'issue_uid': i['issue_uid'], 'opaque_packet_id': i['opaque_packet_id'],
                      'fields': {k: ' '.join(v.split()) for k, v in i['fields'].items() if k != 'issue_id'}} for i in batch]
            prompt = ('Check these issues.\n\nARTIFACTS\n' + ctx.packet_text(packet).split('\n', 1)[1] +
                      '\n\nFLAW_DESCRIPTIONS\n' + json.dumps(neutral, ensure_ascii=False) + '\n\nISSUES\n' + json.dumps(items, ensure_ascii=False))
            for family in ('claude', 'codex'):
                jobs.append(({'id': f'{opaque["packets"][packet]}__audit_{off//40:03}_{family}', 'packet': opaque['packets'][packet], 'call': 'credit_audit',
                              'family': family, 'block': 'coder', 'role': 'coder', 'slice': None, 'group_members': []}, prompt, [x['issue_uid'] for x in batch]))
    out = {'claude': {}, 'codex': {}}

    def run(job, attempt=0):
        c, prompt, uids = job
        ctx.preflight('audit_' + c['id'])
        ctx.execute(c, prompt, SCHEMA, SYSTEM, SCHEMA_NAME, 'credit_audit', uids)
        parsed = parse_output(c['family'], Path(str(ctx.paths(c, 'credit_audit')) + '.jsonl').read_text(), SCHEMA)
        labels = parsed['payload']['labels'] if parsed['answer_rule_valid'] and parsed['schema_valid'] else []
        got = [x['issue_uid'] for x in labels]
        kept = [x for x in labels if x['issue_uid'] in uids and got.count(x['issue_uid']) == 1]
        with ctx.lock:
            for x in kept:
                out[c['family']][x['issue_uid']] = reverse.get(x['flaw_id'], 'none')
        missing = sorted(set(uids) - {x['issue_uid'] for x in kept})
        if missing:
            if attempt == 3:
                raise Halt('Unlabelled after repairs: ' + c['id'])
            head, body = prompt.split('\n\nISSUES\n', 1)
            sub = [x for x in json.loads(body) if x['issue_uid'] in missing]
            run(({**c, 'id': c['id'].split('_r')[0] + f'_r{attempt+1}'}, head + '\n\nISSUES\n' + json.dumps(sub, ensure_ascii=False), missing), attempt + 1)

    with cf.ThreadPoolExecutor(max_workers=10) as pool:
        for f in cf.as_completed([pool.submit(run, j) for j in jobs]):
            f.result()

    rows, both, either, neither = [], 0, 0, 0
    per_flaw = {}
    for i in issues:
        cl, cx = out['claude'][i['issue_uid']], out['codex'][i['issue_uid']]
        a, b = cl in i['all_slice_credit'], cx in i['all_slice_credit']
        both += a and b
        either += a != b
        neither += not a and not b
        rows.append({'call_id': i['call_id'], 'credited': i['all_slice_credit'], 'claude_coder': cl, 'codex_coder': cx,
                     'both_agree_with_credit': a and b, 'explanation': i['fields']['explanation'], 'claim': i['fields']['claim_or_location']})

    # Recall with credit restricted to issues both coders tie to the same credited flaw.
    def strict_ok(i, fid):
        return out['claude'][i['issue_uid']] == fid and out['codex'][i['issue_uid']] == fid
    fw = {}
    by_call = {}
    for i in issues:
        by_call.setdefault(i['call_id'], []).append(i)
    a_vals = {'claude': [], 'codex': []}
    for p in sorted({f['packet'] for f in flaws}):
        ks = [f['flaw_id'] for f in flaws if f['packet'] == p]
        for fam, s in (('claude', 'cl'), ('codex', 'cx')):
            for w in range(1, 5):
                hit = {fid for i in by_call.get(f'{p}__F_{s}{w}', []) for fid in i['primary_credit'] if strict_ok(i, fid)}
                a_vals[fam].append(len(hit & set(ks)) / len(ks))
    fa = [i for i in scored['issues'] if i['final_label'] == 'false_alarm']
    pairs = {}
    for i in fa:
        key = '+'.join(sorted((i['step_a']['claude']['label'], i['step_a']['codex']['label'])))
        pairs[key] = pairs.get(key, 0) + 1

    invalid = {}
    stem = ctx.logs / 'raw/P11__S_cl2.jsonl'
    pay = parse_output('claude', stem.read_text())['payload']
    for f in [x for x in flaws if x['packet'] == 'P11']:
        hits = [k for k, iss in enumerate(pay['issues']) if matcher.credited(f, groups[f['flaw_id']], iss)]
        invalid[f['flaw_id']] = {'issues_matching': hits, 'findable_in_S2': 'S2' in f['findable_slices']}

    report = {'label': 'POST-RESULT DIAGNOSTIC, outside the frozen protocol and data/results.json',
              'credited_issues': len(issues), 'both_coders_agree_with_credit': both, 'one_coder_agrees': either, 'neither_agrees': neither,
              'share_both': both / len(issues),
              'mean_A_strict_dual_coded': (sum(a_vals['claude']) / len(a_vals['claude']) + sum(a_vals['codex']) / len(a_vals['codex'])) / 2,
              'A_cl_strict_dual_coded': sum(a_vals['claude']) / len(a_vals['claude']), 'A_cx_strict_dual_coded': sum(a_vals['codex']) / len(a_vals['codex']),
              'false_alarm_step_a_pairs': pairs, 'false_alarm_total': len(fa),
              'P11__S_cl2_zero_credited_payload_matches': invalid,
              'disagreements': [x for x in rows if not x['both_agree_with_credit']]}
    dump(ctx.data / 'stage2_credit_audit.json', report)
    print(json.dumps({k: v for k, v in report.items() if k != 'disagreements'}, indent=1))
    for x in report['disagreements'][:25]:
        print(x['call_id'], x['credited'], x['claude_coder'], x['codex_coder'], '|', x['claim'][:110], '|', x['explanation'][:150])


if __name__ == '__main__':
    main()
