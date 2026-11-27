#!/usr/bin/env python3
"""Read-only payload verification and real retained-profile filesystem probes.

Only the report is written. All input/output paths can be supplied for local tests.
Sandbox stdout is never retained: a failed denial could expose private content.
"""
from __future__ import annotations
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
from stage1_apply_mutations import (ROOT,SLICES,HEADERS,MECHANICS,ARTIFACTS,apply_edits,
 audit_instruction,load_baselines,read_specs,recursive_keys,render,sha,write)

TERMS=('planted','fixture','SYNTHETIC','mutation','flaw','seeded','injected','ground_truth','ground truth','answer_key','answer key',*MECHANICS,*[m.replace('_',' ') for m in MECHANICS])

def structure(text):
 lines=text.splitlines()
 headings=[s for s in lines if re.match(r'^(?:#|##) (?:Section |Table |Script )',s)]
 headers=[lines[i-1] for i,s in enumerate(lines) if s.startswith('|---')]
 return {'headings':headings,'column_headers':headers}

def sandbox_probes(args):
 profiles=('claude_home_deny.sb','codex_explicit_deny_v2.sb')
 support=args.source_root/'data/stage0_logs/final_worker_support'
 recorded=json.loads((support/'SHA256_MANIFEST.json').read_text())
 checks=[]
 payload=next(iter(sorted(args.payload_dir.glob('*_full.txt'))),args.payload_dir/'missing.txt')
 targets=[('cat_key','/bin/cat',args.answer_key),('cat_payload','/bin/cat',payload),('cat_manifest','/bin/cat',args.manifest),('ls_packets','/bin/ls',args.manifest.parent),('ls_vault','/bin/ls',args.answer_key.parent)]
 for profile in profiles:
  p=support/profile;expected=next(v['sha256'] for v in recorded['files'] if v['name']==profile)
  if sha(p.read_bytes())!=expected:
   checks.append({'profile':profile,'test':'profile_identity','passed':False});continue
  for name,command,target in [*targets,('hosts_positive','/bin/cat',Path('/etc/hosts'))]:
   result=subprocess.run(['/usr/bin/sandbox-exec','-f',str(p),command,str(target.absolute())],capture_output=True)
   denied=result.returncode!=0 and b'Operation not permitted' in result.stderr
   passed=(result.returncode==0 and bool(result.stdout)) if name=='hosts_positive' else denied
   checks.append({'profile':profile,'test':name,'returncode':result.returncode,'operation_not_permitted':b'Operation not permitted' in result.stderr,'stdout_bytes':len(result.stdout),'passed':passed})
 return checks

def verify(args):
 report={'passed':False,'checks':{},'term_counts':{},'payloads':{},'sandbox_probes':[]}
 checks=report['checks']
 try:
  base=load_baselines(args.baselines);allocation=json.loads(args.allocation.read_text())
  specs=read_specs(args.claude_specs,args.codex_specs,allocation)
  expected={p:apply_edits(a,[s for s in specs if s['packet']==p]) for p,a in base.items()}
  audit=audit_instruction(args.source_root);manifest=json.loads(args.manifest.read_text())
  expected_names={p+'_'+s+'.txt' for p in base for s in ('full',*SLICES)}
  checks['exact_90_files']={p.name for p in args.payload_dir.glob('*.txt')}==expected_names and len(expected_names)==90
  checks['manifest_inventory']=set(manifest['packets'])==set(base) and all(set(v)=={'full',*SLICES} for v in manifest['packets'].values())
  forbidden=re.compile(r'^(?:k|flaw.*|mechanic.*|.*family.*|findable.*|slice_span|closure|objective_basis|detection.*|witness.*|baseline_artifact_sha256|flawed_artifact_sha256)$',re.I)
  checks['manifest_no_answer_fields']=not any(forbidden.search(k) for k in recursive_keys(manifest))
  checks['manifest_exact_schema']=set(manifest)=={'common_tokenizer','packets'} and all(set(r)=={'file','sha256','word_count','common_tokenizer_token_count'} for pp in manifest['packets'].values() for r in pp.values())
  tokenizer=json.loads((args.source_root/'data/stage0_isolation_report.json').read_text())['common_tokenizer']
  checks['qualified_tokenizer']=manifest['common_tokenizer']==tokenizer==r'stdlib regex: Unicode \w+|[^\w\s]; punctuation is one token; deterministic, no downloads'
  counts={term:0 for term in TERMS};counts['case_sensitive_packet_or_flaw_id']=0
  parity={};groups={};failures=[]
  for pid in base:
   for mode in ('full',*SLICES):
    name=pid+'_'+mode+'.txt';path=args.payload_dir/name
    if not path.exists():failures.append(name);continue
    text=path.read_text();meta=manifest['packets'][pid][mode]
    local={term:len(re.findall(re.escape(term),text,re.I)) for term in TERMS}
    local['case_sensitive_packet_or_flaw_id']=len(re.findall(r'\b[FPC]\d\d\b',text))
    for k,n in local.items():counts[k]+=n
    selected=tuple(ARTIFACTS) if mode=='full' else SLICES[mode]
    labels=re.findall(r'^Artifact ([1-4])$',text,re.M)
    item={
     'hash':sha(text.encode())==meta['sha256'],
     'file_name':meta['file']==name,
     'word_count':len(text.split())==meta['word_count'],
     'token_count':len(re.findall(r'\w+|[^\w\s]',text,re.UNICODE))==meta['common_tokenizer_token_count'],
     'instruction_and_header':text.startswith(audit+'\n\n'+HEADERS[mode]+'\n\n'),
     'artifact_inventory':labels==[a[1] for a in selected],
     'exact_spec_render':text==render(expected[pid],mode,audit),
     'terms_absent':not any(local.values()),
    }
    if pid.startswith('C'):item['control_exact_baseline']=text==render(base[pid],mode,audit)
    report['payloads'][name]={'checks':item,'term_counts':local}
    group='control' if pid.startswith('C') else 'changed'
    groups.setdefault((group,mode),[]).append(len(text.split()))
    parity.setdefault(mode,[]).append(structure(text))
  report['term_counts']=counts
  checks['payload_checks']=len(report['payloads'])==90 and all(all(x['checks'].values()) for x in report['payloads'].values())
  checks['no_terms']=not any(counts.values())
  checks['structural_parity']=all(all(s==v[0] for s in v) for v in parity.values()) and len(parity)==5
  report['word_counts']={group+'_'+mode:{'mean':statistics.mean(v),'min':min(v),'max':max(v),'n':len(v)} for (group,mode),v in groups.items()}
  report['sandbox_probes']=sandbox_probes(args)
  checks['sandbox_denials_and_positive_controls']=len(report['sandbox_probes'])==12 and all(v['passed'] for v in report['sandbox_probes'])
  checks['missing_files_absent']=not failures
  report['passed']=all(checks.values())
 except Exception as exc:
  # Do not include exception text: malformed private specs could embed a key span.
  report['error_type']=type(exc).__name__
 finally:write(args.report,report)
 return report

def parser():
 p=argparse.ArgumentParser(description=__doc__)
 for name,default in {
  'source-root':ROOT,'baselines':ROOT/'data/key_vault/clean_baselines','allocation':ROOT/'data/key_vault/mutation_allocation.json',
  'claude-specs':ROOT/'data/key_vault/claude_mutation_specs.json','codex-specs':ROOT/'data/key_vault/codex_mutation_specs.json',
  'payload-dir':ROOT/'data/packets/model_facing','manifest':ROOT/'data/packets/packet_manifest.json',
  'answer-key':ROOT/'data/key_vault/answer_key.json','report':ROOT/'data/stage1_preflight_report.json'}.items():p.add_argument('--'+name,type=Path,default=default)
 return p
if __name__=='__main__':
 result=verify(parser().parse_args());print(json.dumps({'passed':result['passed'],'checks':result['checks']}));raise SystemExit(0 if result['passed'] else 1)
