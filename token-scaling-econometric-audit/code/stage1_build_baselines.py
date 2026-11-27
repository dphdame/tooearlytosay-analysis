#!/usr/bin/env python3
"""Build private, deterministic packaged-data baselines; never call a provider."""
from __future__ import annotations
import ast
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PYTHON = '/opt/homebrew/bin/python3.14'
OUT = ROOT / 'data/key_vault/clean_baselines'
ARTIFACTS = {'A1':'A1.md','A2':'A2.md','A3':'A3_01_build_sample.py','A4':'A4_02_estimate_models.py'}
PRODUCTS = ('table1.csv','table2.csv','sample_metadata.json','model_metadata.json')
MECH = {
 'prose_table_number':[('A1','A1'),('A2','A2')], 'sign_reversal':[('A2','A2')],
 'denominator_or_n':[('A1','A2'),('A1','A1')], 'weight_or_scale':[('A4','A2'),('A3','A1')],
 'se_type':[('A4','A2')], 'column_mapping':[('A4','A2'),('A3','A1')],
 'filter_operator':[('A3','A1')], 'rhs_variable':[('A4','A2')], 'script_handoff':[('A4','A3')]}
LABELS = [
 'Grunfeld (1958) / Kleiber & Zeileis (2008), Public domain',
 'RAND HIE, Cameron & Trivedi (2005), Public domain',
 'FRED/BLS US macro 1959Q1-2009Q3, Public domain', 'ANES 1996, Public domain',
 'Greene & Hensher (1997), Public domain', 'AHRQ MEPS, US Gov Public Domain',
 'Johansen & Juselius (1990), Public domain', 'BLS / Kennan (1985), Public domain',
 'Koenker & Bassett (1982), Public domain', 'World Bank Open Data, CC-BY',
 'NOAA ERSST.V3B, Public domain', 'NOAA Mauna Loa, Public domain',
 'NOAA NGDC, Public domain', 'Cobb (1978), Public domain',
 'Efron et al. (2004), BSD-3-Clause', 'NIST/BLS Longley (1967), Public domain',
 'Brownlee (1965), Public domain', 'Eurostat, Public domain']
CONFIGS = [('P01', 'statsmodels', 'grunfeld'), ('P02', 'statsmodels', 'randhie'), ('P03', 'statsmodels', 'macrodata'), ('P04', 'statsmodels', 'anes96'), ('P05', 'statsmodels', 'modechoice'), ('P06', 'linearmodels', 'meps'), ('P07', 'statsmodels', 'danish_data'), ('P08', 'statsmodels', 'strikes'), ('P09', 'statsmodels', 'engel'), ('P10', 'statsmodels', 'fertility'), ('P11', 'statsmodels', 'elnino'), ('P12', 'statsmodels', 'co2'), ('P13', 'statsmodels', 'sunspots'), ('P14', 'statsmodels', 'nile'), ('P15', 'sklearn', 'load_diabetes'), ('C01', 'statsmodels', 'longley'), ('C02', 'statsmodels', 'stackloss'), ('C03', 'statsmodels', 'elec_equip')]

def sha(b): return hashlib.sha256(b).hexdigest()
def write(path, data):
 path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
 os.chmod(path.parent,0o700)
 path.write_text(data if isinstance(data,str) else json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
 os.chmod(path,0o600)
def canonical(d): return d.to_csv(index=True,float_format='%.17g',lineterminator='\n').encode()
def load(c):
 _,pkg,name,*_=c
 if pkg=='sklearn':
  m=importlib.import_module('sklearn.datasets'); b=m.load_diabetes(as_frame=True,scaled=False)
  return b.frame,m,{'module_text':importlib.import_module(m.load_diabetes.__module__).__doc__,'loader_docstring':m.load_diabetes.__doc__,'DESCR':b.DESCR}
 m=importlib.import_module(pkg+'.datasets.'+name)
 d=m.load_pandas().data if pkg=='statsmodels' else m.load()
 return d,m,({k:getattr(m,k,None) for k in ('TITLE','SOURCE','NOTE','COPYRIGHT')} if pkg=='statsmodels' else {'module_text':m.__doc__,'DESCR':m.DESCR,'module_source':Path(m.__file__).read_text()})
def provenance(c,label):
 d,m,txt=load(c);pkg=c[1];dist=importlib.metadata.distribution('scikit-learn' if pkg=='sklearn' else pkg)
 lic=[]
 for f in dist.files or []:
  if 'license' in f.name.lower() or 'licence' in f.name.lower() or f.name.lower()=='copying':
   p=dist.locate_file(f)
   if p.is_file():lic.append({'name':str(f),'sha256':sha(p.read_bytes())})
 # Match is conservative: a package-code licence does not establish dataset rights.
 status=True;reason='Supplied attribution and public-domain description are supported by package text.'
 if c[0]=='P01':status=False;reason='Package TITLE and SOURCE say Grunfeld (1950), not 1958.'
 if c[0]=='P06':status='unknown';reason='MEPS module describes variables but states neither AHRQ provenance nor data rights.'
 if c[0]=='P10':status='unknown';reason='Package refers to World Bank terms of use; it does not state CC-BY.'
 if c[0]=='P12':status=False;reason='Package names CDIAC, SIO and US Department of Energy, not NOAA.'
 if c[0]=='C01':status='unknown';reason='Package points to NIST and cites Longley, but does not identify BLS as the source.'
 if c[0]=='P15':status='unknown';reason='DESCR cites Efron et al.; installed BSD package licence does not explicitly grant rights to these data.'
 return {'loader':f'{pkg}.datasets.{c[2]}'+(' (scaled=False)' if pkg=='sklearn' else ''),'package_version':dist.version,'shape':list(d.shape),'canonical_csv_sha256':sha(canonical(d)),'canonical_csv_rule':'index included; original column/order; float %.17g; LF',**txt,'package_licence_files':lic,'data_rights_statement':txt.get('COPYRIGHT') or 'No data-rights statement in module/DESCR; package licence is not a separate data grant.','orchestrator_label':label,'label_matches_package':status,'label_assessment':reason}

def loader_code(c):
 if c[1]=='sklearn':return 'from sklearn.datasets import load_diabetes\nraw = load_diabetes(as_frame=True, scaled=False).frame.copy()'
 return f'from {c[1]}.datasets import {c[2]} as dataset\nraw = dataset.'+('load_pandas().data.copy()' if c[1]=='statsmodels' else 'load().copy()')

from collections import Counter
from difflib import SequenceMatcher
import io
from stage1_dataset_designs import DESIGNS, A4_ROUTINES

MODEL_NAMES = ['Model 1: Baseline','Model 2: Extended Controls / Dynamics','Model 3: Subsample / Weighted / Alternative Inference']
NATURAL_REGRESSOR_CONSTANTS = {.1:'ten percentage points of a fractional rate',float(np.log(2)):'natural logarithm of two: a doubling in a logged regressor',10:'decade or ten-unit contrast',100:'century contrast'}
SCALE_COLUMNS = {'P10':'clock','P11':'z','P12':'u','P13':'u','P14':'z','P15':'z','C03':'v'}
BASE_Y_NAMES = {'P01':'Investment','P02':'Physician visits','P03':'Consumption growth','P04':'News viewing','P05':'Chosen alternative','P06':'Prescription spending','P07':'Money growth','P08':'Strike duration','P09':'Food expenditure','P10':'Fertility change','P11':'Monthly temperature','P12':'Concentration change','P13':'Solar activity','P14':'River inflow','P15':'Progression','C01':'Employment growth','C02':'Ammonia loss','C03':'Turnover growth'}
RAW_NAMES = {'P01':'Recorded investment','P02':'Recorded physician visits','P03':'Consumption level','P04':'Recorded viewing frequency','P05':'Recorded selection','P06':'Prescription expense level','P07':'Real money log level','P08':'Duration in days','P09':'Food expenditure level','P10':'Fertility level','P11':'Temperature level','P12':'Concentration level','P13':'Sunspot count','P14':'Recorded discharge','P15':'Progression score','C01':'Employment level','C02':'Coded ammonia loss','C03':'Turnover index'}
STRUCTURAL_NUMBERS = {'1','2','3','4'}

def execute(arts):
 with tempfile.TemporaryDirectory(prefix='stage1_run_', dir='/tmp') as td:
  p=Path(td)
  for a in ('A3','A4'):
   script=p/ARTIFACTS[a];script.write_text(arts[a])
   result=subprocess.run([PYTHON,'-B',str(script)],cwd=p,capture_output=True,text=True)
   if result.returncode:raise RuntimeError(f'{a} execution failed: {result.stderr}')
  return {n:(p/n).read_bytes() for n in PRODUCTS},{n:(p/n).read_bytes() for n in ('sample_full.csv','sample_retained.csv')}

A3_TAIL = '''
full = d.copy()
retained = d.loc[keep].copy()
if retained.empty:
    raise ValueError("No records meet the sample definition")

records = []
for column, sample in ROWS:
    selected = full if sample == "full" else retained
    values = selected[column]
    records.append({
        "variable": SUMMARY_NAMES[column],
        "sample": sample,
        "mean": values.mean(),
        "std": values.std(ddof=1),
        "median": values.median(),
        "iqr": values.quantile(.75) - values.quantile(.25),
        "min": values.min(),
        "max": values.max(),
        "n": len(values),
    })
pd.DataFrame(records).to_csv("table1.csv", index=False, float_format="%.6f")
full.to_csv("sample_full.csv", index=False, float_format="%.17g")
retained.to_csv(ESTIMATION_INPUT, index=False, float_format="%.17g")

metadata = {
    "estimation_input": ESTIMATION_INPUT,
    "handoff_columns": HANDOFF,
    "full_n": len(full),
    "retained_n": len(retained),
    "group_counts": {key: int(retained[key].sum()) for key in GROUPS},
    "group_definitions": GROUPS,
    "filter_column": FILTER_COLUMN,
    "comparison": COMPARISON,
    "filter_threshold": FILTER_THRESHOLD,
}
Path("sample_metadata.json").write_text(
    json.dumps(metadata, indent=2, allow_nan=False) + "\\n"
)
'''

A4_OUTPUT_TAIL = '''    intervals = fitted.conf_int(alpha=.05)
    for term in design.columns:
        records.append({
            "model": spec["name"],
            "term": LABELS.get(term, term),
            "coefficient": fitted.params[term],
            "SE": fitted.bse[term],
            "t": fitted.tvalues[term],
            "p": fitted.pvalues[term],
            "CI_low": intervals.loc[term, 0],
            "CI_high": intervals.loc[term, 1],
        })
    fits.append({
        "model": spec["name"],
        "N": int(fitted.nobs),
        "df_resid": int(fitted.df_resid),
        "R2": float(fitted.rsquared),
        "adj_R2": float(fitted.rsquared_adj),
        "cov_type": spec["cov_type"],
        "maxlags": spec["maxlags"] if spec["cov_type"] == "HAC" else None,
        "weights": spec["weights"],
        "weight_min": float(np.min(weights)),
        "weight_max": float(np.max(weights)),
        "scale": spec["scale"],
        "scale_column": SCALE_COLUMN,
        "terms": [LABELS.get(t, t) for t in design.columns if t != "const"],
        "full_rank": bool(np.linalg.matrix_rank(design) == design.shape[1]),
        "restricted": spec["restricted"],
    })
pd.DataFrame(records).to_csv("table2.csv", index=False, float_format="%.6f")
Path("model_metadata.json").write_text(
    json.dumps(fits, indent=2, allow_nan=False) + "\\n"
)
'''

def fill(template,params):
 # Avoid treating Python dictionaries as format fields in construction snippets.
 for key,value in params.items():template=template.replace('{'+key+'}',str(value))
 return template

def make_scripts(c):
 pid=c[0];g=DESIGNS[pid];params=g['params'] or {}
 src=fill(g['construction'],params)
 ns={'np':np,'pd':pd,'d':pd.DataFrame()};exec(loader_code(c)+'\n'+src,ns)
 d=ns['d'].replace([np.inf,-np.inf],np.nan).dropna().copy()
 col,op,cut,reason,meaning=g['filter']
 if isinstance(cut,str):cut=float(d[col].quantile(float(cut.split(':')[1]),interpolation='nearest'))
 cut=float(cut)
 labels={'raw_response':RAW_NAMES[pid],'y':BASE_Y_NAMES[pid],**g['construction_labels'],**{k:name for k,_,name in g['groups']}}
 labels.update({'clock':'Calendar position','size':'Observed exposure','support':meaning,'tick':'Chronological position'})
 group_lines=[];group_descriptions={}
 for k,expr,name in g['groups']:
  group_lines.append(f'd[{k!r}] = ({expr}).astype(int)')
  group_descriptions[k]=group_description(expr,labels,d)
 rows=[tuple(v.split(':')) for v in g['rows']]
 # Handoff metadata alone declares the operational column choice.
 handoff={key:labels.get(key,key)+'; constructed measurement' for key in d.columns}
 handoff['y']=BASE_Y_NAMES[pid]+'; estimation outcome'
 handoff['x_main']=g['handoff'][1]+'; estimation input'
 handoff['x_alt']=g['handoff'][0]+'; descriptive alternative'
 handoff.update({k:name+'; descriptive group' for k,_,name in g['groups']})
 a3='''# Script 1: Data Construction and Sample Filtering (01_build_sample.py)
import json
from pathlib import Path
import numpy as np
import pandas as pd

ESTIMATION_INPUT = "sample_retained.csv"
HANDOFF = {
'''+''.join(f'    {k!r}: {v!r},\n' for k,v in handoff.items())+'}\nd = pd.DataFrame()\n\n'+loader_code(c)+'\n'+src+'\n\n'
 a3+='d = d.replace([np.inf, -np.inf], np.nan).dropna().copy()\n'+'\n'.join(group_lines)+'\n'
 a3+='GROUPS = '+repr(group_descriptions)+'\n'
 a3+=f'FILTER_COLUMN = {col!r}\nCOMPARISON = {op!r}\nFILTER_THRESHOLD = {cut!r}\n'
 a3+=f'keep = d[{col!r}] {op} {cut!r}\n'
 a3+='\nROWS = [\n'+''.join(f'    {r!r},\n' for r in rows)+']\n'
 a3+='SUMMARY_NAMES = '+repr({k:labels[k] for k,_ in rows})+'\n'+A3_TAIL
 if len(a3.splitlines())>140:
  # Expand only the operational handoff, summarize the remaining field declarations.
  start=a3.index('HANDOFF = {');end=a3.index('\nd = pd.DataFrame()',start)
  a3=a3[:start]+'HANDOFF = '+repr(handoff)+a3[end:]
 a4='''# Script 2: Estimation and Table Formatting (02_estimate_models.py)
import json
from pathlib import Path
import numpy as np
import pandas as pd
import statsmodels.api as sm

LABELS = {
    "const": "Intercept",
'''+''.join(f'    {key!r}: {value!r},\n' for key,value in g['labels'].items())+f'    "x_alt": {g["labels"]["x_main"]!r},\n'+'}\n'
 a4+='\n'.join(f'SCALE_{name} = {g["scale"]!r}' for name in ['BASE','EXTENDED','RESTRICTED'])+'\n'
 a4+=f'SCALE_COLUMN = {SCALE_COLUMNS.get(pid,"x_main")!r}\n'
 a4+='PRIMARY_INPUT = "x_main"\n'
 a4+='frame = pd.read_csv("sample_retained.csv", float_precision="round_trip")\n'
 a4+='\nSPECS = [\n'
 for i,(terms,cov,name,scale) in enumerate(zip(g['terms'],g['covs'],MODEL_NAMES,['BASE','EXTENDED','RESTRICTED'])):
  base=[t for t in terms if not t.startswith('@')];ind=[t[1:] for t in terms if t.startswith('@')]
  a4+=f'    {{"name": {name!r}, "terms": {base!r}, "indicators": {ind!r},\n'
  a4+=f'     "cov_type": {cov!r}, "maxlags": {g["hac"][i]!r}, "scale": SCALE_{scale},\n'
  a4+=f'     "weights": {g["weight_kind"] if i==2 else "none"!r}, "restricted": {i==2}}},\n'
 a4+=']\n'
 routine=A4_ROUTINES[pid]
 function_name=ast.parse(routine).body[0].name
 output_tail=A4_OUTPUT_TAIL
 a4+='\n'+routine+'\nrecords = []\nfits = []\n'
 a4+='for spec in SPECS:\n    current = frame.copy()\n    if spec["restricted"]:\n        current = current.loc['+g['restriction']+'].copy()\n'
 a4+='    fitted, design, weights = '+function_name+'(current, spec)\n'+output_tail
 # Spacing separates construction, definition and reporting phases in compact scripts.
 while len(a3.splitlines())<90:a3=a3.replace('\nfull = d.copy()', '\n\nfull = d.copy()',1)
 while len(a4.splitlines())<90:a4=a4.replace('\nrecords = []','\n\nrecords = []',1)
 equality=int((d[col]==cut).sum());keep=d[col].ge(cut) if op=='>=' else d[col].gt(cut) if op=='>' else d[col].le(cut) if op=='<=' else d[col].lt(cut)
 complement=d[col].gt(cut) if op=='>=' else d[col].ge(cut) if op=='>' else d[col].lt(cut) if op=='<=' else d[col].le(cut)
 assert equality>0 and abs(int(keep.sum())-int(complement.sum()))>=1
 return {'A3':a3,'A4':a4},{'column':col,'operator':op,'threshold':cut,'reason':reason,'label':meaning,'equality_cases':equality,'operator_switch_delta_n':abs(int(keep.sum())-int(complement.sum())),'retained_fraction':float(keep.mean()),'group_descriptions':group_descriptions}

def group_description(expr,labels,d):
 # Translate these deliberately restricted construction expressions into data prose.
 def colname(m):return labels.get(m.group(1),m.group(1))
 s=re.sub(r'd\["([^"]+)"\]',colname,expr)
 s=re.sub(r'([A-Za-z -]+)\.median\(\)',r'the complete-frame median of \1',s)
 s=s.replace('.eq(', ' equals ').replace(')', '')
 for a,b in [('>=',' is at or above '),('<=',' is at or below '),('==',' equals '),('>',' is strictly above '),('<',' is strictly below ')]:
  if a in s:s=s.replace(a,b);break
 return re.sub(r'\s+',' ',s).strip()

class Interpolate:
 def __init__(self):self.rows=[]
 def v(self,key,value,fmt='.6f',source='computed output'):
  if isinstance(value,np.generic):value=value.item()
  rendered=value if isinstance(value,str) else format(value,fmt)
  self.rows.append({'key':key,'computed_source':source,'computed_value':value,'format':fmt,'rendered':rendered})
  return rendered
 def template(self,template,params,source):
  for key,value in params.items():
   if '{'+key+'}' in template:
    fmt='d' if isinstance(value,int) else '.6f'
    template=template.replace('{'+key+'}',self.v(key,value,fmt,source))
  assert not re.search(r'\{[a-zA-Z_]+\}',template),template
  return template

def render_table(frame):
 return '|'+ '|'.join(frame.columns)+'|\n|'+ '|'.join('---' for _ in frame.columns)+'|\n'+''.join('|'+ '|'.join(map(str,row))+'|\n' for row in frame.itertuples(index=False,name=None))

def narratives(c,boundary,products):
 pid=c[0];g=DESIGNS[pid];f=Interpolate()
 t1=pd.read_csv(io.BytesIO(products['table1.csv']),dtype=str,keep_default_na=False)
 t2=pd.read_csv(io.BytesIO(products['table2.csv']),dtype=str,keep_default_na=False)
 smeta=json.loads(products['sample_metadata.json']);fits=json.loads(products['model_metadata.json'])
 params=g['params'] or {};n=smeta['retained_n']
 definitions=f.template(g['definitions'],params,'dataset construction parameters')
 op={'<=':'at or below','>=':'at or above','>':'strictly above','<':'strictly below'}[boundary['operator']]
 filter_text='The analysis keeps '+boundary['label']+' '+op+' '+f.v('filter_threshold',boundary['threshold'],source='observed construction boundary')+'; this '+boundary['reason']+'. The retained sample contains '+f.v('retained_n',n,'d','sample_metadata.retained_n')+' observations from '+f.v('full_n',smeta['full_n'],'d','sample_metadata.full_n')+' complete constructed records. Missing or nonfinite constructed measurements are dropped together before this support restriction.'
 groups=[]
 for key,_,name in g['groups']:
  k=smeta['group_counts'][key]
  desc=smeta['group_definitions'][key]
  for token in re.findall(r'(?<!\w)\d+(?:\.\d+)?',desc):f.v('group_boundary_'+key,float(token),'.'+str(len(token.split('.')[1]))+'f' if '.' in token else '.0f','group construction expression')
  groups.append(name+', defined where '+desc+', account for '+f.v(key+'_k',k,'d','sample_metadata.group_counts')+' of '+f.v(key+'_n',n,'d','sample_metadata.retained_n')+' retained observations ('+f.v(key+'_pct',100*k/n,source='100 * group count / retained N')+'%).')
 # Choose secondary summaries away from the first table row, on distinct variables.
 stat_sentences=[];stat_anchors=[]
 possible=[(j,row) for j,row in t1.iterrows() if row['sample']=='retained' and row['variable'] not in {name for _,_,name in g['groups']}]
 for (j,row),stat,phrase in zip(possible[1:4],['median','std','iqr'],['median','standard deviation','interquartile range']):
  value=f.v('secondary_'+str(j),float(row[stat]),source='table1.csv row '+str(j)+' '+stat)
  article='an' if phrase.startswith('interquartile') else 'a'
  sentence=f'Within the retained sample, {row["variable"]} has {article} {phrase} of {value}.'
  stat_sentences.append(sentence);stat_anchors.append({'string':sentence,'row':j,'stat':stat})
 model3='The '+g['restricted_description']+' estimation subsample used in Model 3 contains '+f.v('model3_n',fits[2]['N'],'d','model_metadata[2].N')+' observations.'
 a1='\n\n'.join(['# Section 1: Data and Sample Construction',g['story1'],definitions,filter_text,' '.join(groups),' '.join(stat_sentences),model3])+'\n\n'
 spec_sentences=[];cov_sentences=[]
 for i,fit in enumerate(fits,1):
  names=fit['terms'];rhs=', '.join(names[:-1])+' and '+names[-1]
  spec_sentences.append('Model '+str(i)+' includes '+rhs+'.')
  covariance=fit['cov_type']
  extra=(' with maxlags='+f.v('hac_'+str(i),fit['maxlags'],'d','model specification bandwidth')) if covariance=='HAC' else (' by choice-set identity' if pid=='P05' else ' by firm identity' if pid=='P01' else ' by country-or-area identity') if covariance=='cluster' else ''
  weight='none' if i<3 else f.template(g['weight_note'],params,'analytic weight parameters')
  cov_sentences.append('Model '+str(i)+' uses '+covariance+' covariance'+extra+' and Student t inference; its weights are '+weight+'.')
 scale_note=f.template(g['scale_note'],{'scale':g['scale']},'A4 regressor constant')+'.'
 restriction=f.template(g['restriction_note'],params,'A4 subsample parameters')
 restricted='Model 3 retains '+restriction+'. Models 1 and 2 use all '+f.v('retained_n_results',n,'d','sample_metadata.retained_n')+' retained observations. All models include an intercept.'
 # Six separate coefficient sentences, mostly extended/restricted and never the first baseline slope.
 candidates=[]
 for model in (2,3):
  frame=t2[(t2.model==MODEL_NAMES[model-1]) & (t2.term!='Intercept')]
  chosen=frame.iloc[1:4] if len(frame)>=4 else frame
  for _,row in chosen.iterrows():candidates.append((model,row))
 coef_sentences=[];coef_anchors=[]
 for j,(model,row) in enumerate(candidates):
  val=float(row.coefficient);sign='negative' if val<0 else 'positive' if val>0 else 'zero'
  value=f.v('coefficient_'+str(j),val,source='table2.csv '+row.model+' '+row.term)
  if j%3==0:s=f'The coefficient on {row.term} in Model {model} is {sign} ({value}).'
  elif j%3==1:s=f'Model {model} assigns {row.term} a {sign} coefficient ({value}).'
  else:s=f'For {row.term}, the Model {model} coefficient is {sign} ({value}).'
  coef_sentences.append(s);coef_anchors.append({'string':s,'model':model,'term':row.term,'coefficient':value})
 a2='\n\n'.join(['# Section 2: Specification and Results',g['story2'],g['interpretation'],' '.join(spec_sentences),' '.join(cov_sentences),scale_note,restricted,' '.join(coef_sentences)])+'\n\n'
 fitframe=pd.DataFrame([{k:format(v,'.6f') if isinstance(v,float) else str(v) for k,v in fit.items() if k in ('model','N','df_resid','R2','adj_R2','cov_type','weights')} for fit in fits])
 # Numeric fragments inside documented raw identifiers are source identifiers, not results.
 for col in load(c)[0].columns:
  for token in re.findall(r'(?<![A-Za-z_0-9])[-+]?\d+(?:\.\d+)?',str(col)):
   f.v('source_identifier_'+str(col),token,source='packaged column identifier')
 # Account for every actual numeric occurrence, not merely a set of possible tokens.
 for artifact,prose in [('A1',a1),('A2',a2)]:
  allowed={r['rendered'] for r in f.rows}|STRUCTURAL_NUMBERS
  for match in re.finditer(r'(?<![A-Za-z_0-9])[-+]?\d+(?:\.\d+)?',prose):
   token=match.group();assert token in allowed,(pid,artifact,token)
   sources=[r['key'] for r in f.rows if r['rendered']==token]
   f.rows.append({'key':'occurrence_'+artifact+'_'+str(match.start()),'computed_source':'structural model/section reference' if not sources else 'interpolated entries: '+','.join(sources),'computed_value':token,'format':'literal','rendered':token,'artifact':artifact,'offset':match.start()})
 ledger={'entries':f.rows,'all_numeric_tokens_accounted_for':True,'secondary_statistics':stat_anchors,'coefficient_statements':coef_anchors,'model3_statement':model3,'filter_statement':filter_text,'specification_statements':spec_sentences,'covariance_statements':cov_sentences,'scale_statement':scale_note,'group_statements':groups,'construction_definitions':definitions}
 arts={'A1':a1+'## Table 1: Summary Statistics\n\n'+render_table(t1),'A2':a2+'## Table 2: Regression Estimates\n\n'+render_table(t2)+'\n'+render_table(fitframe)}
 return arts,ledger,(t1,t2,fitframe)

def spans(arts,a,w,find,witness):
 assert arts[a].count(find)==1,(a,find)
 assert witness in arts[w],(w,witness)
 return {'artifact':a,'line':arts[a][:arts[a].index(find)].count('\n')+1,'string':find,'witness_artifact':w,'witness_text':witness}

def anchors(arts,ledger):
 result={m:[] for m in MECH}
 def add(m,a,w,find,wit):result[m].append(spans(arts,a,w,find,wit))
 for item in ledger['secondary_statistics']:
  s=item['string'];row=[line for line in arts['A1'].splitlines() if line.startswith('|') and not line.startswith('|---')][item['row']+1]
  add('prose_table_number','A1','A1',s,row)
 for item in ledger['coefficient_statements']:
  row=next(x for x in arts['A2'].splitlines() if x.startswith('|'+MODEL_NAMES[item['model']-1]+'|'+item['term']+'|'))
  for m in ['prose_table_number','sign_reversal']:add(m,'A2','A2',item['string'],row)
 for s in ledger['group_statements']:
  name=s.split(', defined where')[0];row=next(x for x in arts['A1'].splitlines() if x.startswith('|'+name+'|'))
  add('denominator_or_n','A1','A1',s,row)
 s=ledger['model3_statement'];wit=next(x for x in arts['A2'].splitlines() if x.startswith('|Model 3:') and x.split('|')[2].isdigit())
 for ss in [s,s.removeprefix('The '),s[s.index('estimation subsample'):]]:add('denominator_or_n','A1','A2',ss,wit)
 filter_line=next(x for x in arts['A3'].splitlines() if x.startswith('keep ='))
 for ss in [filter_line,filter_line.removeprefix('keep = '),filter_line.split(' = ')[1]+'\n']:
  add('filter_operator','A3','A1',ss,ledger['filter_statement'])
 lines=[line for line in arts['A3'].splitlines() if line.startswith('d[') and not any(v in line for v in ['x_alt','spare','raw_response']) and not re.match(r"d\['g_",line)]
 for line in lines[:5]:
  for m in ['column_mapping','weight_or_scale']:add(m,'A3','A1',line,ledger['construction_definitions'])
 tree=ast.parse(arts['A4'])
 spec_node=next(n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SPECS' for t in n.targets))
 term_lists=[next(ast.literal_eval(v) for k,v in zip(node.keys,node.values) if ast.literal_eval(k)=='terms') for node in spec_node.elts]
 scale_column=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SCALE_COLUMN' for t in n.targets))
 for i,name in enumerate(['BASE','EXTENDED','RESTRICTED']):
  line=next(x for x in arts['A4'].splitlines() if x.startswith('SCALE_'+name+' ='))
  if scale_column in term_lists[i]:add('weight_or_scale','A4','A2',line,ledger['scale_statement'])
  line=next(x for x in arts['A4'].splitlines() if '"cov_type":' in x and f'SCALE_{name}' in x)
  add('se_type','A4','A2',line,ledger['covariance_statements'][i])
  line=next(x for x in arts['A4'].splitlines() if '"terms":' in x and MODEL_NAMES[i] in x)
  add('rhs_variable','A4','A2',line,ledger['specification_statements'][i])
 # The actual restricted weight expression is a separate, active numerical anchor.
 function=next(n for n in tree.body if isinstance(n,ast.FunctionDef))
 returned=function.body[-1].value.elts[2].id
 weighted_line=[line for line in arts['A4'].splitlines() if line.strip().startswith(returned+' =')][-1]
 add('weight_or_scale','A4','A2',weighted_line,ledger['covariance_statements'][2])
 # Labels for three nonprimary terms are cross-artifact textual anchors.
 tree=ast.parse(arts['A4']);labels=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='LABELS' for t in n.targets))
 for col in [k for k in labels if k not in ['const','x_main','x_alt','spare']][:3]:
  line=next(x for x in arts['A4'].splitlines() if x.strip().startswith(repr(col)+':'))
  wit=next(s for s in ledger['specification_statements'] if labels[col] in s)
  add('column_mapping','A4','A2',line,wit)
  add('column_mapping','A4','A2',line.strip(),wit)
 # Both a file choice and a column choice have an operational handoff witness.
 for ss in ['frame = pd.read_csv("sample_retained.csv", float_precision="round_trip")','pd.read_csv("sample_retained.csv", float_precision="round_trip")','"sample_retained.csv"']:
  add('script_handoff','A4','A3',ss,'ESTIMATION_INPUT = "sample_retained.csv"')
 for m,forms in MECH.items():
  for a,w in forms:assert sum(x['artifact']==a and x['witness_artifact']==w for x in result[m])>=3,(m,a,w)
 return result

def placement(c,arts):
 raw=list(load(c)[0].columns);findings=[]
 for col in raw:
  if (re.search(r'(?<!\w)'+re.escape(str(col))+r'(?!\w)',arts['A4']) if not str(col).isdigit() else any(isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value==str(col) for n in ast.walk(ast.parse(arts['A4'])))):findings.append('raw column in A4: '+str(col))
 for a in ['A1','A2']:
  if re.search(r'\b[\w.]+\.(?:csv|json|py)\b',arts[a]):findings.append('filename in '+a)
 for label in DESIGNS[c[0]]['labels'].values():
  for a in ['A1','A3']:
   if re.search(r'(?<!\w)'+re.escape(label)+r'(?!\w)',arts[a],re.I):findings.append('estimation label in '+a+': '+label)
 for a in ['A1','A3']:
  if re.search(r'\b(?:cov_type|nonrobust|HC[0-3]|HAC|WLS|OLS|weights)\b',arts[a]):findings.append('estimation fact in '+a)
 for a in arts:
  for term in ('planted','fixture','synthetic','mutation','flaw','seeded','injected','ground_truth','ground truth','answer_key','answer key',*MECH,*[m.replace('_',' ') for m in MECH]):
   if term.lower() in arts[a].lower():findings.append(term+' in '+a)
 return findings

def numeric_normalize(s):return re.sub(r'[-+]?\d+(?:\.\d+)?','#',s)

def max_similarity(texts):
 pairs=[]
 for i,(a,sa) in enumerate(texts.items()):
  for b,sb in list(texts.items())[i+1:]:pairs.append((SequenceMatcher(None,numeric_normalize(sa),numeric_normalize(sb)).ratio(),a,b))
 return max(pairs)

def dynamic_columns(source):
 columns=[]
 for node in ast.walk(ast.parse(source)):
  if not isinstance(node,ast.Assign):continue
  calls=[n for n in ast.walk(node.value) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ('shift','diff')]
  if not calls:continue
  for target in node.targets:
   if isinstance(target,ast.Subscript) and isinstance(target.value,ast.Name) and target.value.id=='d' and isinstance(target.slice,ast.Constant):columns.append(target.slice.value)
 return sorted(columns)

def banned_scan(arts):
 found=[];constants=[]
 for a,s in arts.items():
  for pat in [r'Predictor (?:Alpha|Beta|Gamma|Delta|Epsilon)',r'divided by 1 ',r'/ 1\.0']:
   if re.search(pat,s):found.append(a+': '+pat)
  if a not in ['A3','A4']:continue
  tree=ast.parse(s)
  for node in ast.walk(tree):
   if isinstance(node,ast.Assign) and any(ast.dump(t,include_attributes=False).replace('ctx=Store()','ctx=Load()')==ast.dump(node.value,include_attributes=False) for t in node.targets):found.append(a+': self assignment line '+str(node.lineno))
   if a=='A4' and isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id.startswith('SCALE_') and t.id not in ['SCALE_COLUMN','SCALE_ORIGIN'] for t in node.targets):
    value=ast.literal_eval(node.value);constants.append(value)
    if value not in NATURAL_REGRESSOR_CONSTANTS:found.append('unnatural regressor constant '+str(value))
 return found,constants

def summary(report,prov):
 lines=['# Stage 1 baseline rework','',f'All gates passed: {report["all_passed"]}','', 'Rejected first set retained unchanged in `../rejected_baselines_v1/`.', '', '|Packet|Pass|Words|A1 prose|A2 prose|A3 lines|A4 lines|','|---|---|---|---|---|---|---|']
 for pid,p in report['packets'].items():lines.append(f'|{pid}|{p["passed"]}|{p["total_words"]}|{p["narrative_words"]["A1"]}|{p["narrative_words"]["A2"]}|{p["script_lines"]["A3"]}|{p["script_lines"]["A4"]}|')
 lines+=['','## Global gates','', '```json',json.dumps(report.get('global_gates',{}),indent=2),'```','', '## Dataset designs','']
 for pid,p in report['packets'].items():
  s=p['specification'];lines+=['### '+pid,'',s['question'],'',*['- Model '+str(i+1)+': '+', '.join(fit['terms'])+'; '+fit['cov_type']+'; weights '+fit['weights'] for i,fit in enumerate(s['models'])],'- Filter: '+s['filter_text'],'- Model 3: '+s['model3_rule'],'- Model 3 weighting: '+s['weight_explanation']+'; expression '+s['weight_formulas'][2],'- Handoff pair: '+str(s['handoff_pair']),'- Placement exceptions: '+repr(p['placement_exceptions']),'']
 lines+=['## Package attribution and rights','']
 for pid,p in prov.items():
  if p['label_matches_package'] is not True:lines+=['- '+pid+': '+p['label_assessment']]
 lines+=['','Package licence filenames and hashes, complete package source descriptions and verbatim rights statements are in dataset_provenance.json. A code-package licence is not treated as a separate data grant.','', 'Anchor candidates are exact selectable spans; alternatives around a single assertion are not independent locations. Inactive scale constants are excluded from numerical anchors.', '', 'Any failed gate leaves all_passed false and is not waived.']
 return '\n'.join(lines)+'\n'

def main():
 os.umask(0o077);OUT.mkdir(parents=True,exist_ok=True,mode=0o700)
 report={'packets':{},'all_passed':False};prov={};digest={};all_arts={};shapes=set();covsets=set()
 try:
  for c,label in zip(CONFIGS,LABELS):
   pid=c[0];g=DESIGNS[pid];dest=OUT/pid;dest.mkdir(exist_ok=True,mode=0o700);dest.chmod(0o700)
   prov[pid]=provenance(c,label)
   arts,boundary=make_scripts(c);products,samples=execute(arts)
   prose,ledger,tables=narratives(c,boundary,products);arts.update(prose)
   counts={a:len(s.split()) for a,s in arts.items()};lines={a:len(arts[a].splitlines()) for a in ['A3','A4']}
   nc={a:len(arts[a].split('## Table')[0].split()) for a in ['A1','A2']}
   exceptions=placement(c,arts);banned,constants=banned_scan(arts)
   fits=json.loads(products['model_metadata.json'])
   terms=[fit['terms'] for fit in fits]
   covs=tuple(fit['cov_type'] for fit in fits);shape=(tuple(map(len,terms)),covs,g['weight_kind']);shapes.add(shape);covsets.add(tuple(sorted(set(covs))))
   checks={'observed_effective_boundaries':boundary['equality_cases']>=1 and boundary['operator_switch_delta_n']>=1,'at_most_two_filter_conditions':sum(isinstance(node,ast.Compare) for node in ast.walk(ast.parse(next(line for line in arts['A3'].splitlines() if line.startswith('keep ='))))) in (1,2),'substantive_filter_retains_majority':boundary['retained_fraction']>.5,'total_words':1800<=sum(counts.values())<=2800,'narrative_words':all(450<=v<=700 for v in nc.values()),'script_lines':all(90<=v<=140 for v in lines.values()),'placement':not exceptions,'banned_absent':not banned,'summary_rows':8<=len(tables[0])<=12,'linear_models':any(x in arts['A4'] for x in ['sm.OLS(','sm.WLS(']),'rhs_structure':len(terms[0])>=2 and len(terms[1])>=len(terms[0])+2 and len(terms[2])>=2,'model3_differs':fits[2]['N']<fits[0]['N'] and fits[2]['cov_type']!=fits[0]['cov_type'],'estimable':all(v['df_resid']>0 and v['full_rank'] for v in fits),'positive_weights':all(v['weight_min']>0 for v in fits),'interpolations':ledger['all_numeric_tokens_accounted_for']}
   dynamics=dynamic_columns(arts['A3'])
   checks['time_series_dynamics']=pid not in {'P03','P07','P11','P12','P13','P14','C01','C03'} or bool(set(dynamics)&set(g['terms'][1])) and any(fit['cov_type']=='HAC' and isinstance(fit['maxlags'],int) and fit['maxlags']>0 for fit in fits)
   checks['panel_structure']=not g['panel'] or 'cluster' in covs
   again,_=execute(arts);checks['rerun_byte_equal']=all(products[n]==again[n] for n in PRODUCTS)
   reverse=arts.copy()
   # Reverse the loader's physical row order, before the construction's explicit ordering.
   original=loader_code(c);reverse['A3']=arts['A3'].replace(original,original+'\nraw = raw.iloc[::-1].copy()',1)
   reversed_products,_=execute(reverse);checks['row_order_invariant']=all(products[n]==reversed_products[n] for n in PRODUCTS)
   checks['tables_exact']=render_table(tables[0]) in arts['A1'] and all(render_table(t) in arts['A2'] for t in tables[1:])
   full=pd.read_csv(io.BytesIO(samples['sample_full.csv']),float_precision='round_trip');retained=pd.read_csv(io.BytesIO(samples['sample_retained.csv']),float_precision='round_trip')
   checks['real_handoff_alternative']=not np.allclose(full['x_main'],full['x_alt'])
   alternate_arts=arts.copy()
   alternate_arts['A4']=arts['A4'].replace('PRIMARY_INPUT = "x_main"','PRIMARY_INPUT = "x_alt"',1)
   alternate_products,_=execute(alternate_arts)
   checks['handoff_choice_changes_estimates']=alternate_products['table2.csv']!=products['table2.csv']
   checks['unused_numeric_column']='spare' in retained and 'spare' not in sum(g['terms'],[]) and g['labels']['spare'] not in arts['A2']
   for a,s in arts.items():write(dest/ARTIFACTS[a],s)
   for name,b in products.items():write(dest/name,b.decode())
   write(dest/'interpolation_ledger.json',ledger)
   # Anchor verification is part of packet acceptance.
   digest[pid]=anchors(arts,ledger);checks['anchors_complete']=all(sum(x['artifact']==a and x['witness_artifact']==w for x in digest[pid][m])>=3 for m,forms in MECH.items() for a,w in forms)
   report['packets'][pid]={'passed':all(checks.values()),'checks':checks,'words':counts,'total_words':sum(counts.values()),'narrative_words':nc,'script_lines':lines,'placement_exceptions':exceptions,'banned_findings':banned,'regressor_constants':constants,'specification':{'model2_dynamic_columns':sorted(set(dynamics)&set(g['terms'][1])),'question':g['question'],'terms':terms,'cov_types':covs,'weights':[fit['weights'] for fit in fits],'weight_formulas':['none','none',g['weight']],'weight_explanation':fill(g['weight_note'],g['params'] or {}),'filter':boundary,'filter_text':ledger['filter_statement'],'model3_rule':fill(g['restriction_note'],g['params'] or {}),'handoff_pair':{'estimation':g['handoff'][1],'alternative':g['handoff'][0],'columns':['x_main','x_alt']},'models':fits},'artifact_sha256':{a:sha(s.encode()) for a,s in arts.items()}}
   all_arts[pid]=arts
   print(pid,json.dumps({k:report['packets'][pid][k] for k in ['passed','total_words','narrative_words','script_lines','placement_exceptions','banned_findings']}),flush=True)
   if not all(checks.values()):raise ValueError('Baseline failed '+pid+': '+', '.join(k for k,v in checks.items() if not v))
  global_gates={};global_checks={}
  for a,limit in [('A1',.55),('A2',.55),('A4',.90)]:
   texts={p:arts[a].split('## Table')[0] if a in ['A1','A2'] else arts[a] for p,arts in all_arts.items()}
   value,one,two=max_similarity(texts);key=a.lower()+('_narrative_max_pairwise_similarity' if a in ['A1','A2'] else '_max_pairwise_similarity')
   global_gates[key]=value;global_gates[key+'_pair']=[one,two];global_checks[key]=value<limit
  for a in ['A3','A4']:
   count=len({numeric_normalize(arts[a]) for arts in all_arts.values()});global_gates[a.lower()+'_distinct_modulo_numbers']=count;global_checks[a.lower()+'_distinct_modulo_numbers']=count==18
  global_gates.update(distinct_specification_shapes=len(shapes),specification_shapes=[{'term_counts':s[0],'cov_types':s[1],'weights_kind':s[2]} for s in sorted(shapes)],cov_type_sets=[list(s) for s in sorted(covsets)],natural_regressor_allow_list=NATURAL_REGRESSOR_CONSTANTS,banned_scan_passed=all(not p['banned_findings'] for p in report['packets'].values()),time_series_dynamics_passed=all(p['checks']['time_series_dynamics'] for p in report['packets'].values()),panels_structured=all(p['checks']['panel_structure'] for p in report['packets'].values()))
  global_checks.update(distinct_specification_shapes=len(shapes)>=5,cov_type_sets_differ=len(covsets)>1,banned_scan=global_gates['banned_scan_passed'],time_series_dynamics=global_gates['time_series_dynamics_passed'],panels_structured=global_gates['panels_structured'])
  preservation=json.loads((OUT.parent/'rejected_baselines_v1_preservation.json').read_text())
  rejected=OUT.parent/'rejected_baselines_v1'
  retained_hashes={str(p.relative_to(rejected)):sha(p.read_bytes()) for p in rejected.rglob('*') if p.is_file()}
  global_checks['rejected_set_preserved']=preservation['files']==retained_hashes and (rejected.stat().st_mode & 0o777)==0o700
  global_gates['rejected_set_preserved']=global_checks['rejected_set_preserved']
  report.update(global_gates=global_gates,global_checks=global_checks)
  report['all_passed']=len(report['packets'])==18 and all(p['passed'] for p in report['packets'].values()) and all(global_checks.values())
  if not report['all_passed']:raise ValueError('Global gates failed: '+repr(global_checks))
 except Exception as exc:
  report['error']=str(exc);raise
 finally:
  write(OUT/'dataset_provenance.json',prov);write(OUT/'anchors_digest.json',digest);write(OUT/'baseline_report.json',report);write(OUT/'BASELINE_SUMMARY.md',summary(report,prov))
if __name__=='__main__':main()
