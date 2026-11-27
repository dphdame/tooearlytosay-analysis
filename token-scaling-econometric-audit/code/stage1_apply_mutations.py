#!/usr/bin/env python3
"""Apply owner-supplied exact edits, prove effects, and render neutral stdin payloads.

This program does not author specifications. Use explicit paths for isolated tests.
No providers, package installation, Git writes or imports of allocation side effects.
"""
from __future__ import annotations
import argparse
import ast
from collections import Counter
from difflib import SequenceMatcher
import datetime as dt
import hashlib
import json
import keyword
import os
from pathlib import Path
import re
import sys

from stage1_build_baselines import ARTIFACTS, CONFIGS, PRODUCTS, execute, sha, write
ROOT=Path(__file__).resolve().parents[1]
SLICES={'S1':('A1','A3'),'S2':('A2','A4'),'S3':('A1','A2'),'S4':('A3','A4')}
HEADERS={'full':'Full packet: Artifact 1, Artifact 2, Artifact 3 and Artifact 4',**{s:'Slice '+s[1]+': Artifact '+a[1]+' and Artifact '+b[1] for s,(a,b) in SLICES.items()}}
FIELDS=('flaw_id','packet','author_family','mechanic','mutated_artifact','witness_artifact','find','replace','witness_anchor','objective_basis','detection_criteria','detection_terms')
MATCH_FIELDS=FIELDS[:6]
MECHANICS=('prose_table_number','sign_reversal','denominator_or_n','weight_or_scale','se_type','column_mapping','filter_operator','rhs_variable','script_handoff')
TOKEN=re.compile(r'[+-]?(?:\d+\.\d+|\d+)|[A-Za-z_]\w*|[^\w\s]')
class Refuse(ValueError):pass

def require(ok,msg):
 if not ok:raise Refuse(msg)
def audit_instruction(root=ROOT):
 tree=ast.parse((root/'code/stage0_isolation_probe.py').read_text())
 vals=[ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='AUDIT' for t in n.targets)]
 require(len(vals)==1 and isinstance(vals[0],str),'No unique literal AUDIT')
 return vals[0]
def render(arts,mode,audit):
 selected=tuple(ARTIFACTS) if mode=='full' else SLICES[mode]
 return audit+'\n\n'+HEADERS[mode]+'\n\n'+'\n\n'.join('Artifact '+a[1]+'\n'+arts[a].rstrip('\n') for a in selected)+'\n'
def load_baselines(path):
 report=json.loads((path/'baseline_report.json').read_text())
 require(report.get('all_passed') is True,'Baseline report has not passed')
 result={}
 for pid,*_ in CONFIGS:
  result[pid]={a:(path/pid/n).read_text() for a,n in ARTIFACTS.items()}
  require(all(sha(s.encode())==report['packets'][pid]['artifact_sha256'][a] for a,s in result[pid].items()),'Baseline hash mismatch: '+pid)
 return result

def closure(a,w):return sorted(s for s,aa in SLICES.items() if {a,w}<=set(aa))
def span_name(fs):return 'single_slice' if len(fs)==1 else 'multi_slice'
def changed_spans(before,after):
 # Character comparison keeps decimal values and operators intact for proof.
 b=TOKEN.findall(before);a=TOKEN.findall(after);out=[]
 for tag,i,j,k,l in SequenceMatcher(None,b,a,autojunk=False).get_opcodes():
  if tag!='equal':out.append({'original':b[i:j],'replacement':a[k:l]})
 return out

def occurrences(text,token):
 pat=re.escape(token)
 if re.match(r'\w',token):pat=r'(?<!\w)'+pat
 if re.search(r'\w$',token):pat+=r'(?!\w)'
 return [{'line':text[:m.start()].count('\n')+1,'column':m.start()-text.rfind('\n',0,m.start()),'text':text.splitlines()[text[:m.start()].count('\n')]} for m in re.finditer(pat,text)]
def witness_listing(spec,arts,exemptions=()):
 # Exemptions are reviewed (token, artifact) pairs with a stated reason; an unused one refuses.
 exempt={(e['token'],e['artifact']) for e in exemptions};used=set()
 changes=changed_spans(spec['find'],spec['replace']);require(changes,'Empty edit')
 originals=sorted({t for part in changes for t in part['original']})
 ignored=[t for t in originals if len(t)<=2 or keyword.iskeyword(t)]
 listing=[];bad=[]
 for token in originals:
  found={a:occurrences(s,token) for a,s in arts.items()}
  violations=[]
  if token not in ignored:
   for a,locs in found.items():
    # The edited occurrence disappears and cannot serve as a surviving witness.
    surviving=occurrences(arts[a].replace(spec['find'],spec['replace'],1),token) if a==spec['mutated_artifact'] else locs
    if not surviving:continue
    outside=sorted(set(closure(spec['mutated_artifact'],a))-set(spec['findable_slices']))
    if outside:
     violations.append({'artifact':a,'outside_slices':outside,'surviving_occurrences':surviving,'exempted':(token,a) in exempt})
     if (token,a) in exempt:used.add((token,a))
  listing.append({'token':token,'ignored':token in ignored,'occurrences':found,'outside_closure':violations})
  bad.extend(v for v in violations if not v['exempted'])
 require(used==exempt,'Unused witness-scan exemption for '+spec['flaw_id'])
 return {'changed_span_tokens':changes,'ignored_list':ignored,'tokens':listing,'exemptions':list(exemptions),'passed':not bad}

def occupied_units(artifact,text,find):
 start=text.index(find);end=start+len(find)
 if artifact in ('A3','A4'):
  return {('line',text[:pos].count('\n')+1) for pos in range(start,end) if not text[pos].isspace()}
 # Decimal points and code punctuation do not define a narrative sentence boundary.
 cuts=[0]+[m.end() for m in re.finditer(r'[.!?](?=\s+[A-Z]|\n)|\n(?=\|)|(?<=\|)\n',text)]+[len(text)]
 return {('sentence_or_row',i) for i,(lo,hi) in enumerate(zip(cuts,cuts[1:])) if max(start,lo)<min(end,hi)}
def model1_signature(source):
 tree=ast.parse(source);terms=None;labels=None
 for node in tree.body:
  if not isinstance(node,ast.Assign):continue
  names={t.id for t in node.targets if isinstance(t,ast.Name)}
  if 'LABELS' in names:labels=ast.literal_eval(node.value)
  if 'SPECS' in names:
   for key,value in zip(node.value.elts[0].keys,node.value.elts[0].values):
    if ast.literal_eval(key)=='terms':terms=ast.literal_eval(value)
 require(bool(terms) and labels is not None,'Missing model definition')
 return terms[0],labels.get(terms[0]),labels.get('const')

def construction_signature(source):
 tree=ast.parse(source);rows=None;names=None;raw_response=None
 for node in tree.body:
  if not isinstance(node,ast.Assign):continue
  for target in node.targets:
   if isinstance(target,ast.Name) and target.id=='ROWS':rows=ast.literal_eval(node.value)
   if isinstance(target,ast.Name) and target.id=='SUMMARY_NAMES':names=ast.literal_eval(node.value)
   if isinstance(target,ast.Subscript) and isinstance(target.value,ast.Name) and target.value.id=='d' and isinstance(target.slice,ast.Constant) and target.slice.value=='raw_response':raw_response=ast.dump(node.value)
 require(rows and names is not None and raw_response is not None,'Missing summary definition')
 return rows[0],names[rows[0][0]],raw_response

def no_headline(spec,arts):
 a=spec['mutated_artifact'];text=arts[a];find=spec['find']
 if a in ('A1','A2'):
  first_label=model1_signature(arts['A4'])[1]
  lines=text.splitlines(keepends=True);pos=0;first=[]
  for i,line in enumerate(lines):
   if line.startswith('|') and i>=2 and lines[i-1].startswith('|---'):first.append((pos,pos+len(line)))
   if line.startswith(('|Model 1: Baseline|Intercept|','|Model 1: Baseline|'+first_label+'|')):first.append((pos,pos+len(line)))
   pos+=len(line)
  start=text.index(find);end=start+len(find)
  require(not any(max(start,lo)<min(end,hi) for lo,hi in first),'Headline table row touched')
 elif a=='A4':
  changed=text.replace(find,spec['replace'],1)
  require(model1_signature(text)==model1_signature(changed),'First Model 1 term or label touched')
 elif a=='A3':
  changed=text.replace(find,spec['replace'],1)
  require(construction_signature(text)==construction_signature(changed),'First summary row touched')
 return True

def output_diff(base,new):
 import csv,io
 out={}
 def walk(a,b,path=''):
  if type(a)!=type(b):return [{'path':path,'baseline':a,'changed':b}]
  if isinstance(a,dict):
   return [r for k in sorted(set(a)|set(b)) for r in walk(a.get(k),b.get(k),path+'/'+k)]
  if isinstance(a,list):
   return [r for i in range(max(len(a),len(b))) for r in walk(a[i] if i<len(a) else None,b[i] if i<len(b) else None,path+'/'+str(i))]
  return [] if a==b else [{'path':path,'baseline':a,'changed':b}]
 for name in PRODUCTS:
  if base[name]==new[name]:continue
  if name.endswith('.json'):cells=walk(json.loads(base[name]),json.loads(new[name]))
  else:
   aa=list(csv.DictReader(io.StringIO(base[name].decode())));bb=list(csv.DictReader(io.StringIO(new[name].decode())));cells=walk(aa,bb)
  out[name]={'baseline_sha256':sha(base[name]),'changed_sha256':sha(new[name]),'cells':cells}
 return out

def prose_proof(spec,before,after,witness):
 require(spec['find'] not in after,'Original assertion remains after edit')
 require(spec['witness_anchor'] in witness,'Witness removed')
 changes=changed_spans(spec['find'],spec['replace']);proof=[]
 for part in changes:
  nums=[t for t in part['original'] if re.fullmatch(r'[+-]?\d+(?:\.\d+)?',t)]
  repl=[t for t in part['replacement'] if re.fullmatch(r'[+-]?\d+(?:\.\d+)?',t)]
  for old in nums:
   if old in TOKEN.findall(spec['witness_anchor']) and any(float(new)!=float(old) for new in repl):
    proof.append({'original_value':old,'replacement_values':repl,'witness_value':old,'kind':'numeric contradiction'})
  for old,new in [('negative','positive'),('positive','negative')]:
   if old in part['original'] and new in part['replacement']:
    vals=re.findall(r'\|([+-]?\d+\.\d+)\|',spec['witness_anchor'])
    if not vals:vals=re.findall(r'\(([+-]?\d+\.\d+)\)',spec['witness_anchor'])
    require(bool(vals),'No numeric sign witness')
    value=float(vals[0]);require((value<0)==(old=='negative') and value!=0,'Witness does not support original sign')
    proof.append({'original_sign':old,'replacement_sign':new,'witness_coefficient':value,'kind':'sign contradiction'})
 require(bool(proof),'No machine-verifiable numeric/sign contradiction in prose edit')
 return {'passed':True,'kind':'prose','changed_assertion':spec['replace'],'witness':spec['witness_anchor'],'contradictions':proof}

def read_specs(claude,codex,allocation):
 rows=allocation['rows'];require(len(rows)==45,'Allocation must contain 45 rows')
 require(Counter(r['mechanic'] for r in rows)==Counter({m:5 for m in MECHANICS}),'Allocation mechanic counts')
 require(Counter(r['author_family'] for r in rows)==Counter(claude=22,codex=23),'Allocation family counts')
 specs=[]
 for family,path in (('claude',claude),('codex',codex)):
  values=json.loads(path.read_text());require(isinstance(values,list),'Specs must be arrays')
  for value in values:
   require(isinstance(value,dict) and set(value)==set(FIELDS),'Incorrect spec fields')
   require(all(isinstance(value[k],str) and value[k].strip() for k in FIELDS if k!='detection_terms'),'Empty or nonstring spec field')
   require(isinstance(value['detection_terms'],list) and bool(value['detection_terms']) and all(isinstance(x,str) and x.strip() for x in value['detection_terms']),'Invalid detection terms')
   require(all('\n' not in value[k] and len(re.split(r'(?<=[.!?])\s+(?=[A-Z])',value[k].strip()))==1 for k in ('objective_basis','detection_criteria')),'Descriptions must be single sentences')
   require(value['author_family']==family,'Spec file contains another family')
   matches=[r for r in rows if r['flaw_id']==value['flaw_id']];require(len(matches)==1,'Unknown or duplicate allocation id')
   require(all(value[k]==matches[0][k] for k in MATCH_FIELDS),'Spec does not match allocation')
   require(value['find']!=value['replace'],'No-op edit')
   specs.append(value.copy())
 require(len(specs)==45 and len({v['flaw_id'] for v in specs})==45,'Missing or duplicated specs')
 require(Counter(s['packet'] for s in specs)==Counter(r['packet'] for r in rows),'Packet k mismatch')
 return sorted(specs,key=lambda s:s['flaw_id'])

def apply_edits(base,specs):
 arts=base.copy()
 for s in specs:
  a=s['mutated_artifact'];require(arts[a].count(s['find'])==1,'Exact find is not unique after other edits: '+s['flaw_id'])
  arts[a]=arts[a].replace(s['find'],s['replace'],1)
 return arts

def apply(args):
 os.umask(0o077)
 report={'checks':{k:False for k in ('allocation_and_family','exact_edits','closure','unplanned_witness','objective_proofs','joint_execution','collisions','no_headline','slice_balance','controls_identical','manifest_no_answer_data')},'all_passed':False};checks=report['checks'];report_path=args.report
 try:
  baselines=load_baselines(args.baselines)
  alloc=json.loads(args.allocation.read_text());specs=read_specs(args.claude_specs,args.codex_specs,alloc)
  checks['allocation_and_family']=True
  rows={r['flaw_id']:r for r in alloc['rows']}
  base_outputs={};keys=[];flawed={};listing_pass=True
  exemptions=json.loads(args.exemptions.read_text()) if args.exemptions.exists() else {}
  for pid,base in baselines.items():
   ps=[s for s in specs if s['packet']==pid];occupied={};base_outputs[pid]={n:(args.baselines/pid/n).read_bytes() for n in PRODUCTS}
   for s0 in ps:
    s=s0.copy();fs=closure(s['mutated_artifact'],s['witness_artifact'])
    require(fs==rows[s['flaw_id']]['findable_slices'] and span_name(fs)==rows[s['flaw_id']]['slice_span'],'Allocation closure mismatch')
    s.update(findable_slices=fs,slice_span=span_name(fs),closure={k:list(v) for k,v in SLICES.items() if k in fs})
    a=s['mutated_artifact'];w=s['witness_artifact'];require(base[a].count(s['find'])==1,'Find must occur exactly once in baseline')
    require(s['witness_anchor'] in base[w],'Witness absent from baseline')
    no_headline(s,base)
    units={(a,u) for u in occupied_units(a,base[a],s['find'])};require(not set(occupied)&units,'Overlapping sentence/table row edits')
    occupied.update({u:s['flaw_id'] for u in units})
    one=apply_edits(base,[s]);require([art for art in base if base[art]!=one[art]]==[a],'Unexpected artifact changes')
    require(s['witness_anchor'] in one[w],'Own witness removed')
    listing=witness_listing(s,base,exemptions.get(s['flaw_id'],[]))
    print(json.dumps({'flaw_id':s['flaw_id'],'ignored_tokens':listing['ignored_list'],'unplanned_witness_passed':listing['passed']}),flush=True)
    s['witness_listing']=listing;listing_pass &= listing['passed']
    # Fail before releasing any model-facing payload, retaining the full listing in vault report.
    keys.append(s)
    if a in ('A3','A4'):
     products,_=execute(one);diff=output_diff(base_outputs[pid],products);require(bool(diff),'Script edit has no output effect')
     s['proof_result']={'passed':True,'kind':'execution','no_crash':True,'output_differences':diff}
    else:s['proof_result']=prose_proof(s,base[a],one[a],one[w])
   joint=apply_edits(base,ps);execute(joint)
   for s in ps:
    require(s['witness_anchor'] in joint[s['witness_artifact']],'Joint edit removes witness')
    removed=apply_edits(base,[v for v in ps if v is not s])
    require(all(v['witness_anchor'] in removed[v['witness_artifact']] for v in ps if v is not s),'Removing one edit removes another witness')
   if ps:
    require(any(not any(sl in closure(s['mutated_artifact'],s['witness_artifact']) for s in ps) for sl in SLICES),'No empty slice')
    require(all(sum(closure(s['mutated_artifact'],s['witness_artifact'])==[sl] for s in ps)<=2 for sl in SLICES),'Too many single-slice edits')
   else:require(joint==base,'Control changed')
   flawed[pid]=joint
  report['witness_listings']={s['flaw_id']:s['witness_listing'] for s in keys}
  require(listing_pass,'Unplanned witness scan failed; see retained vault listings')
  checks.update(exact_edits=True,closure=True,unplanned_witness=True,objective_proofs=all(s['proof_result']['passed'] for s in keys),joint_execution=True,collisions=True,no_headline=True,slice_balance=True,controls_identical=all(flawed[p]==baselines[p] for p in ('C01','C02','C03')))
  for s in keys:
   pid=s['packet'];s['baseline_artifact_sha256']={a:sha(t.encode()) for a,t in baselines[pid].items()};s['flawed_artifact_sha256']={a:sha(t.encode()) for a,t in flawed[pid].items()}
  audit=audit_instruction(args.source_root)
  stage0=json.loads((args.source_root/'data/stage0_isolation_report.json').read_text());tokenizer=stage0['common_tokenizer']
  expected=r'stdlib regex: Unicode \w+|[^\w\s]; punctuation is one token; deterministic, no downloads'
  require(tokenizer==expected,'Unrecognized qualified tokenizer')
  manifest={'common_tokenizer':tokenizer,'packets':{}};payloads={}
  for pid,arts in flawed.items():
   manifest['packets'][pid]={}
   for mode in ('full',*SLICES):
    text=render(arts,mode,audit);name=pid+'_'+mode+'.txt';payloads[name]=text
    manifest['packets'][pid][mode]={'file':name,'sha256':sha(text.encode()),'word_count':len(text.split()),'common_tokenizer_token_count':len(re.findall(r'\w+|[^\w\s]',text,re.UNICODE))}
  report.update(mechanic_tallies=dict(Counter(s['mechanic'] for s in keys)),family_tallies=dict(Counter(s['author_family'] for s in keys)),findable_slice_tables={p:{sl:sum(sl in s['findable_slices'] for s in keys if s['packet']==p) for sl in SLICES} for p in flawed})
  checks['manifest_no_answer_data']=not any(re.search(r'\b(?:k|flaw\w*|mechanic\w*|family|findable\w*)\b',k,re.I) for k in recursive_keys(manifest))
  report['all_passed']=all(checks.values())
  require(report['all_passed'],'One or more apply checks failed')
  for name,text in payloads.items():write(args.payload_dir/name,text)
  write(args.manifest,manifest);write(args.answer_key,{'flaws':keys})
  write(args.commitment,{'sha256':sha(args.answer_key.read_bytes()),'algorithm':'SHA-256','utc_time':dt.datetime.now(dt.timezone.utc).isoformat(),'spec_sha256':{'claude':sha(args.claude_specs.read_bytes()),'codex':sha(args.codex_specs.read_bytes())},'allocation_sha256':sha(args.allocation.read_bytes()),'witness_scan_exemptions_sha256':sha(args.exemptions.read_bytes()) if args.exemptions.exists() else None})
  return report
 except Exception as exc:
  report['error']=str(exc)
  if 'keys' in locals():report['witness_listings']={s['flaw_id']:s.get('witness_listing') for s in keys}
  raise
 finally:write(report_path,report)

def recursive_keys(value):
 if isinstance(value,dict):
  for k,v in value.items():yield k;yield from recursive_keys(v)
 elif isinstance(value,list):
  for v in value:yield from recursive_keys(v)

def parser():
 p=argparse.ArgumentParser(description=__doc__)
 for name,default in {
  'source-root':ROOT,'baselines':ROOT/'data/key_vault/clean_baselines','allocation':ROOT/'data/key_vault/mutation_allocation.json',
  'claude-specs':ROOT/'data/key_vault/claude_mutation_specs.json','codex-specs':ROOT/'data/key_vault/codex_mutation_specs.json',
  'payload-dir':ROOT/'data/packets/model_facing','manifest':ROOT/'data/packets/packet_manifest.json',
  'answer-key':ROOT/'data/key_vault/answer_key.json','commitment':ROOT/'data/answer_key_commitment.json',
  'report':ROOT/'data/key_vault/stage1_apply_report.json','exemptions':ROOT/'data/key_vault/witness_scan_exemptions.json'}.items():p.add_argument('--'+name,type=Path,default=default)
 return p
if __name__=='__main__':
 try:result=apply(parser().parse_args());print(json.dumps({'all_passed':result['all_passed']}))
 except Exception as exc:print('REFUSED: '+str(exc),file=sys.stderr);raise SystemExit(1)
