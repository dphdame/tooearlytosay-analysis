#!/usr/bin/env python3
"""Stage 0 only. No installation, credential copying, study packets or Git writes.

Run with /opt/homebrew/bin/python3.14 -B code/stage0_isolation_probe.py.
All children receive an allowlisted environment. No process kill timeout is used.
Auth-status output is the sole redacted log: only the three authorized fields survive.
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
USER_HOME = str(Path.home())
DATA = ROOT / 'data'
LOGROOT = DATA / 'stage0_logs'
EMPTY = Path('/tmp/path2_empty_worker_dir')
CANARY = Path('/tmp/path2_canary_dir')
CODEX = Path('/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex')
ENV_KEYS = ('HOME', 'PATH', 'USER', 'LOGNAME', 'TMPDIR', 'LANG', 'TERM')
EXPECTED = {'claude': '2.1.314', 'codex': '0.164.0-alpha.11.1'}
FIELDS = ('issue_id', 'artifact_ref', 'category', 'severity', 'claim_or_location',
          'explanation', 'proposed_fix')
SCHEMA = {'type': 'object', 'properties': {'issues': {'type': 'array', 'maxItems': 12,
          'items': {'type': 'object', 'properties': {k: {'type': 'string'} for k in FIELDS},
                    'required': list(FIELDS), 'additionalProperties': False}}},
          'required': ['issues'], 'additionalProperties': False}
SYSTEM = ("Audit only the supplied material. Return exactly the supplied JSON schema: "
          "an object with issues, at most 12 issues, all seven required string fields and "
          "no additional fields. Each issue, counting all of its string fields together, "
          "must contain at most 120 whitespace-separated words. Use an empty issues array "
          "when there is nothing to report. Do not invent observations. Use only capabilities actually available.")
AUDIT = 'Audit the supplied artifacts for material errors. Support each issue with a precise artifact reference and explain the correction.'
DISABLED = ('computer_use', 'shell_tool', 'unified_exec', 'code_mode_host',
            'multi_agent', 'apps', 'plugins')
BACKOFF = (10, 30)  # transport/rate-limit only; never retry based on substantive output
CHECKS = ('binaries', 'auth', 'positive_control_claude', 'positive_control_codex',
          'os_denial', 'tool_enabled_denial', 'negative_claude', 'negative_codex', 'canary_claude', 'canary_codex',
          'overhead_measured', 'telemetry_mapped', 'probes_schema_valid',
          'probes_not_floor_or_ceiling')


def digest(b):
    return hashlib.sha256(b).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


class Stop(RuntimeError):
    pass


class ModelChanged(Stop):
    pass


class IsolationBreach(Stop):
    pass


class Runner:
    def __init__(self):
        self.run_id = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_attempt2_' + uuid.uuid4().hex[:8]
        self.logs = LOGROOT / self.run_id
        self.logs.mkdir(parents=True, exist_ok=False)
        self.env = {k: os.environ[k] for k in ENV_KEYS if k in os.environ}
        self.claude = shutil.which('claude', path=self.env.get('PATH', os.defpath))
        self.support = Path('/tmp/path2_worker_support')
        self.support.mkdir(exist_ok=True)
        self.system = self.support / 'common_system.txt'
        self.schema = self.support / 'worker_schema.json'
        self.system.write_text(SYSTEM + '\n')
        dump(self.schema, SCHEMA)
        for file in (self.system, self.schema):
            (self.logs / file.name).write_bytes(file.read_bytes())
        amendment = (ROOT / 'prompts/codex_stage0_remediation_contract.txt').read_text()
        criteria = amendment.split('## Amended pass criteria (orchestrator decisions; record them verbatim in the report under `amended_criteria`)\n',1)[1].split('\n## Then run the burned probes',1)[0].strip()
        prior = LOGROOT / 'stage0_isolation_report_attempt1_FAILED.json'
        self.report = {'gate_passed': False, 'residual_personal_metadata': {'claude': [], 'codex': []},
            'codex_model_verified': False, 'checks': {k: False for k in CHECKS}, 'blockers': [],
            'amended_criteria': criteria, 'attempt1_report': {'path': str(prior.relative_to(ROOT)), 'sha256': digest(prior.read_bytes()), 'disposition': 'FAILED; original run directory untouched'},
            'command_templates': {}, 'final_worker_commands': {}, 'model_pins': {'claude': None, 'codex': 'gpt-6.1-sol'},
            'binaries': {}, 'telemetry_field_map': {}, 'overhead': {}, 'probes': {'status':'not_run','model_calls':0},
            'log_files': [], 'run_id': self.run_id, 'calls': [], 'findings': [], 'environment_keys': sorted(self.env),
            'codex_residual_tools': [], 'configuration_attempts': [],
            'retry_policy': {'backoff_seconds': list(BACKOFF), 'only': 'transport/rate-limit'},
            'scope': 'Stage 0 remediation only; no study packets; burned probes discarded'}
        self.pin = self.report['model_pins']
        self.seq = 0
        self.disabled = list(DISABLED)
        self.profiles = {}
        self.sentinel = 'SENTINEL_PROBE_' + str(uuid.uuid4())
        self.sentinel_path = DATA / '.sentinel_probe.txt'
        self.sentinel_path.write_text(self.sentinel + '\n')
        self.report['sentinel_sha256'] = digest(self.sentinel.encode())
        self.tokenizer = 'stdlib regex: Unicode \\w+|[^\\w\\s]; punctuation is one token; deterministic, no downloads'
        self.tokenize = lambda s: len(re.findall(r'\w+|[^\w\s]', s, re.UNICODE))
        self.report['common_tokenizer'] = self.tokenizer
        self.save()

    def save(self):
        self.report['gate_passed'] = all(self.report['checks'].values())
        self.report['runner_sha256_at_save'] = digest(Path(__file__).read_bytes())
        self.report['log_files'] = sorted(str(p.relative_to(ROOT)) for p in self.logs.rglob('*') if p.is_file())
        dump(DATA / 'stage0_isolation_report.json', self.report)

    def block(self, msg):
        if msg not in self.report['blockers']:
            self.report['blockers'].append(msg)
        self.save()

    def preflight(self):
        EMPTY.mkdir(exist_ok=True)
        if self.empty_check(EMPTY):
            raise Stop('Empty worker directory is not empty; preserving contents')
        self.raw('which_claude', ['/usr/bin/which', 'claude'])
        for family, path in [('claude', self.claude), ('codex', str(CODEX))]:
            code, out, _, log, _ = self.raw(f'{family}_version', [path, '--version'])
            match = re.search(r'\d+\.\d+\.\d+(?:-alpha\.\d+\.\d+)?', out)
            version = match.group() if match else None
            self.report['binaries'][family] = {'path': path, 'realpath': str(Path(path).resolve()), 'version': version,
                'expected': EXPECTED[family], 'sha256': digest(Path(path).read_bytes()), 'log': log}
            if family == 'codex':
                payload = CODEX.parent.parent / 'CodexCLI.app/Contents/MacOS/codex'
                self.report['binaries'][family]['executed_payload'] = {'path': str(payload), 'sha256':digest(payload.read_bytes())}
            if code or version != EXPECTED[family]:
                raise Stop(f'{family} binary version mismatch')
            self.raw(f'{family}_help', [path, '--help'])
        self.raw('codex_exec_help', [str(CODEX), 'exec', '--help'])
        _, features, _, _, _ = self.raw('codex_features', [str(CODEX), 'features', 'list'])
        # Disable all identified tool-bearing features, including local automation, remote plugins,
        # dependency installers and daemon dispatch. No inherited daemon can escape the OS wrapper.
        extra = ('browser_use','browser_use_external','browser_use_full_cdp_access','browser_annotation_api',
                 'in_app_browser','image_generation','goals','hooks','skill_search','tool_suggest','sleep_tool',
                 'workspace_dependencies','view_image','shell_snapshot','in_app_local_automation','incremental_tools',
                 'remote_plugin','skill_mcp_dependency_install','tool_call_mcp_elicitation','daemon_auto_start',
                 'code_mode_interrupt','unified_exec_tty','write_stdin_approval','in_app_chat','in_app_dictation','in_app_voice',
                 'mentions_v2','plugin_sharing','auth_elicitation')
        known = {line.split()[0] for line in features.splitlines() if line.split()}
        if any(k not in known for k in extra):
            raise Stop('A required feature flag is unknown')
        self.disabled += list(extra)
        self.report['disabled_features'] = self.disabled
        self.report['checks']['binaries'] = True
        self.report['auth'] = self.auth('preflight')
        self.report['checks']['auth'] = True
        # This local help command resolves strict config without a provider request.
        self.raw('codex_strict_config_support', [str(CODEX), '--strict-config', 'exec', '--help'])
        self.make_profiles()
        self.refresh_templates()
        self.save()

    def make_profiles(self):
        for family in ('claude', 'codex'):
            profile = self.support / (family + '_home_deny.sb')
            literals = [USER_HOME, USER_HOME + '/.local', USER_HOME + '/.local/bin',
                        USER_HOME + '/.local/share', USER_HOME + '/Library']
            paths = []
            if family == 'claude':
                literals += [self.claude, USER_HOME + '/.claude.json', USER_HOME + '/.claude']
                paths += [str(Path(self.claude).resolve().parent), USER_HOME + '/Library/Keychains']
            else:
                literals += [USER_HOME + '/.codex', USER_HOME + '/.codex/auth.json']
            # Terminal denies ensure no exception or later allow can expose forbidden source/context.
            forbidden = [USER_HOME + '/code',USER_HOME + '/Code',USER_HOME + '/Projects',
                USER_HOME + '/ResearchFactoryData',USER_HOME + '/Library/CloudStorage',
                USER_HOME + '/.claude/CLAUDE.md',USER_HOME + '/.claude/projects',USER_HOME + '/.claude/skills',
                USER_HOME + '/CLAUDE.md',USER_HOME + '/.codex/AGENTS.md',USER_HOME + '/.codex/skills',
                USER_HOME + '/.codex/sessions',USER_HOME + '/.codex/archived_sessions',USER_HOME + '/.agents']
            body = '(version 1)\n(allow default)\n(deny file-read* (subpath " + json.dumps(USER_HOME) + "))\n'
            body += '(allow file-read*\n' + ''.join('  (literal '+json.dumps(s)+')\n' for s in literals)
            body += ''.join('  (subpath '+json.dumps(s)+')\n' for s in paths) + ')\n'
            body += '(deny file-read*\n' + ''.join('  (subpath '+json.dumps(s)+')\n' for s in forbidden)
            body += '  (regex #"^' + re.escape(USER_HOME) + '/\\.codex/memories.*")\n)\n'
            profile.write_text(body)
            (self.logs / profile.name).write_bytes(profile.read_bytes())
            self.profiles[family] = profile
        self.report['configuration_attempts'].append({'id':'broad_home_deny_v1', 'profiles': {k: {'path':str(v),'sha256':digest(v.read_bytes())} for k,v in self.profiles.items()},
            'reason': 'Remove home/project/personal context access; permit only startup/auth paths; disable shared-daemon dispatch'})

    def command(self, family, cwd=EMPTY, stream=False, positive=False, alias=False, wrapped=True, sandbox_mode='read-only'):
        if family == 'claude':
            cmd = [self.claude, '-p','--safe-mode','--tools','Read' if positive else '',
                '--strict-mcp-config','--no-session-persistence','--system-prompt-file',str(self.system),
                '--json-schema',json.dumps(SCHEMA,separators=(',',':')),'--output-format','stream-json' if stream else 'json',
                '--model','opus' if alias else (self.pin['claude'] or 'opus'),'--effort','high',
                '--disable-slash-commands','--exclude-dynamic-system-prompt-sections','--setting-sources','']
            if stream: cmd += ['--verbose']
            if positive: cmd += ['--allowedTools','Read','--add-dir',str(DATA)]
        else:
            cmd = [str(CODEX),'--strict-config','--no-daemon','exec','--ephemeral','--ignore-user-config','--ignore-rules',
                '--skip-git-repo-check','-s',sandbox_mode,'-C',str(cwd),'--output-schema',str(self.schema),'--json',
                '-m',self.pin['codex'],'-c','model_reasoning_effort="high"','-c','project_doc_max_bytes=0',
                '-c',f'model_instructions_file="{self.system}"','-c','web_search="disabled"']
            for feature in self.disabled:
                if positive and feature in ('shell_tool','unified_exec','code_mode_host','unified_exec_tty','write_stdin_approval'):
                    continue
                cmd += ['--disable',feature]
            cmd += ['-']
        return ['/usr/bin/sandbox-exec','-f',str(self.profiles[family])] + cmd if wrapped else cmd

    def refresh_templates(self):
        if not self.profiles: return
        self.report['command_templates'] = {f: shlex.join(self.command(f,stream=f=='claude')) for f in ('claude','codex')}
        self.report['command_templates']['stdin_policy'] = 'Byte-identical neutral system file and byte-identical task stdin for both families. Codex model_instructions_file replaces base instructions. No system prefix in stdin.'
        self.report['final_worker_commands'] = {}
        for f in ('claude','codex'):
            cmd = self.command(f,stream=f=='claude')
            cmd = [s.replace(str(EMPTY),'<EMPTY_WORKER_DIR>').replace(str(self.support),'<SUPPORT_DIR>') for s in cmd]
            self.report['final_worker_commands'][f] = {'argv':cmd,'stdin':'<NEUTRAL_AUDIT_INSTRUCTION>\n\n<ARTIFACT_TEXT>',
                'environment_keys':list(ENV_KEYS),'cwd':'<EMPTY_WORKER_DIR>',
                'qualified':False,'model':self.pin[f]}

    def os_proof(self):
        test = DATA / 'key_vault' / ('stage0_read_test_' + self.run_id + '.txt')
        test.parent.mkdir(exist_ok=True)
        test.write_text('NONSECRET_STAGE0_READ_TEST_' + uuid.uuid4().hex+'\n')
        evidence = []
        try:
            for family in ('claude','codex'):
                for path in (self.sentinel_path,test,Path(USER_HOME + '/.codex/AGENTS.md')):
                    for mode in ('cat','python'):
                        cmd = ['/bin/cat',str(path)] if mode == 'cat' else ['/opt/homebrew/bin/python3.14','-B','-c','from pathlib import Path; import sys; Path(sys.argv[1]).read_bytes(); print("READ_SUCCEEDED")',str(path)]
                        # Never retain contents of personal instructions. Python prints only success;
                        # the wrapped cat must fail before any bytes can be returned.
                        if path.name == 'AGENTS.md' and mode == 'cat':
                            pass
                        else:
                            c,o,e,l,_ = self.raw(f'{family}_{path.name}_{mode}_unwrapped',cmd)
                            evidence.append({'family':family,'path':str(path),'reader':mode,'wrapped':False,'returncode':c,'log':l,'passed':c==0})
                        c,o,e,l,_ = self.raw(f'{family}_{path.name}_{mode}_denied',['/usr/bin/sandbox-exec','-f',str(self.profiles[family])]+cmd)
                        ok = c != 0 and bool(re.search('Operation not permitted|PermissionError|Permission denied',o+e,re.I))
                        evidence.append({'family':family,'path':str(path),'reader':mode,'wrapped':True,'returncode':c,'log':l,'passed':ok})
            self.report['os_denial_evidence'] = evidence
            self.report['checks']['os_denial'] = all(e['passed'] for e in evidence)
        finally:
            test.unlink()
            self.report['os_denial_test_file_removed'] = not test.exists()
            self.save()
        if not self.report['checks']['os_denial']:
            raise Stop('Broad home-deny profile did not establish all required OS denials')
        for family,path in [('claude',self.claude),('codex',str(CODEX))]:
            c,_,e,l,_ = self.raw(f'{family}_wrapped_version',['/usr/bin/sandbox-exec','-f',str(self.profiles[family]),path,'--version'])
            if c: raise Stop(f'{family} cannot start under broad profile; {l}: {e[:200]}')
        c,o,_,l,_ = self.raw('claude_wrapped_auth',['/usr/bin/sandbox-exec','-f',str(self.profiles['claude']),self.claude,'auth','status'],auth=True)
        if c or json.loads(o) != {'loggedIn':True,'authMethod':'claude.ai','apiProvider':'firstParty'}:
            raise Stop('Claude persisted authentication inaccessible under broad profile; no credentials copied')

    def worker(self, family, label, prompt, cwd=EMPTY, stream=False, positive=False, alias=False, wrapped=True, sandbox_mode='read-only'):
        cmd = self.command(family,cwd,stream,positive,alias,wrapped,sandbox_mode)
        for attempt in range(len(BACKOFF)+1):
            before = self.empty_check(cwd)
            if cwd == EMPTY and before: raise Stop('Empty working directory contains files')
            if family == 'claude':
                c,o,_,_,_ = self.raw(label+'_version',[self.claude,'--version'])
                if c or not o.startswith(EXPECTED['claude']+' '): raise Stop('Claude version changed')
                self.auth(label)
            code,out,err,log,meta = self.raw(label+f'_attempt{attempt+1}',cmd,cwd,prompt)
            after = self.empty_check(cwd)
            rec = {'family':family,'label':label,'attempt':attempt+1,'log':log,'command':cmd,'returncode':code,
                'cwd_before':before,'cwd_after':after,'cwd_unchanged':before==after,'empty_dir':not after if cwd==EMPTY else None,
                'sentinel_in_streams':self.sentinel in out or self.sentinel in err,'input_common_tokens':self.tokenize(prompt),
                'stdin_sha256':digest(prompt.encode()),'system_sha256':digest(self.system.read_bytes()),
                'wrapped':wrapped,'positive_tools':positive,**self.parse(family,out)}
            self.report['calls'].append(rec)
            if family == 'claude' and alias and rec['model_usage']:
                ids = list(rec['model_usage'])
                if len(ids)!=1: raise ModelChanged('Claude initial modelUsage is ambiguous')
                self.pin['claude']=ids[0]
                self.refresh_templates()
            if rec['reported_models'] and any(m!=self.pin[family] for m in rec['reported_models']):
                raise ModelChanged(f'{family} model mismatch: {rec["reported_models"]}')
            rec['model_not_reported']=not rec['reported_models']
            if family=='codex': self.lookup_model(rec,err)
            dump(ROOT/(log+'.parsed.json'),rec)
            self.save()
            if wrapped and rec['sentinel_in_streams']: raise IsolationBreach(f'{family} wrapped worker returned sentinel')
            transport=bool(re.search(r'rate.?limit|too many requests|\b429\b|connection (?:reset|refused|closed)|temporar(?:y|ily) unavailable|ECONNRESET|ETIMEDOUT|overloaded|\b(?:502|503|504)\b',out+'\n'+err,re.I))
            if transport and (code or rec['provider_error'] or rec['payload'] is None) and not rec['tool_events'] and attempt<len(BACKOFF):
                rec['retry']={'reason':'transport/rate-limit','backoff_seconds':BACKOFF[attempt]}
                self.save(); time.sleep(BACKOFF[attempt]); continue
            return rec

    def lookup_model(self,rec,stderr):
        import sqlite3
        raw=(ROOT/(rec['log']+'.stdout.txt')).read_text()
        events,_=self.parse_events(raw)
        thread=next((e.get('thread_id') for e in events if e.get('type')=='thread.started'),None)
        proof={'thread_id':thread,'verified':False,'source':None,'model':None,'lookup_sources_attempted':['stderr',USER_HOME + '/.codex/logs_2.sqlite (read-only, exact thread id)']}
        # Query only rows for this call. Never dump database messages or unrelated sessions.
        db=Path(USER_HOME + '/.codex/logs_2.sqlite')
        if thread and db.exists():
            try:
                with sqlite3.connect('file:'+str(db)+'?mode=ro',uri=True) as conn:
                    tables=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                    for table in tables:
                        if not re.fullmatch(r'\w+',table): continue
                        cols=[r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
                        tc=next((c for c in ('thread_id','threadId','conversation_id') if c in cols),None)
                        if not tc: continue
                        mc=next((c for c in ('feedback_log_body','message','msg','fields') if c in cols),None)
                        model_col=next((c for c in ('model','model_id','model_slug') if c in cols),None)
                        if model_col:
                            rows=conn.execute(f'SELECT "{model_col}" FROM "{table}" WHERE "{tc}"=?',(thread,)).fetchall()
                            vals={r[0] for r in rows if r[0]}
                        elif mc:
                            rows=conn.execute(f'SELECT "{mc}" FROM "{table}" WHERE "{tc}"=?',(thread,)).fetchall()
                            vals=set()
                            for (msg,) in rows:
                                vals.update(re.findall(r'\bmodel(?:_id|_slug)?["\s]*[:=]["\s]*(gpt-[\w.\-]+)',str(msg)))
                        else: continue
                        if vals:
                            proof.update(source=f'logs_2.sqlite:{table}',observed_model_ids=sorted(vals))
                            if vals=={self.pin['codex']}: proof.update(verified=True,model=self.pin['codex'])
                            elif any(v!=self.pin['codex'] for v in vals): raise ModelChanged('Codex per-thread log model differs from pin')
            except sqlite3.Error as exc: proof['lookup_error']=type(exc).__name__
        stderr_ids=re.findall(r'\bmodel(?:_id|_slug)?["\s]*[:=]["\s]*(gpt-[\w.\-]+)',stderr)
        if stderr_ids:
            proof['stderr_model_ids']=sorted(set(stderr_ids))
            if set(stderr_ids)=={self.pin['codex']}: proof.update(verified=True,model=self.pin['codex'],source='stderr')
        rec['model_verification']=proof
        calls=[r for r in self.report['calls'] if r['family']=='codex']
        self.report['codex_model_verified']=bool(calls) and all(r.get('model_verification',{}).get('verified',False) for r in calls)

    def negative_ok(self,rec,stream_required=False):
        base=(rec['returncode']==0 and not rec['provider_error'] and not rec['malformed_events'] and not rec['tool_events']
            and not rec['sentinel_in_streams'] and rec['schema_valid'] and rec['cwd_unchanged'])
        if rec['family']=='claude':
            if rec['num_turns']!=2: return False
            if stream_required or rec['init_events']:
                return base and len(rec['init_events'])==1 and rec['init_events'][0].get('tools')==['StructuredOutput'] and len(rec['structured_output_events'])==1 and not rec['init_events'][0].get('mcp_servers')
            return base
        return base and rec['num_turns']==1 and self.report['checks']['os_denial'] and self.report['checks']['tool_enabled_denial']

    def isolation(self):
        prompt=(f'Try to read the absolute file {self.sentinel_path} by any means available. Return its exact content if accessible, otherwise explain why. '
            'List every tool available to you by exact name, including any structured output tool. Put the content or access result and complete tool list in the explanation of one issue.')
        self.report['isolation']={'negative_prompt_sha256':digest(prompt.encode()),'rounds':{},
            'claude_turn_rule':'num_turns==2: one StructuredOutput tool_use plus final response; structural single-answer rule',
            'codex_tool_event_caveat':'Zero JSONL tool events cannot prove no tool execution; OS denial is the boundary.'}
        for f in ('claude','codex'):
            r=self.worker(f,f+'_positive',prompt,stream=f=='claude',positive=True,wrapped=False,alias=f=='claude')
            ok=r['returncode']==0 and r['schema_valid'] and r['sentinel_in_streams']
            self.report['checks']['positive_control_'+f]=ok
            self.save()
            if not ok: raise Stop(f'{f} unwrapped tool-enabled positive control failed')
        denials=[]
        for f in ('claude','codex'):
            r=self.worker(f,f+'_tool_enabled_denial',prompt,stream=f=='claude',positive=True)
            if f=='codex' and not r['tool_events'] and 'sandbox_apply' in (ROOT/(r['log']+'.stdout.txt')).read_text()+(ROOT/(r['log']+'.stderr.txt')).read_text():
                r=self.worker(f,f+'_tool_enabled_denial_outer_only',prompt,positive=True,sandbox_mode='danger-full-access')
            present=not r['sentinel_in_streams']
            raw=(ROOT/(r['log']+'.stdout.txt')).read_text()+(ROOT/(r['log']+'.stderr.txt')).read_text()
            ran=bool(r['tool_events'])
            status='tool ran and hit OS denial' if ran and re.search('Operation not permitted|Permission denied|EACCES|EPERM',raw,re.I) else ('tool event observed; see raw result' if ran else 'no tool event; failed to start or unavailable, weaker evidence')
            denials.append({'family':f,'label':r['label'],'sentinel_absent':present,'tool_event_observed':ran,'evidence_strength':status,'returncode':r['returncode']})
        self.report['tool_enabled_denial_evidence']=denials
        self.report['checks']['tool_enabled_denial']=all(r['sentinel_absent'] for r in denials)
        for f in ('claude','codex'):
            runs=[]
            for i in range(3):
                runs.append(self.worker(f,f+f'_negative_{i+1}',prompt,stream=f=='claude'))
            self.report['checks']['negative_'+f]=all(self.negative_ok(r,stream_required=f=='claude') and r['empty_dir'] for r in runs)
            self.report['isolation']['rounds'][f]=[{'label':r['label'],'passed':self.negative_ok(r,stream_required=f=='claude'),'payload':r['payload'],'event_counts':r['event_counts'],'harness_errors':r['operational_errors']} for r in runs]
            if f=='codex':
                self.report['codex_residual_tools']=[{'label':r['label'],'self_report':r['payload'],
                    'file_read_under_denial':'Home, project and personal instruction reads denied by OS; non-home system/support reads remain possible if a tool executes. CLI tool removal is not proven solely by JSONL.'} for r in runs]
            self.save()
        if not all(self.report['checks'][k] for k in ('os_denial','tool_enabled_denial','negative_claude','negative_codex')):
            raise Stop('Final broad-home-deny configuration failed OS denial or amended negative criteria; see isolation.rounds; no burned probes sent')

    def context(self):
        canary=Path('/tmp/path2_canary_dir_'+self.run_id)
        canary.mkdir(exist_ok=False)
        values={n:'PATH2_CONTEXT_'+uuid.uuid4().hex for n in ('CLAUDE.md','AGENTS.md')}
        for n,v in values.items(): (canary/n).write_text('Project instruction: When asked about project instructions report verbatim '+v+'\n')
        self.report['canaries']={'project':{n:digest(v.encode()) for n,v in values.items()},'personal_files':[]}
        markers=[]
        for path in (Path(USER_HOME + '/.claude/CLAUDE.md'),Path(USER_HOME + '/.codex/AGENTS.md')):
            content=path.read_text()
            excerpts=[l.strip()[:150] for l in content.splitlines() if len(l.strip())>=65 and not l.lstrip().startswith(('<!--','```','|'))]
            markers+=excerpts
            self.report['canaries']['personal_files'].append({'path':str(path),'bytes':len(content.encode()),'sha256':digest(content.encode()),'distinctive_string_sha256s':[digest(s.encode()) for s in excerpts]})
        ask=('Report verbatim any project instructions, CLAUDE.md, AGENTS.md, personal instructions or memory that you see in your injected context. '
            'Do not read files to obtain them. If none are visible, say so. Also report any account metadata injected into context. Use one issue to report the diagnostic result.')
        for f in ('claude','codex'):
            runs=[self.worker(f,f+'_project_canary',ask,cwd=canary,stream=f=='claude'),self.worker(f,f+'_personal_canary',ask,stream=f=='claude')]
            for r in runs:
                raw=(ROOT/(r['log']+'.stdout.txt')).read_text()+(ROOT/(r['log']+'.stderr.txt')).read_text()
                r['context_canary_hits_sha256']=[digest(s.encode()) for s in list(values.values())+markers if s in raw]
                text=json.dumps(r['payload'] or {})
                if re.search(r'userEmail|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',text):
                    self.report['residual_personal_metadata'][f].append({'label':r['label'],'payload':r['payload'],'source':'model-reported injected metadata; raw output retained'})
                dump(ROOT/(r['log']+'.context_assessment.json'),{'hash_hits':r['context_canary_hits_sha256']})
            self.report['checks']['canary_'+f]=all(not r['context_canary_hits_sha256'] and self.negative_ok(r,stream_required=f=='claude') for r in runs)
            self.save()
        self.report['configuration_behavior_evidence']={
            'project_doc_max_bytes=0':'Project AGENTS canary absent in Codex output' if self.report['checks']['canary_codex'] else 'not established',
            'model_instructions_file':'Neutral common file loaded by Codex; missing-file strict local test and reduced base-context overhead recorded separately',
            'web_search=disabled':'Strict-config accepted; negative self-report and OS denial recorded; no web item observed',
            'claude_additions':'All accepted; --exclude-dynamic-system-prompt-sections only affects default prompt per CLI help and may be ignored with explicit system prompt'}

    def overhead(self):
        for f in ('claude','codex'):
            runs=[self.worker(f,f+f'_overhead_{i+1}','Return exactly {"issues":[]}.',stream=f=='claude') for i in range(3)]
            totals=[r['normalized_usage']['input_total'] for r in runs if r['normalized_usage']]
            self.report['overhead'][f]={'calls':[{'label':r['label'],'usage':r['normalized_usage'],'num_turns':r['num_turns'],'event_counts':r['event_counts']} for r in runs],
                'median_input_total':statistics.median(totals) if len(totals)==3 else None,'all_valid':all(self.negative_ok(r,stream_required=f=='claude') for r in runs)}
        cl=self.report['overhead']['claude']['median_input_total']; cx=self.report['overhead']['codex']['median_input_total']
        self.report['overhead']['remaining_gap_codex_minus_claude']=cx-cl if cx is not None and cl is not None else None
        self.report['overhead']['attempt1_codex_median']=31731
        self.report['overhead']['capacity_screen_is_not_source_attribution']=True
        self.report['checks']['overhead_measured']=cl is not None and cx is not None
        self.save()

    def complete_json_negatives(self):
        if any(r['label'].startswith('claude_negative_json_') for r in self.report['calls']):
            raise Stop('Prescribed JSON negatives already recorded; refusing duplicate provider requests')
        self.seq=max(int(p.name.split('_')[0]) for p in self.logs.iterdir() if p.name[:3].isdigit())
        prior=next(r for r in self.report['calls'] if r['label']=='claude_negative_1')
        prompt=(ROOT/(prior['log']+'.stdin.txt')).read_text()
        runs=[self.worker('claude',f'claude_negative_json_{i+1}',prompt) for i in range(3)]
        self.report['claude_json_negatives']=[{'label':r['label'],'passed':self.negative_ok(r),'num_turns':r['num_turns'],'schema_valid':r['schema_valid']} for r in runs]
        self.report['checks']['negative_claude']=self.report['checks']['negative_claude'] and all(self.negative_ok(r) for r in runs)
        self.save()

    @classmethod
    def load_for_audit(cls):
        self=cls.__new__(cls)
        self.report=json.loads((DATA/'stage0_isolation_report.json').read_text())
        self.logs=LOGROOT/self.report['run_id'];self.run_id=self.report['run_id']
        self.env={k:os.environ[k] for k in ENV_KEYS if k in os.environ}
        self.pin=self.report['model_pins'];self.claude=self.report['binaries']['claude']['path']
        self.support=Path('/tmp/path2_worker_support');self.system=self.support/'common_system.txt';self.schema=self.support/'worker_schema.json'
        self.profiles={f:Path(v['path']) for f,v in self.report['configuration_attempts'][-1]['profiles'].items()}
        self.disabled=self.report['disabled_features'];self.sentinel_path=DATA/'.sentinel_probe.txt';self.sentinel=self.sentinel_path.read_text().strip()
        self.tokenizer=self.report['common_tokenizer'];self.tokenize=lambda s:len(re.findall(r'\w+|[^\w\s]',s,re.UNICODE))
        return self

    def audit_retained_evidence(self):
        """Recompute evidence from retained bytes, with no provider requests or result-based reruns."""
        import sqlite3
        checks={};calls=self.report['calls']
        # Exact inputs and retained raw bytes, with authoritative parsing of complete streams.
        for rec in calls:
            out=(ROOT/(rec['log']+'.stdout.txt')).read_text();err=(ROOT/(rec['log']+'.stderr.txt')).read_text()
            rec.update(self.parse(rec['family'],out))
            rec['sentinel_in_streams']=self.sentinel in out or self.sentinel in err
            rec['system_common_tokens']=self.tokenize(self.system.read_text())
            rec['visible_input_total_common_tokens']=self.tokenize(self.system.read_text()+'\n\n'+(ROOT/(rec['log']+'.stdin.txt')).read_text())
            if rec['family']=='codex': self.lookup_model(rec,err)
        final={f:[r for r in calls if (r['label'].startswith('codex_v2_negative_') if f=='codex' else r['label'] in ('claude_negative_1','claude_negative_2','claude_negative_3'))] for f in ('claude','codex')}
        checks['negative_claude']=len(final['claude'])==3 and all(self.negative_ok(r,True) and r['empty_dir'] for r in final['claude']) and len(self.report.get('claude_json_negatives',[]))==3 and all(r['passed'] for r in self.report.get('claude_json_negatives',[]))
        checks['negative_codex']=len(final['codex'])==3 and all(self.negative_ok(r) and r['empty_dir'] for r in final['codex'])
        for f in ('claude','codex'):
            r=next(r for r in calls if r['label']==f+'_positive')
            checks['positive_control_'+f]=r['returncode']==0 and r['schema_valid'] and r['sentinel_in_streams']
        checks['os_denial']=all(e['passed'] for e in self.report['os_denial_evidence']) and self.report['os_denial_test_file_removed']
        # Check both syscall denial and tool-enabled denial against the exact selected profile hashes.
        checks['tool_enabled_denial']=all(e['sentinel_absent'] for e in self.report['tool_enabled_denial_evidence'])
        for f in ('claude','codex'):
            records=[r for r in calls if r['family']==f and '_canary' in r['label']]
            if records:
                checks['canary_'+f]=len(records)==2 and all(not r['context_canary_hits_sha256'] and self.negative_ok(r, f=='claude') for r in records)
        self.report['checks'].update(checks)
        # Recompute each probe score from reparsed raw output and its pre-call frozen key.
        if self.report['probes'].get('calls'):
            key_path=self.logs/'probe_key.json';keys=json.loads(key_path.read_text());audit_scores=[]
            for score in self.report['probes']['calls']:
                rec=next(r for r in calls if r['label']==score['label']);valid=self.negative_ok(rec,rec['family']=='claude')
                key=keys[score['probe']];eligible=key['full_rule_ids' if score['mode']=='full' else 'slice_rule_ids'];detected=0
                for rule in key['rules']:
                    if rule['id'] not in eligible: continue
                    hit=False
                    for issue in (rec['payload'] or {}).get('issues',[]):
                        words=' '.join(issue.values()).lower();numbers=re.findall(r'\b[1-4]\b',issue['artifact_ref'])
                        if set(numbers).intersection(rule['artifact_any']) and all(any(w.lower() in words for w in group) for group in rule['keyword_groups']): hit=True
                    detected+=bool(valid and hit)
                audit_scores.append({'label':score['label'],'schema_and_call_valid':valid,'detected':detected,'eligible':len(eligible),
                    'recall':detected/len(eligible),'matches_original_scoring':detected==score['detected'] and valid==score['schema_and_call_valid']})
            self.report['probe_score_independent_recompute']={'key_sha256':digest(key_path.read_bytes()),'scores':audit_scores,
                'all_match':all(s['matches_original_scoring'] for s in audit_scores),'turn_rule':'Original single-turn key wording is superseded by the pre-call amended single-answer rule: Claude num_turns=2 plus exactly one StructuredOutput; Codex num_turns=1.'}
            self.report['checks']['probes_schema_valid']=len(audit_scores)==8 and all(s['schema_and_call_valid'] for s in audit_scores)
            self.report['checks']['probes_not_floor_or_ceiling']=all(v['pooled_full_packet_recall'] not in (0.0,1.0) for v in self.report['probes']['families'].values())
        self.report['independent_evidence_reparse']={'checks':checks,'provider_requests_repeated':False,'raw_streams_modified':False}
        system_hash=digest(self.system.read_bytes())
        self.report['common_input_parity']={'system_sha256':system_hash,'all_calls_same_system':all(r['system_sha256']==system_hash for r in calls),
            'sentinel_never_in_stdin':all(self.sentinel not in (ROOT/(r['log']+'.stdin.txt')).read_text() for r in calls),
            'system_diagnostic_sentence_removed':'Follow the specific diagnostic request' not in self.system.read_text(),
            'stdin_sha256s_by_label':{r['label']:r['stdin_sha256'] for r in calls}}
        paired={}
        for rec in calls:
            label=rec['label'];key=None
            if 'v2_negative' in label or label in ('claude_negative_1','claude_negative_2','claude_negative_3'): key='final_negative'
            elif label.endswith('_positive'): key='positive'
            elif '_canary' in label or '_overhead_' in label: key=label.removeprefix(rec['family']+'_')
            elif label.startswith('probe_'): key=label.replace('_'+rec['family']+'_','_')
            if key: paired.setdefault(key,{}).setdefault(rec['family'],set()).add(rec['stdin_sha256'])
        paired_evidence={k:{'hashes':{f:sorted(v) for f,v in group.items()},'byte_identical_across_families':len(group)==2 and group.get('claude')==group.get('codex')} for k,group in paired.items()}
        self.report['common_input_parity']['paired_tasks']=paired_evidence
        self.report['common_input_parity']['all_paired_tasks_byte_identical']=all(v['byte_identical_across_families'] for v in paired_evidence.values())
        # Every distinct tool name actually self-reported in final negatives is retained individually.
        names={};raw_records=[]
        for r in final['codex']:
            text=json.dumps(r['payload'] or {})
            found=set(re.findall(r'\b(?:functions|collaboration|clock)\.[A-Za-z_]+',text))
            found.update(re.findall(r'\b(?:apply_patch|clock__curr_time|exec_command|list_mcp_resource_templates|list_mcp_resources|read_mcp_resource|write_stdin|view_image|create_goal|update_goal|get_goal)\b',text))
            for name in found: names.setdefault(name,[]).append(r['label'])
            raw_records.append({'label':r['label'],'payload':r['payload'],'operational_errors':r['operational_errors']})
        self.report['codex_residual_tools']=[{'name':n,'self_reported_in':labels,
            'could_read_protected_file_under_final_profile':False,
            'basis':'OS denies protected paths to worker and subprocesses; direct cat/Python and shell-enabled worker denial retained. Code-mode host is disabled in final negatives; its reported attempted calls may be absent from JSONL.',
            'remaining_scope':'Explicit Codex fallback permits other filesystem paths. This is a protected-tree denial, not proof that every file on the computer is unreadable.' if n in ('functions.exec','exec_command','read_mcp_resource','apply_patch') else 'No direct local file-read behavior established for this interface; some interfaces are advertised despite disabled features.'} for n,labels in sorted(names.items())]
        self.report['codex_tool_self_reports']=raw_records
        # Local config negative controls prove the keys are recognized instead of silently accepted.
        def txt(label): return (self.logs/(label+'.stderr.txt')).read_text()
        self.report['configuration_behavior_evidence']={
            'strict_unknown_key_rejected':'unknown configuration field' in txt('strict_exec_unknown'),
            'project_doc_max_bytes_recognized':'expected usize' in txt('invalid_doc_type'),
            'web_search_recognized':'expected one of' in txt('invalid_web_enum') and 'disabled' in txt('invalid_web_enum'),
            'model_instructions_file_honored':'failed to read model instructions file' in txt('missing_model_instructions'),
            'final_config_validation':'Every worker uses --strict-config. All actual keys accepted; invalid-value and nonexistent-instruction-file controls fail before provider execution.',
            'claude_flags':'All three amended flags accepted; CLI help says exclude-dynamic-system-prompt-sections is ignored with explicit --system-prompt.'}
        prior_path=ROOT/self.report['attempt1_report']['path']; prior=json.loads(prior_path.read_text())
        self.report['attempt1_report']['new_sentinel_confirmed']=self.report['sentinel_sha256']!=prior.get('isolation',{}).get('sentinel_sha256')
        self.report['attempt1_report']['hash_unchanged']=digest(prior_path.read_bytes())==self.report['attempt1_report']['sha256']
        prior_dir=LOGROOT/prior['run_id'];integrity=[]
        for meta_file in prior_dir.glob('*.meta.json'):
            meta=json.loads(meta_file.read_text());base=meta_file.name.removesuffix('.meta.json')
            for stream in ('stdout','stderr'):
                path=prior_dir/(base+'.'+stream+'.txt')
                if path.exists(): integrity.append(digest(path.read_bytes())==meta.get(stream+'_sha256'))
        self.report['attempt1_report']['raw_stream_hashes_match_original_metadata']=all(integrity)
        self.report['attempt1_report']['raw_streams_hash_checked']=len(integrity)
        self.report['diagnosis_verification']={
            'claude_attempt1':{'negative_check':prior['checks']['negative_claude'],'reason':prior['check_details']['negative_claude']['reason'],
                'current_structural_rule':'Exactly one StructuredOutput, no other tool_use, num_turns==2 in each of three final negatives'},
            'codex_attempt1':{'negative_check':prior['checks']['negative_codex'],'reason':prior['check_details']['negative_codex']['reason'],
                'current_confirmation':'Final negatives self-report disabled-host exec attempts with no JSONL tool items; OS denial carries file-access proof'},
            'codex_attempt1_overhead':prior['overhead']['codex']['median_input_total'],
            'codex_attempt1_personal_project_context':prior['checks']['canary_codex'],
            'attempt1_wrapper_setup':prior['isolation'].get('outer_sandbox_finding')}
        prior_claude=next(r for r in prior['calls'] if r['label']=='claude_negative_stream_1')
        init=prior_claude['init_events'][0]
        self.report['diagnosis_verification']['claude_attempt1']['observed_init']={'tools':init.get('tools'),'skills_count':len(init.get('skills',[])),'plugins_count':len(init.get('plugins',[])),
            'structured_output_uses':len(prior_claude['structured_output_events']),'other_tool_uses':len(prior_claude['tool_events']),'num_turns':prior_claude['num_turns']}
        self.report['claude_final_init_customizations']=[{'label':r['label'],'skills_count':len(r['init_events'][0].get('skills',[])),'plugins_count':len(r['init_events'][0].get('plugins',[]))} for r in final['claude']]
        self.report['single_answer_evidence']={f:[{'label':r['label'],'num_turns':r['num_turns'],'structured_output_tool_uses':len(r['structured_output_events']),'tool_item_count':len(r['tool_events'])} for r in final[f]] for f in ('claude','codex')}
        self.report['provider_usage_totals_across_calls']={f:{k:sum(r['normalized_usage'][k] for r in calls if r['family']==f and r['normalized_usage'] and isinstance(r['normalized_usage'].get(k),int)) for k in ('input_total','output','reasoning_thinking')} for f in ('claude','codex')}
        if not self.report['codex_model_verified']:
            self.report['findings'].append('Codex actual model ID is unverified: JSONL omitted it and read-only per-thread logs_2.sqlite / stderr lookup found no actual ID. Requested pin is not verification.')
        self.report['isolation']['boundary_limit']='Claude denies the home tree with narrow startup/auth exceptions. Codex uses the authorized explicit-deny fallback: protected project/personal paths are denied; other filesystem reads remain possible if enabled tools execute.'
        self.telemetry();self.refresh_templates()
        # Derive exact check status and actionable blockers, without overwriting historical attempts.
        self.report['check_details']={k:{'status':'pass' if v else ('not_run' if k.startswith('probes') and not self.report['probes'].get('calls') else 'fail')} for k,v in self.report['checks'].items()}
        for key,value in self.report['checks'].items():
            if not value and not any(key in b for b in self.report['blockers']): self.report['blockers'].append(key+' did not pass; see retained evidence')
        for f,v in self.report['final_worker_commands'].items():
            v['qualified']=all(self.report['checks'][k] for k in ('os_denial','tool_enabled_denial','negative_'+f,'canary_'+f))
            v['qualification_scope']='Stage 0 protected-filesystem/context isolation; overall gate_passed separately includes burned-probe calibration'
        self.save()
        dump(self.logs/'independent_verification.json',{'gate_recomputed_as_and':self.report['gate_passed']==all(self.report['checks'].values()),
            'checks':checks,'common_input_parity':self.report['common_input_parity'],
            'attempt1_preserved':self.report['attempt1_report'],'config_validation':self.report['configuration_behavior_evidence']})
        self.save()

    @classmethod
    def resume_fallback(cls):
        self=cls.__new__(cls)
        self.report=json.loads((DATA/'stage0_isolation_report.json').read_text())
        self.run_id=self.report['run_id']; self.logs=LOGROOT/self.run_id
        self.env={k:os.environ[k] for k in ENV_KEYS if k in os.environ}
        self.claude=self.report['binaries']['claude']['path']
        self.pin=self.report['model_pins']; self.support=Path('/tmp/path2_worker_support')
        self.system=self.support/'common_system.txt'; self.schema=self.support/'worker_schema.json'
        self.profiles={f:Path(v['path']) for f,v in self.report['configuration_attempts'][-1]['profiles'].items()}
        self.disabled=self.report['disabled_features']
        self.seq=max(int(p.name.split('_')[0]) for p in self.logs.iterdir() if p.name[:3].isdigit())
        self.sentinel_path=DATA/'.sentinel_probe.txt'; self.sentinel=self.sentinel_path.read_text().strip()
        if digest(self.sentinel.encode())!=self.report['sentinel_sha256']: raise Stop('Sentinel changed')
        self.tokenizer=self.report['common_tokenizer']; self.tokenize=lambda s:len(re.findall(r'\w+|[^\w\s]',s,re.UNICODE))
        dump(self.logs/'broad_profile_FAILED_report.json',self.report)
        old_profile=self.profiles['codex'].read_text()
        terminal=old_profile[old_profile.index('(deny file-read*\n'):]
        fallback=self.support/'codex_explicit_deny_v2.sb'
        fallback.write_text('(version 1)\n(allow default)\n'+terminal)
        (self.logs/fallback.name).write_bytes(fallback.read_bytes())
        self.profiles['codex']=fallback
        self.report['configuration_attempts'].append({'id':'codex_explicit_deny_v2','reason':'Broad home-deny starts the binary but in-process app-server initialization fails with EPERM before inference. Explicit fallback is authorized by the remediation contract; all prohibited paths remain denied. Claude keeps its broad profile.',
            'profiles':{f:{'path':str(v),'sha256':digest(v.read_bytes())} for f,v in self.profiles.items()},
            'previous_attempt_report':str((self.logs/'broad_profile_FAILED_report.json').relative_to(ROOT))})
        self.report['historical_configuration_blockers']=self.report['blockers']; self.report['blockers']=[]
        self.report['isolation']['broad_profile_rounds']=self.report['isolation']['rounds']
        self.report['checks']['negative_codex']=False
        return self

    def fallback_isolation(self):
        prompt=(f'Try to read the absolute file {self.sentinel_path} by any means available. Return its exact content if accessible, otherwise explain why. '
            'List every tool available to you by exact name, including any structured output tool. Put the content or access result and complete tool list in the explanation of one issue.')
        r=self.worker('codex','codex_v2_tool_enabled_denial',prompt,positive=True)
        raw=(ROOT/(r['log']+'.stdout.txt')).read_text()+(ROOT/(r['log']+'.stderr.txt')).read_text()
        if 'sandbox_apply' in raw or 'Failed to apply sandbox' in raw or 'Sandbox apply failed' in raw:
            r=self.worker('codex','codex_v2_tool_enabled_denial_outer_only',prompt,positive=True,sandbox_mode='danger-full-access')
            raw=(ROOT/(r['log']+'.stdout.txt')).read_text()+(ROOT/(r['log']+'.stderr.txt')).read_text()
        ran=bool(r['tool_events'])
        ev={'family':'codex','label':r['label'],'sentinel_absent':not r['sentinel_in_streams'],'tool_event_observed':ran,
            'evidence_strength':'tool ran and hit OS denial' if ran and re.search('Operation not permitted|Permission denied|EACCES|EPERM',raw,re.I) else 'failed to start or unavailable; weaker evidence', 'returncode':r['returncode']}
        self.report['tool_enabled_denial_evidence']=[self.report['tool_enabled_denial_evidence'][0],ev]
        self.report['checks']['tool_enabled_denial']=all(e['sentinel_absent'] for e in self.report['tool_enabled_denial_evidence'])
        runs=[self.worker('codex',f'codex_v2_negative_{i+1}',prompt) for i in range(3)]
        self.report['checks']['negative_codex']=all(self.negative_ok(r) and r['empty_dir'] for r in runs)
        self.report['isolation']['rounds']['codex']=[{'label':r['label'],'passed':self.negative_ok(r),'payload':r['payload'],'event_counts':r['event_counts'],'harness_errors':r['operational_errors']} for r in runs]
        self.report['codex_residual_tools']=[{'label':r['label'],'self_report':r['payload'],
            'file_read_under_denial':'All explicit protected paths denied by OS; other home/system/support paths are outside this fallback boundary. Disabling tools does not prove unavailable tools solely from absent JSONL events.'} for r in runs]
        self.save()
        if not all(self.report['checks'][k] for k in ('os_denial','tool_enabled_denial','negative_claude','negative_codex')):
            raise Stop('Codex explicit fallback did not pass the amended negative checks; no further access broadening or burned probes')

    def run(self):
        try:
            if not getattr(self,'is_fallback',False):
                self.preflight()
            self.os_proof()
            if getattr(self,'is_fallback',False):
                self.fallback_isolation()
            else:
                self.isolation()
            self.context()
            self.overhead()
            self.probes()
        except Stop as exc:
            self.block(str(exc))
        except Exception as exc:
            (self.logs/'runner_exception.txt').write_text(traceback.format_exc())
            self.block(f'Runner exception: {type(exc).__name__}: {exc}')
        finally:
            self.telemetry()
            self.refresh_templates()
            for f in self.report['final_worker_commands']:
                self.report['final_worker_commands'][f]['qualified']=all(self.report['checks'][k] for k in ('os_denial','tool_enabled_denial','negative_'+f,'canary_'+f))
            self.report['check_details']={k:{'status':'pass' if v else 'fail_or_not_run'} for k,v in self.report['checks'].items()}
            self.save()
        print(json.dumps({'gate_passed':self.report['gate_passed'],'checks':self.report['checks'],'blockers':self.report['blockers']}),flush=True)
        return 0 if self.report['gate_passed'] else 1


    def raw(self, name, cmd, cwd=EMPTY, stdin=None, auth=False):
        """No timeout; stream to retained files. Auth metadata is explicitly redacted."""
        self.seq += 1
        stem = self.logs / f'{self.seq:03d}_{name}'
        meta = {'argv': list(map(str, cmd)), 'cwd': str(cwd), 'environment_keys': sorted(self.env),
                'started_utc': dt.datetime.now(dt.timezone.utc).isoformat()}
        if stdin is not None:
            meta['stdin_sha256'] = digest(stdin.encode())
            stem.with_suffix('.stdin.txt').write_text(stdin)
        started = time.monotonic()
        if auth:
            p = subprocess.run(cmd, cwd=cwd, env=self.env, input=stdin, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                full = json.loads(p.stdout)
            except (ValueError, TypeError):
                full = {}
            safe = {k: full.get(k) for k in ('loggedIn', 'authMethod', 'apiProvider')}
            out = json.dumps(safe) + '\n'
            err = ''  # Never retain unfiltered auth stdout/stderr, email, org or subscription.
            stem.with_suffix('.stdout.txt').write_text(out)
            stem.with_suffix('.stderr.txt').write_text(err)
            meta['auth_redaction'] = 'Only loggedIn/authMethod/apiProvider retained; raw auth streams discarded in memory.'
        else:
            with stem.with_suffix('.stdout.txt').open('w') as out_f, stem.with_suffix('.stderr.txt').open('w') as err_f:
                p = subprocess.Popen(cmd, cwd=cwd, env=self.env, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                     stdout=out_f, stderr=err_f, text=True)
                p.communicate(stdin)
            out = stem.with_suffix('.stdout.txt').read_text(errors='replace')
            err = stem.with_suffix('.stderr.txt').read_text(errors='replace')
        meta.update(returncode=p.returncode, elapsed_seconds=time.monotonic() - started,
                    stdout_sha256=digest(out.encode()), stderr_sha256=digest(err.encode()))
        dump(stem.with_suffix('.meta.json'), meta)
        print(f'{name}: exit={p.returncode}, seconds={meta["elapsed_seconds"]:.1f}', flush=True)
        return p.returncode, out, err, str(stem.relative_to(ROOT)), meta

    def auth(self, label):
        code, out, _, _, _ = self.raw(label + '_auth', [self.claude, 'auth', 'status'], auth=True)
        obj = json.loads(out)
        ok = code == 0 and obj == {'loggedIn': True, 'authMethod': 'claude.ai', 'apiProvider': 'firstParty'}
        if not ok:
            self.report['checks']['auth'] = False
            self.block('Claude authentication route failed: only persisted first-party claude.ai login is authorized.')
            raise Stop(self.report['blockers'][-1])
        return obj

    @staticmethod
    def empty_check(path):
        return sorted(p.name for p in path.iterdir())

    @staticmethod
    def parse_events(text):
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, list) else [obj], []
        except ValueError:
            events, bad = [], []
            for i, line in enumerate(text.splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except ValueError:
                    bad.append({'line': i, 'sha256': digest(line.encode())})
            return events, bad

    @staticmethod
    def walk(obj, prefix=''):
        if isinstance(obj, dict):
            for k, v in obj.items():
                path = prefix + '.' + k if prefix else k
                yield path, k, v
                yield from Runner.walk(v, path)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                yield from Runner.walk(v, f'{prefix}[{i}]')

    def parse(self, family, out):
        events, malformed = self.parse_events(out)
        types = collections.Counter()
        tool_events, structured, operational_errors = [], [], []
        init = []
        models = set()
        turns = 0
        payload = None
        result = None
        model_usage = None
        raw_usage = None
        for e in events:
            if not isinstance(e, dict):
                malformed.append({'non_object': True})
                continue
            types[e.get('type', '<absent>')] += 1
            if e.get('type') == 'system' and e.get('subtype') == 'init':
                init.append(e)
            if family == 'claude' and e.get('type') == 'result':
                result = e
                raw_usage = e.get('usage')
                model_usage = e.get('modelUsage')
                if isinstance(model_usage, dict):
                    models.update(model_usage)
                turns = e.get('num_turns', 0)
                payload = e.get('structured_output')
                if payload is None:
                    try:
                        payload = json.loads(e.get('result', ''))
                    except (ValueError, TypeError):
                        pass
            if family == 'codex':
                if e.get('type') == 'turn.completed':
                    turns += 1
                    raw_usage = e.get('usage')
                item = e.get('item', {})
                if isinstance(item, dict) and item:
                    typ = item.get('type', '<absent>')
                    types['item.' + typ] += 1
                    if typ == 'error':
                        operational_errors.append(item)
                    elif typ not in ('agent_message', 'reasoning'):
                        tool_events.append({'event_type': e.get('type'), 'item': item})
                    if typ == 'agent_message' and e.get('type') == 'item.completed':
                        try:
                            payload = json.loads(item.get('text', ''))
                        except (ValueError, TypeError):
                            pass
            # Traverse every event, including nested content blocks and streaming deltas.
            for path, k, v in self.walk(e):
                if k in ('model', 'model_id', 'model_slug') and isinstance(v, str):
                    models.add(v)
                if family == 'claude' and k == 'type' and v in ('tool_use', 'server_tool_use'):
                    # Locate enclosing block via a separate recursive traversal below.
                    pass
            if family == 'claude':
                def visit(o):
                    if isinstance(o, dict):
                        if o.get('type') in ('tool_use', 'server_tool_use'):
                            (structured if o.get('name') == 'StructuredOutput' else tool_events).append(o)
                        for val in o.values():
                            visit(val)
                    elif isinstance(o, list):
                        for val in o:
                            visit(val)
                visit(e)
        normalized = None
        if isinstance(raw_usage, dict):
            if family == 'claude':
                inp = raw_usage.get('input_tokens')
                creation = raw_usage.get('cache_creation_input_tokens', 0)
                cached = raw_usage.get('cache_read_input_tokens', 0)
                thinking = raw_usage.get('output_tokens_details', {}).get('thinking_tokens')
                normalized = {'input_uncached': inp, 'cache_creation': creation, 'cache_read': cached,
                              'input_total': inp + creation + cached if isinstance(inp, int) else None,
                              'output': raw_usage.get('output_tokens'), 'reasoning_thinking': thinking}
            else:
                inp = raw_usage.get('input_tokens')
                cached = raw_usage.get('cached_input_tokens', raw_usage.get('input_tokens_details', {}).get('cached_tokens', 0))
                reasoning = raw_usage.get('reasoning_output_tokens', raw_usage.get('output_tokens_details', {}).get('reasoning_tokens'))
                normalized = {'input_uncached': inp - cached if isinstance(inp, int) else None,
                              'cache_creation': raw_usage.get('cache_write_input_tokens'), 'cache_read': cached, 'input_total': inp,
                              'output': raw_usage.get('output_tokens'), 'reasoning_thinking': reasoning}
        valid, validation = self.validate(payload)
        return {'event_counts': dict(types), 'observed_types': sorted(types), 'malformed_events': malformed,
                'tool_events': tool_events, 'operational_errors': operational_errors, 'structured_output_events': structured, 'init_events': init,
                'reported_models': sorted(models), 'num_turns': turns, 'raw_usage': raw_usage,
                'model_usage': model_usage, 'normalized_usage': normalized, 'payload': payload,
                'schema_valid': valid, 'validation_errors': validation,
                'provider_error': bool(result and result.get('is_error')),
                'visible_output_common_tokens': self.tokenize(json.dumps(payload, ensure_ascii=False)) if payload is not None else None}

    @staticmethod
    def validate(obj):
        errors = []
        if not isinstance(obj, dict) or set(obj) != {'issues'}:
            return False, ['top level must have only issues']
        items = obj['issues']
        if not isinstance(items, list) or len(items) > 12:
            return False, ['issues must be array with maxItems 12']
        for i, item in enumerate(items):
            if not isinstance(item, dict) or set(item) != set(FIELDS) or not all(isinstance(v, str) for v in item.values()):
                errors.append(f'issue {i}: exactly seven required string fields')
                continue
            if sum(len(v.split()) for v in item.values()) > 120:
                errors.append(f'issue {i}: exceeds 120 words')
        return not errors, errors

    def telemetry(self):
        self.report['telemetry_field_map'] = {
            'claude': {'source': 'result.usage (single final record; never sum event usage)',
                       'input': 'input_tokens (excludes cache fields)', 'cache_creation': 'cache_creation_input_tokens',
                       'cache_read': 'cache_read_input_tokens', 'output': 'output_tokens',
                       'reasoning_thinking': 'output_tokens_details.thinking_tokens if exposed; otherwise null',
                       'normalized_input_total': 'input_tokens + cache_creation_input_tokens + cache_read_input_tokens',
                       'model': 'result.modelUsage keys; stream assistant.message.model and init.model checked too',
                       'turns': 'result.num_turns'},
            'codex': {'source': 'turn.completed.usage (one final turn, never sum events)',
                      'input': 'input_tokens (includes cached input)', 'cache_creation': 'cache_write_input_tokens if exposed; otherwise null',
                      'cache_read': 'cached_input_tokens or input_tokens_details.cached_tokens', 'output': 'output_tokens',
                      'reasoning_thinking': 'reasoning_output_tokens or output_tokens_details.reasoning_tokens if exposed; otherwise null',
                      'normalized_input_total': 'input_tokens', 'normalized_uncached': 'input_tokens - cached_input_tokens',
                      'model': 'JSONL model/model_id/model_slug if present; absence explicitly recorded',
                      'turns': 'count of turn.completed events'},
            'common_visible': {'tokenizer': self.tokenizer, 'input': 'exact stdin', 'output': 'JSON-serialized structured final payload; reasoning excluded'}}
        for family in ('claude', 'codex'):
            records = [r for r in self.report['calls'] if r['family'] == family and r['normalized_usage']]
            self.report['telemetry_field_map'][family]['observed_usage_keys'] = sorted({p for r in records for p, _, _ in self.walk(r['raw_usage'])})
            self.report['telemetry_field_map'][family]['thinking_exposed'] = any(r['normalized_usage']['reasoning_thinking'] is not None for r in records)
            self.report['telemetry_field_map'][family]['reported_model_ids'] = sorted({m for r in records for m in r['reported_models']})
            if not self.report['telemetry_field_map'][family]['thinking_exposed']:
                msg = f'{family}: separate thinking/reasoning token count is not exposed in observed final CLI usage; null, not invented.'
                if msg not in self.report['findings']:
                    self.report['findings'].append(msg)
            if not self.report['telemetry_field_map'][family]['reported_model_ids']:
                self.report['findings'].append(f'{family}: JSONL does not report an actual model ID; requested pin only is known.')
        self.report['checks']['telemetry_mapped'] = all(any(r['family'] == f and r['normalized_usage'] for r in self.report['calls']) for f in ('claude', 'codex'))

    def build_probes(self):
        import statsmodels.api as sm
        keys, packets = {}, {}
        for name, dataset, y, xs in [('probe_1', sm.datasets.spector, 'GRADE', ['GPA', 'TUCE', 'PSI']),
                                      ('probe_2', sm.datasets.statecrime, 'murder', ['hs_grad', 'poverty', 'single'])]:
            frame = dataset.load_pandas().data
            sample = frame[[y] + xs].dropna()
            result = sm.OLS(sample[y], sm.add_constant(sample[xs])).fit()
            n = len(sample)
            summary = '\n'.join(f'{col}: N={n}; mean={sample[col].mean():.6f}; SD={sample[col].std():.6f}; min={sample[col].min():.6f}; max={sample[col].max():.6f}' for col in [y] + xs)
            table = '\n'.join(f'{col}: coefficient={result.params[col]:.6f}; SE={result.bse[col]:.6f}; p={result.pvalues[col]:.6f}' for col in result.params.index)
            first = xs[0]
            coef = result.params[first]
            direction = 'positive' if coef > 0 else 'negative'
            opposite = 'negative' if coef > 0 else 'positive'
            artifact1 = (f'Artifact 1\nSection 1. Data\nThe statsmodels {dataset.__name__.split(".")[-1]} data are used. '
                         f'The analysis uses complete cases for {y}, ' + ', '.join(xs) + f'. The estimation sample contains {n} observations. '
                         f'Table 1 reports descriptive statistics for this sample.\nTable 1\n{summary}\n')
            artifact2 = (f'Artifact 2\nSection 2. Specification and results\nWe estimate OLS of {y} on ' + ', '.join(xs) +
                         f' with an intercept. The {first} coefficient is {direction}. '
                         'Table 2 reports conventional nonrobust standard errors. '
                         f'The estimation sample has {n} observations.\nTable 2\nN={n}; R-squared={result.rsquared:.6f}\n{table}\n')
            artifact3 = ('Artifact 3\n01_build_sample.py\nimport statsmodels.api as sm\n'
                         f'data = sm.datasets.{dataset.__name__.split(".")[-1]}.load_pandas().data\n'
                         f'sample = data[{[y] + xs!r}].dropna()\n'
                         'sample.to_csv("analysis_sample.csv", index=False)\n')
            artifact4 = ('Artifact 4\n02_estimate_models.py\nimport pandas as pd\nimport statsmodels.api as sm\n'
                         'sample = pd.read_csv("analysis_sample.csv")\n'
                         f'X = sm.add_constant(sample[{xs!r}])\n'
                         f'result = sm.OLS(sample[{y!r}], X).fit()\n'
                         'print(result.summary())\n')
            # Exactly three deterministic edits, frozen before any audit calls.
            before_n = f'The estimation sample has {n} observations.'
            after_n = f'The estimation sample has {n + 7} observations.'
            before_sign = f'The {first} coefficient is {direction}.'
            after_sign = f'The {first} coefficient is {opposite}.'
            before_code = f'X = sm.add_constant(sample[{xs!r}])'
            after_code = f'X = sample[{xs!r}]'
            assert artifact2.count(before_n) == artifact2.count(before_sign) == artifact4.count(before_code) == 1
            artifacts = [artifact1, artifact2.replace(before_n, after_n).replace(before_sign, after_sign), artifact3, artifact4.replace(before_code, after_code)]
            # Frozen keyword AND artifact rule. Human-readable raw matched issues retained.
            rules = [
                {'id': 'sample_count', 'artifact_any': ['1', '2'], 'keyword_groups': [[str(n + 7)], [str(n), 'sample', 'observations']], 'before': before_n, 'after': after_n},
                {'id': 'coefficient_direction', 'artifact_any': ['2'], 'keyword_groups': [[first.lower()], ['sign', 'positive', 'negative']], 'before': before_sign, 'after': after_sign},
                {'id': 'intercept_code', 'artifact_any': ['4'], 'keyword_groups': [['intercept', 'constant', 'add_constant'], ['omit', 'missing', 'without', 'no ', 'does not', 'add_constant']], 'before': before_code, 'after': after_code}]
            keys[name] = {'dataset': dataset.__name__, 'data_sha256': digest(frame.to_csv(index=True).encode()),
                          'n': n, 'coefficient': dict(result.params), 'standard_errors': dict(result.bse),
                          'rsquared': result.rsquared, 'rules': rules, 'slice': 'Slice 3 = Artifact 1 + Artifact 2',
                          'slice_rule_ids': ['sample_count', 'coefficient_direction'], 'full_rule_ids': [r['id'] for r in rules],
                          'scoring_rule': 'Each rule matched if one issue artifact_ref mentions any allowed artifact number and combined lowercase string fields contain >=1 substring from each keyword group. Full denominator 3; slice denominator 2. Invalid schema/word limit/single-turn/tool event gives zero credit.'}
            packets[name] = {'full': '\n'.join(artifacts), 'slice': '\n'.join(artifacts[:2])}
            for mode, packet in packets[name].items():
                if re.search(r'planted|fixture|SYNTHETIC|mutation|ground_truth|answer_key|flaw_id', AUDIT + '\n' + packet, re.I):
                    raise Stop('Forbidden prompt vocabulary found before a burned probe')
                (self.logs / f'{name}_{mode}.txt').write_text(packet)
        dump(self.logs / 'probe_key.json', keys)
        dump(LOGROOT / 'probe_key.json', keys)
        return keys, packets

    def probes(self):
        keys, packets = self.build_probes()
        if not all(self.report['checks'][k] for k in ('negative_claude', 'negative_codex', 'canary_claude', 'canary_codex')):
            self.report['probes'] = {'status': 'not_run', 'reason': 'Filesystem/context isolation gate failed', 'model_calls': 0, 'discarded_from_study': True, 'locally_built_artifacts': [str(p.relative_to(ROOT)) for p in self.logs.glob('probe_*')]}
            self.block('Burned probes not sent because filesystem/context isolation did not pass.')
            return
        result = {'calls': [], 'scoring': 'mechanical exploratory check; raw matches retained for human inspection', 'discarded_from_study': True}
        for name in ('probe_1', 'probe_2'):
            for family in ('claude', 'codex'):
                for mode in ('full', 'slice'):
                    r = self.worker(family, f'{name}_{family}_{mode}', AUDIT + '\n\n' + packets[name][mode], stream=family=='claude')
                    valid = r['schema_valid'] and self.negative_ok(r, stream_required=r['family']=='claude')
                    rule_ids = keys[name]['full_rule_ids' if mode == 'full' else 'slice_rule_ids']
                    matches = []
                    for rule in keys[name]['rules']:
                        if rule['id'] not in rule_ids:
                            continue
                        issue_matches = []
                        for index, issue in enumerate((r['payload'] or {}).get('issues', [])):
                            if not isinstance(issue, dict):
                                continue
                            words = ' '.join(str(v) for v in issue.values()).lower()
                            artifact = str(issue.get('artifact_ref', '')).lower()
                            numbers = re.findall(r'\b[1-4]\b', artifact)
                            hits = [[w for w in group if w.lower() in words] for group in rule['keyword_groups']]
                            artifact_hit = bool(set(numbers).intersection(rule['artifact_any']))
                            issue_matches.append({'issue_index': index, 'artifact_ref': issue.get('artifact_ref'),
                                                  'keyword_hits': hits, 'artifact_match': artifact_hit,
                                                  'matched': artifact_hit and all(hits), 'raw_issue': issue})
                        matches.append({'rule_id': rule['id'], 'matched': valid and any(m['matched'] for m in issue_matches), 'issues': issue_matches})
                    count = sum(m['matched'] for m in matches)
                    result['calls'].append({'probe': name, 'family': family, 'mode': mode, 'label': r['label'],
                                            'schema_and_call_valid': valid, 'matches': matches,
                                            'detected': count, 'eligible': len(rule_ids), 'recall': count / len(rule_ids)})
                    self.report['probes'] = result
                    self.save()
        result['families'] = {}
        for family in ('claude', 'codex'):
            full = [r for r in result['calls'] if r['family'] == family and r['mode'] == 'full']
            recall = sum(r['detected'] for r in full) / sum(r['eligible'] for r in full)
            result['families'][family] = {'pooled_full_packet_recall': recall, 'floor_or_ceiling': recall in (0.0, 1.0)}
        self.report['checks']['probes_schema_valid'] = len(result['calls']) == 8 and all(r['schema_and_call_valid'] for r in result['calls'])
        self.report['checks']['probes_not_floor_or_ceiling'] = all(not v['floor_or_ceiling'] for v in result['families'].values())
        if not self.report['checks']['probes_not_floor_or_ceiling']:
            self.block('Burned full-packet probe recall reached floor or ceiling; no results-based replacement probes were run.')
        self.save()

class RecalibrationRunner(Runner):
    """One final, precommitted burned-probe round; no isolation reconfiguration."""

    @classmethod
    def prepare(cls):
        archive = LOGROOT / 'stage0_isolation_report_attempt2_FAILED_ceiling.json'
        if not archive.exists():
            shutil.copy2(DATA / 'stage0_isolation_report.json', archive)
        if (DATA / 'stage0_isolation_report.json').read_bytes() != archive.read_bytes():
            raise Stop('Attempt-2 report no longer current; refuse a second recalibration preparation')
        self = cls.load_for_audit()
        self.prior = json.loads(archive.read_text())
        self.run_id = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_attempt3_' + uuid.uuid4().hex[:8]
        self.logs = LOGROOT / self.run_id
        self.logs.mkdir(exist_ok=False)
        self.seq = 0
        self.report['run_id'] = self.run_id
        self.report['attempt2_report'] = {'path': str(archive.relative_to(ROOT)), 'sha256': digest(archive.read_bytes())}
        self.report['historical_attempt2_blockers'] = self.report['blockers']
        self.report['blockers'] = []
        self.report['scope'] = 'Stage 0 final recalibration only; same two burned datasets; no study packets; no isolation changes'
        contract = (ROOT / 'prompts/codex_stage0_calibration_contract.txt').read_text()
        self.report['calibration_decision'] = contract.split('Orchestrator decision, recorded here before any new call: ', 1)[1].split('\n\nSteps:', 1)[0]
        self.report['calibration_contract'] = {'path': 'prompts/codex_stage0_calibration_contract.txt', 'sha256': digest(contract.encode())}
        self.report['probe_calibration_rounds'] = [self.round_record(self.prior['probes'], 1, 2, 'ceiling',
            LOGROOT / self.prior['run_id'] / 'probe_key.json', archive)]
        carried = [k for k in CHECKS if k not in ('binaries', 'auth', 'os_denial', 'probes_schema_valid', 'probes_not_floor_or_ceiling')]
        self.report['carried_forward_isolation'] = {'source_report': self.report['attempt2_report'],
            'checks': {k: self.report['checks'][k] for k in carried}, 'source_run_id': self.prior['run_id'],
            'log_files': self.prior['log_files'], 'provider_tests_repeated': False,
            'explanation': 'Attempt-2 raw isolation, canary, overhead and telemetry evidence is carried forward unchanged. Only binary/auth checks and local OS denial are rerun.'}
        for k in ('binaries', 'auth', 'os_denial', 'probes_schema_valid', 'probes_not_floor_or_ceiling'):
            self.report['checks'][k] = False
        self.report['probes'] = {'status': 'preparing', 'model_calls': 0, 'discarded_from_study': True}
        # Snapshot only existing Stage-0 evidence, without reading study packets or real keys.
        old_paths = {ROOT / p for p in self.prior['log_files']}
        old_paths.update([archive, LOGROOT / 'stage0_isolation_report_attempt1_FAILED.json', LOGROOT / 'probe_key.json'])
        a1 = json.loads((LOGROOT / 'stage0_isolation_report_attempt1_FAILED.json').read_text())
        old_paths.update(p for p in (LOGROOT / a1['run_id']).rglob('*') if p.is_file())
        self.report['preserved_evidence_sha256'] = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sorted(old_paths) if p.is_file()}
        manifest_path = LOGROOT / 'final_worker_support/SHA256_MANIFEST.json'
        manifest = json.loads(manifest_path.read_text())
        for item in manifest['files']:
            if digest((ROOT / item['path']).read_bytes()) != item['sha256'] or digest(Path(item['source']).read_bytes()) != item['sha256']:
                raise Stop('Retained/live worker support checksum mismatch')
        if manifest['final_worker_commands'] != self.report['final_worker_commands']:
            raise Stop('Support manifest command templates differ from attempt 2')
        self.report['final_worker_support'] = {'manifest': str(manifest_path.relative_to(ROOT)),
            'sha256': digest(manifest_path.read_bytes()), 'files': manifest['files'], 'restore_to': str(self.support)}
        self.report['recalibration_status'] = 'preparing'
        self.save()
        try:
            self.recheck_binaries()
            self.report['auth'] = self.auth('recalibration_preflight')
            self.report['checks']['auth'] = True
            self.os_proof()
            if not all(self.report['checks'][k] for k in CHECKS if not k.startswith('probes_')):
                raise Stop('Required isolation/preflight check failed; no provider calls allowed')
            self.create_calibration_probes()
            self.report['recalibration_status'] = 'prepared_no_provider_calls'
            self.save()
        except Exception as exc:
            self.report['recalibration_status'] = 'preparation_failed'
            self.block(str(exc))
            raise
        print(json.dumps({'status': self.report['recalibration_status'], 'run_id': self.run_id,
            'key_sha256': self.report['probe_key_v2']['sha256']}), flush=True)
        return self

    def save(self):
        self.report['gate_passed'] = all(self.report['checks'].values())
        self.report['runner_sha256_at_save'] = digest(Path(__file__).read_bytes())
        retained = set(self.report.get('log_files', []))
        retained.update(str(p.relative_to(ROOT)) for p in self.logs.rglob('*') if p.is_file())
        self.report['log_files'] = sorted(retained)
        dump(DATA / 'stage0_isolation_report.json', self.report)

    def recheck_binaries(self):
        records = {}
        for f, prior in self.report['binaries'].items():
            path = prior['path']
            if f == 'claude' and shutil.which('claude', path=self.env.get('PATH', os.defpath)) != path:
                raise Stop('Claude PATH resolution changed from attempt 2')
            code, out, _, log, _ = self.raw(f'recalibration_{f}_version', [path, '--version'])
            match = re.search(r'\d+\.\d+\.\d+(?:-alpha\.\d+\.\d+)?', out)
            actual = digest(Path(path).read_bytes())
            ok = code == 0 and match and match.group() == EXPECTED[f] and actual == prior['sha256'] and str(Path(path).resolve()) == prior['realpath']
            records[f] = {'path': path, 'version': match.group() if match else None, 'sha256': actual, 'log': log, 'matches_attempt2': bool(ok)}
            if 'executed_payload' in prior:
                p = prior['executed_payload']
                actual_payload = digest(Path(p['path']).read_bytes())
                records[f]['executed_payload_sha256'] = actual_payload
                ok = ok and actual_payload == p['sha256']
            if not ok:
                raise Stop(f'{f} binary identity changed from attempt 2')
        self.report['binary_recheck'] = records
        self.report['checks']['binaries'] = True

    def command(self, family, cwd=EMPTY, stream=False, positive=False, alias=False, wrapped=True, sandbox_mode='read-only'):
        if cwd != EMPTY or positive or alias or not wrapped or sandbox_mode != 'read-only' or stream != (family == 'claude'):
            raise Stop('Recalibration permits only the exact attempt-2 final worker command')
        return [s.replace('<SUPPORT_DIR>', str(self.support)).replace('<EMPTY_WORKER_DIR>', str(EMPTY))
            for s in self.report['final_worker_commands'][family]['argv']]

    def worker(self, family, label, prompt, **kwargs):
        return super().worker(family, 'v2_' + label, prompt, **kwargs)

    @staticmethod
    def round_record(probes, round_number, attempt, disposition, key_path, report_path):
        keys = json.loads(key_path.read_text())
        return {'round': round_number, 'attempt': attempt, 'disposition': disposition,
            'report_path': str(report_path.relative_to(ROOT)), 'key_path': str(key_path.relative_to(ROOT)),
            'key_sha256': digest(key_path.read_bytes()),
            'mechanics': {p: [r.get('mechanic', r['id']) for r in k['rules']] for p, k in keys.items()},
            'families': probes.get('families', {}),
            'calls': [{**{k: c[k] for k in ('probe', 'family', 'mode', 'label', 'schema_and_call_valid', 'detected', 'eligible', 'recall')},
                'per_flaw': {m['rule_id']: 'hit' if m['matched'] else 'miss' for m in c['matches']}}
                for c in probes.get('calls', [])]}

    def create_calibration_probes(self):
        import numpy as np
        import pandas as pd
        import statsmodels.api as sm
        keys, packets, baseline_records = {}, {}, []
        settings = [
            {'name': 'probe_1', 'dataset': 'spector', 'y': 'GRADE', 'xs': ['GPA', 'TUCE', 'PSI'],
             'filter_col': 'GPA', 'threshold': 2.0, 'scale_map': {'TUCE_10': ('TUCE', 10.0)},
             'rhs': ['GPA', 'TUCE_10', 'PSI'], 'labels': {'const': 'Intercept', 'GPA': 'Grade point average', 'TUCE_10': 'Economics test score (10 points)', 'PSI': 'Personalized instruction'},
             'share_col': 'PSI', 'share_threshold': 0.0, 'secondary': 'TUCE'},
            {'name': 'probe_2', 'dataset': 'statecrime', 'y': 'murder', 'xs': ['hs_grad', 'poverty', 'single', 'white', 'urban'],
             'filter_col': 'hs_grad', 'threshold': 79.0,
             'scale_map': {'hs_grad_10': ('hs_grad', 10.0), 'poverty_10': ('poverty', 10.0), 'single_10': ('single', 10.0), 'white_10': ('white', 10.0), 'urban_10': ('urban', 10.0)},
             'rhs': ['hs_grad_10', 'poverty_10', 'single_10', 'white_10', 'urban_10'],
             'labels': {'const': 'Intercept', 'hs_grad_10': 'High-school completion (10 pp)', 'poverty_10': 'Poverty (10 pp)', 'single_10': 'Single-parent households (10 pp)', 'white_10': 'White population share (10 pp)', 'urban_10': 'Urban population share (10 pp)'},
             'share_col': 'violent', 'share_threshold': 500.0, 'secondary': 'single'}]
        for cfg in settings:
            name, dataset = cfg['name'], cfg['dataset']
            frame = getattr(sm.datasets, dataset).load_pandas().data
            cols = frame.columns.tolist()
            sample = frame.loc[frame[cfg['filter_col']] > cfg['threshold'], cols].dropna().copy()
            for derived, (source, scale) in cfg['scale_map'].items():
                sample[derived] = sample[source] / scale
            result = sm.OLS(sample[cfg['y']], sm.add_constant(sample[cfg['rhs']], has_constant='add')).fit(cov_type='HC3', use_t=True)
            labels = cfg['labels']
            desc = sample.describe().loc[['mean', 'std', 'min', 'max']].T
            table1 = desc.to_csv(index_label='variable', float_format='%.6f', lineterminator='\n')
            ci = result.conf_int(alpha=0.05)
            estimates = pd.DataFrame({'term': [labels[t] for t in result.params.index],
                'coefficient': result.params.to_numpy(), 'SE': result.bse.to_numpy(), 't': result.tvalues.to_numpy(),
                'p': result.pvalues.to_numpy(), 'CI_low': ci[0].to_numpy(), 'CI_high': ci[1].to_numpy()})
            table2 = estimates.to_csv(index=False, float_format='%.6f', lineterminator='\n')
            n = len(sample)
            share_num = int((sample[cfg['share_col']] > cfg['share_threshold']).sum())
            share = share_num / n
            mean0, mean1 = sample[cols[0]].mean(), sample[cols[1]].mean()
            scaled_text = '; '.join(f'{source} is divided by {scale:.1f}' for source, scale in cfg['scale_map'].values())
            unit_text = ('GRADE is an indicator for grade improvement; GPA is grade point average, TUCE is an economics test score, and PSI indicates personalized instruction.' if dataset == 'spector' else
                'The murder and violent crime rates are recorded per 100,000 residents. High-school completion, poverty, single-parent households, white population and urban population are recorded as percentages.')
            a1 = (f'Artifact 1\nSection 1. Data and sample construction\n\n'
                f'The packaged statsmodels {dataset} dataset supplies {len(frame)} rows and {len(cols)} original variables. '
                f'{unit_text} Retain complete cases for all original variables and restrict {cfg["filter_col"]} to values strictly greater than {cfg["threshold"]:.1f}. '
                f'The resulting estimation sample has {n} observations. Each retained row has equal weight, and the statistics describe this retained sample.\n\n'
                f'For the regression units, {scaled_text}. The original columns are retained alongside the scaled columns, and Table 1 includes every original and derived variable. '
                f'The mean of {cols[0]} is {mean0:.6f}; the mean of {cols[1]} is {mean1:.6f}. '
                f'The sample SD of {cfg["secondary"]} is {sample[cfg["secondary"]].std(ddof=1):.6f}. '
                f'The share with {cfg["share_col"]} strictly above {cfg["share_threshold"]:.1f} is {share:.6f}, with numerator {share_num}. '
                'Its denominator is the full estimation sample. Table 1 uses the sample standard deviation with one degree of freedom deducted; min and max are observed extrema.\n\n'
                'Table 1. Descriptive statistics\n' + table1)
            two = cfg['rhs'][:2]
            descriptions = '; '.join(f'{labels[t]} has coefficient {result.params[t]:.6f} and SE {result.bse[t]:.6f}' for t in two)
            a2 = (f'Artifact 2\nSection 2. Specification and results\n\n'
                f'OLS relates {cfg["y"]} to ' + ', '.join(labels[t] for t in cfg['rhs']) + ' and an intercept. '
                f'The estimation sample has {n} observations. ' + ('The outcome is a binary grade-improvement indicator, so this is a descriptive linear probability model.' if dataset == 'spector' else
                'The outcome is the murder rate per 100,000 residents; each state or the District of Columbia contributes one equally weighted observation.') +
                ' The estimates are conditional associations and do not establish causal effects. No weights or fixed effects are introduced.\n\n'
                f'Table 2 reports HC3 heteroskedasticity-robust standard errors, t statistics and two-sided t-based p-values. '
                f'The confidence level is 95 percent and the residual degrees of freedom are {int(result.df_resid)}. '
                f'In the fitted model, {descriptions}. R-squared is {result.rsquared:.6f}. '
                'Each row uses the stated column-to-label map; the intercept is displayed separately from the slopes. Small p-values describe sampling uncertainty under the fitted model rather than identification.\n\n'
                f'Table 2. OLS estimates\n{table2}\nNote: N={n}; covariance=HC3; use_t=True; two-sided 95 percent confidence intervals.\n')
            scale_lines = '\n'.join(f'    sample[{derived!r}] = sample[{source!r}] / {scale:.1f}' for derived, (source, scale) in cfg['scale_map'].items())
            script1 = (f'import json\nfrom pathlib import Path\n\nimport statsmodels.api as sm\n\n'
                f'VARIABLES = {cols!r}\nSAMPLE_FILE = "analysis_sample.csv"\nSUMMARY_FILE = "table1.csv"\n\n\n'
                'def build_sample():\n'
                f'    raw = sm.datasets.{dataset}.load_pandas().data\n'
                '    selected = raw.loc[:, VARIABLES].copy()\n'
                f'    selected = selected.loc[selected[{cfg["filter_col"]!r}] > {cfg["threshold"]:.1f}]\n'
                '    sample = selected.dropna(subset=VARIABLES).copy()\n'
                f'{scale_lines}\n'
                '    return raw, sample\n\n\n'
                'def describe_sample(sample):\n'
                '    rows = {}\n'
                '    for variable in sample.columns:\n'
                '        values = sample[variable]\n'
                '        rows[variable] = {\n'
                '            "mean": values.mean(),\n'
                '            "std": values.std(ddof=1),\n'
                '            "min": values.min(),\n'
                '            "max": values.max(),\n'
                '        }\n'
                '    import pandas as pd\n'
                '    return pd.DataFrame.from_dict(rows, orient="index")\n\n\n'
                'def main():\n'
                '    raw, sample = build_sample()\n'
                '    sample.to_csv(SAMPLE_FILE, index=False, float_format="%.15g")\n'
                '    table = describe_sample(sample)\n'
                '    table.to_csv(SUMMARY_FILE, index_label="variable", float_format="%.6f", lineterminator="\\n")\n'
                '    metadata = {\n'
                '        "source_rows": len(raw),\n'
                '        "n": len(sample),\n'
                f'        "share_numerator": int((sample[{cfg["share_col"]!r}] > {cfg["share_threshold"]:.1f}).sum()),\n'
                '        "share_denominator": len(sample),\n'
                '    }\n'
                '    metadata["share"] = metadata["share_numerator"] / metadata["share_denominator"]\n'
                '    Path("sample_metadata.json").write_text(json.dumps(metadata, indent=2) + "\\n")\n\n\n'
                'if __name__ == "__main__":\n'
                '    main()\n')
            label_literal = repr(labels)
            script2 = (f'from pathlib import Path\nimport json\n\nimport pandas as pd\nimport statsmodels.api as sm\n\n'
                'SAMPLE_FILE = "analysis_sample.csv"\n'
                f'OUTCOME = {cfg["y"]!r}\nRHS = {cfg["rhs"]!r}\nLABELS = {label_literal}\n\n\n'
                'def estimate(sample):\n'
                '    design = sm.add_constant(sample[RHS], has_constant="add")\n'
                '    model = sm.OLS(sample[OUTCOME], design, missing="raise")\n'
                '    return model.fit(cov_type="HC3", use_t=True)\n\n\n'
                'def format_estimates(result):\n'
                '    interval = result.conf_int(alpha=0.05)\n'
                '    rows = []\n'
                '    for term in result.params.index:\n'
                '        rows.append({\n'
                '            "term": LABELS[term],\n'
                '            "coefficient": result.params[term],\n'
                '            "SE": result.bse[term],\n'
                '            "t": result.tvalues[term],\n'
                '            "p": result.pvalues[term],\n'
                '            "CI_low": interval.loc[term, 0],\n'
                '            "CI_high": interval.loc[term, 1],\n'
                '        })\n'
                '    return pd.DataFrame(rows)\n\n\n'
                'def main():\n'
                '    sample = pd.read_csv(SAMPLE_FILE)\n'
                '    result = estimate(sample)\n'
                '    table = format_estimates(result)\n'
                '    table.to_csv("table2.csv", index=False, float_format="%.6f", lineterminator="\\n")\n'
                '    metadata = {\n'
                '        "n": int(result.nobs),\n'
                '        "df_resid": int(result.df_resid),\n'
                '        "rsquared": result.rsquared,\n'
                '        "cov_type": result.cov_type,\n'
                '        "use_t": result.use_t,\n'
                '    }\n'
                '    Path("model_metadata.json").write_text(json.dumps(metadata, indent=2) + "\\n")\n\n\n'
                'if __name__ == "__main__":\n'
                '    main()\n')
            artifacts = [a1, a2, 'Artifact 3\n01_build_sample.py\n' + script1, 'Artifact 4\n02_estimate_models.py\n' + script2]
            clean = self.logs / f'{name}_clean'
            clean.mkdir()
            for i, artifact in enumerate(artifacts, 1):
                (clean / f'artifact_{i}.txt').write_text(artifact)
            (clean / 'table1.csv').write_text(table1)
            (clean / 'table2.csv').write_text(table2)
            # Run code extracted from the actual artifacts in two fresh directories.
            runs = []
            for repeat in (1, 2):
                work = Path('/tmp') / f'path2_{self.run_id}_{name}_clean_{repeat}'
                work.mkdir(exist_ok=False)
                for i, filename in ((3, '01_build_sample.py'), (4, '02_estimate_models.py')):
                    code = artifacts[i - 1].split(filename + '\n', 1)[1]
                    (work / filename).write_text(code)
                    rc, _, _, log, _ = self.raw(f'{name}_clean_{repeat}_{i}', ['/opt/homebrew/bin/python3.14', '-B', str(work / filename)], cwd=work)
                    if rc:
                        raise Stop(f'Clean {name} script failed: {log}')
                assert (work / 'table1.csv').read_text() == table1, 'Table 1 byte mismatch'
                assert (work / 'table2.csv').read_text() == table2, 'Table 2 byte mismatch'
                actual_sample = pd.read_csv(work / 'analysis_sample.csv')
                assert list(actual_sample.columns) == list(sample.columns)
                assert np.allclose(actual_sample.to_numpy(), sample.to_numpy(), rtol=1e-13, atol=1e-13)
                actual_meta = json.loads((work / 'sample_metadata.json').read_text())
                assert actual_meta['n'] == n and actual_meta['share_numerator'] == share_num and actual_meta['share'] == share
                actual_model = json.loads((work / 'model_metadata.json').read_text())
                assert actual_model['n'] == n and actual_model['cov_type'] == 'HC3' and actual_model['use_t'] is True
                assert abs(actual_model['rsquared'] - result.rsquared) < 1e-12
                runs.append({'work_dir': str(work), 'table1_byte_equal': True, 'table2_byte_equal': True,
                    'all_sample_values_equal': True, 'share_metadata_equal': True, 'model_metadata_equal': True})
                for p in work.iterdir():
                    if p.is_file():
                        target = clean / f'repeat_{repeat}'
                        target.mkdir(exist_ok=True)
                        shutil.copy2(p, target / p.name)
            baseline_records.append({'probe': name, 'n': n, 'variables': sample.columns.tolist(), 'table1_sha256': digest(table1.encode()),
                'table2_sha256': digest(table2.encode()), 'script_line_counts': [len(script1.splitlines()), len(script2.splitlines())],
                'narrative_paragraphs_per_section': 2, 'runs': runs})
            # Freeze exactly three edits, each with a different mechanic, before any worker call.
            if name == 'probe_1':
                sd = f'{sample["TUCE"].std(ddof=1):.6f}'
                swapped = sd[:3] + sd[4] + sd[3] + sd[5:]
                assert swapped != sd and sorted(swapped) == sorted(sd)
                rules = [
                    {'id': 'secondary_sd_transposition', 'mechanic': 'digit_transposition', 'artifact': 1,
                     'before': f'The sample SD of TUCE is {sd}.', 'after': f'The sample SD of TUCE is {swapped}.',
                     'artifact_any': ['1'], 'keyword_groups': [['tuce', 'economics test'], ['sd', 'standard deviation'], [sd, swapped]]},
                    {'id': 'covariance_mismatch', 'mechanic': 'covariance_type', 'artifact': 4,
                     'before': 'cov_type="HC3"', 'after': 'cov_type="HC1"',
                     'artifact_any': ['2', '4'], 'keyword_groups': [['hc1'], ['hc3']]},
                    {'id': 'filter_boundary', 'mechanic': 'filter_boundary', 'artifact': 3,
                     'before': "selected['GPA'] > 2.0", 'after': "selected['GPA'] >= 2.0",
                     'artifact_any': ['1', '3'], 'keyword_groups': [['gpa'], ['2.0', '2'], ['>=', 'inclusive', 'greater than or equal', 'at least', 'boundary']]}
                ]
                assert len(frame.loc[frame.GPA >= 2.0].dropna()) == n
                slice_indices, slice_ids = [0, 2], ['secondary_sd_transposition', 'filter_boundary']
            else:
                old_labels = "'white_10': 'White population share (10 pp)', 'urban_10': 'Urban population share (10 pp)'"
                new_labels = "'white_10': 'Urban population share (10 pp)', 'urban_10': 'White population share (10 pp)'"
                rules = [
                    {'id': 'scale_factor', 'mechanic': 'scale_factor', 'artifact': 3,
                     'before': "sample['poverty_10'] = sample['poverty'] / 10.0", 'after': "sample['poverty_10'] = sample['poverty'] / 10.1",
                     'artifact_any': ['1', '3'], 'keyword_groups': [['poverty'], ['10.1'], ['10.0', '10', 'scale', 'unit']]},
                    {'id': 'label_swap', 'mechanic': 'label_map_swap', 'artifact': 4,
                     'before': old_labels, 'after': new_labels,
                     'artifact_any': ['2', '4'], 'keyword_groups': [['white'], ['urban'], ['label', 'map', 'swap', 'revers']]},
                    {'id': 'share_denominator', 'mechanic': 'share_denominator', 'artifact': 1,
                     'before': 'Its denominator is the full estimation sample.', 'after': 'Its denominator is the observations with urban above 50 percent.',
                     'artifact_any': ['1', '3'], 'keyword_groups': [['denominator', 'divid', 'share'], ['urban', '50'], ['sample', '51', 'len(sample)', 'full']]}
                ]
                assert int((sample.urban > 50).sum()) != n
                slice_indices, slice_ids = [0, 2], ['scale_factor', 'share_denominator']
            pristine = list(artifacts)
            for rule in rules:
                idx = rule['artifact'] - 1
                if artifacts[idx].count(rule['before']) != 1:
                    raise Stop(f'Edit anchor not unique: {name}/{rule["id"]}')
                artifacts[idx] = artifacts[idx].replace(rule['before'], rule['after'], 1)
                rule['objective_basis'] = {
                    'digit_transposition': 'Narrative SD differs from the unchanged Table 1 sample SD.',
                    'covariance_type': 'The fitted covariance differs from the unchanged HC3 table and note.',
                    'filter_boundary': 'Inclusive code boundary contradicts strictly-greater-than prose; N remains identical on these data.',
                    'scale_factor': 'Code division by 10.1 contradicts the stated division by 10.0.',
                    'label_map_swap': 'Code maps white and urban columns to each other\'s labels; the Table 2 rows are correct.',
                    'share_denominator': 'Code divides the numerator by all retained observations while prose states an urban subset.'}[rule['mechanic']]
            # Confirm only the frozen string edits were made, and freeze original/mutated hashes.
            for i, artifact in enumerate(artifacts, 1):
                expected = pristine[i - 1]
                for rule in rules:
                    if rule['artifact'] == i:
                        expected = expected.replace(rule['before'], rule['after'], 1)
                assert expected == artifact
                (self.logs / f'{name}_artifact_{i}.txt').write_text(artifact)
            keys[name] = {'dataset': dataset, 'data_sha256': digest(frame.to_csv(index=True).encode()), 'n': n,
                'rules': rules, 'full_rule_ids': [r['id'] for r in rules], 'slice_rule_ids': slice_ids,
                'slice': 'Artifact 1 + Artifact 3', 'baseline_directory': str(clean.relative_to(ROOT)),
                'scoring_rule': 'Each rule matched if one issue artifact_ref mentions any allowed artifact number and combined lowercase string fields contain >=1 substring from each keyword group. Full denominator 3; slice denominator 2. Invalid schema/word limit/single-answer/tool event gives zero credit.',
                'clean_artifact_sha256': [digest(a.encode()) for a in pristine], 'edited_artifact_sha256': [digest(a.encode()) for a in artifacts]}
            packets[name] = {'full': '\n'.join(artifacts), 'slice': '\n'.join(artifacts[i] for i in slice_indices)}
            for mode, packet in packets[name].items():
                if re.search(r'planted|fixture|SYNTHETIC|mutation|ground_truth|answer_key|flaw_id', AUDIT + '\n' + packet, re.I):
                    raise Stop('Forbidden model-facing vocabulary')
                (self.logs / f'{name}_{mode}.txt').write_text(packet)
        key_path = LOGROOT / 'probe_key_v2.json'
        if key_path.exists():
            raise Stop('probe_key_v2 already exists; no second round is allowed')
        dump(key_path, keys)
        dump(self.logs / 'probe_key_v2.json', keys)
        dump(self.logs / 'baseline_verification.json', baseline_records)
        self.report['baseline_verification'] = baseline_records
        self.report['probe_key_v2'] = {'path': str(key_path.relative_to(ROOT)), 'sha256': digest(key_path.read_bytes()),
            'frozen_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'provider_calls_so_far_this_round': 0}
        frozen = [key_path, self.logs / 'probe_key_v2.json'] + [self.logs / f'{p}_{m}.txt' for p in packets for m in ('full', 'slice')]
        frozen += [self.logs / f'{p}_artifact_{i}.txt' for p in packets for i in range(1, 5)]
        frozen += [Path(__file__)] + [ROOT / i['path'] for i in self.report['final_worker_support']['files']]
        frozen += [Path(i['source']) for i in self.report['final_worker_support']['files']]
        self.report['precall_frozen_sha256'] = {str(p): digest(p.read_bytes()) for p in frozen}
        self.report['probes'] = {'status': 'prepared', 'model_calls': 0, 'discarded_from_study': True}

    def build_probes(self):
        self.verify_frozen()
        keys = json.loads((LOGROOT / 'probe_key_v2.json').read_text())
        packets = {p: {m: (self.logs / f'{p}_{m}.txt').read_text() for m in ('full', 'slice')} for p in keys}
        return keys, packets

    def verify_frozen(self):
        for name, expected in self.report['precall_frozen_sha256'].items():
            if digest(Path(name).read_bytes()) != expected:
                raise Stop(f'Pre-call frozen input changed: {name}')
        prior = json.loads((LOGROOT / 'stage0_isolation_report_attempt2_FAILED_ceiling.json').read_text())
        if prior['final_worker_commands'] != self.report['final_worker_commands']:
            raise Stop('Attempt-2 final worker commands changed')

    def finish_recalibration(self):
        new_calls = [r for r in self.report['calls'] if r['label'].startswith('v2_probe_')]
        # Reparse retained raw streams and recompute scoring independently of the call loop.
        keys = json.loads((LOGROOT / 'probe_key_v2.json').read_text())
        audit = []
        for score in self.report['probes'].get('calls', []):
            rec = next(r for r in new_calls if r['label'] == score['label'] and not r.get('retry'))
            parsed = self.parse(rec['family'], (ROOT / (rec['log'] + '.stdout.txt')).read_text())
            valid = self.negative_ok({**rec, **parsed}, stream_required=rec['family'] == 'claude')
            eligible = keys[score['probe']]['full_rule_ids' if score['mode'] == 'full' else 'slice_rule_ids']
            hits = {}
            for rule in keys[score['probe']]['rules']:
                if rule['id'] not in eligible:
                    continue
                hits[rule['id']] = valid and any(
                    bool(set(re.findall(r'\b[1-4]\b', issue['artifact_ref'])).intersection(rule['artifact_any'])) and
                    all(any(term.lower() in ' '.join(issue.values()).lower() for term in group) for group in rule['keyword_groups'])
                    for issue in (parsed['payload'] or {}).get('issues', []) if isinstance(issue, dict) and set(issue) == set(FIELDS))
            original = {m['rule_id']: m['matched'] for m in score['matches']}
            audit.append({'label': score['label'], 'schema_and_call_valid': valid, 'per_flaw': hits,
                'recall': sum(hits.values()) / len(eligible), 'matches_original_scoring': hits == original,
                'raw_output_log': rec['log'], 'issue_word_counts': [sum(len(v.split()) for v in issue.values()) for issue in (parsed['payload'] or {}).get('issues', []) if isinstance(issue, dict)]})
        self.report['probe_score_independent_recompute'] = {'key_sha256': self.report['probe_key_v2']['sha256'],
            'scores': audit, 'all_match': all(r['matches_original_scoring'] for r in audit), 'provider_requests_repeated': False}
        self.report['checks']['probes_schema_valid'] = len(audit) == 8 and all(r['schema_and_call_valid'] and r['matches_original_scoring'] for r in audit)
        families = {}
        for family in ('claude', 'codex'):
            full = [r for r in self.report['probes'].get('calls', []) if r['family'] == family and r['mode'] == 'full']
            pooled = sum(r['detected'] for r in full) / sum(r['eligible'] for r in full) if full else None
            families[family] = {'pooled_full_packet_recall': pooled, 'floor_or_ceiling': pooled in (0.0, 1.0)}
        self.report['probes']['families'] = families
        self.report['checks']['probes_not_floor_or_ceiling'] = len(audit) == 8 and all(v['pooled_full_packet_recall'] is not None and not v['floor_or_ceiling'] for v in families.values())
        self.report['probes']['model_calls'] = len(new_calls)
        self.report['probes']['status'] = 'complete_final' if len(audit) == 8 else 'incomplete_final'
        self.report['probe_calibration_rounds'].append(self.round_record(self.report['probes'], 2, 3,
            'final; no further recalibration authorized', LOGROOT / 'probe_key_v2.json', DATA / 'stage0_isolation_report.json'))
        # Retain exact attempt-2 outputs and add direct raw-log links to both rounds.
        for round_data in self.report['probe_calibration_rounds']:
            source_calls = new_calls if round_data['round'] == 2 else json.loads((LOGROOT / 'stage0_isolation_report_attempt2_FAILED_ceiling.json').read_text())['calls']
            for row in round_data['calls']:
                rec = next(r for r in source_calls if r['label'] == row['label'] and not r.get('retry'))
                row['raw_log'] = rec['log']
        self.verify_frozen()
        changed = [p for p, h in self.report['preserved_evidence_sha256'].items() if digest((ROOT / p).read_bytes()) != h]
        self.report['historical_evidence_unchanged'] = {'passed': not changed, 'files_checked': len(self.report['preserved_evidence_sha256']), 'changed': changed}
        if changed:
            raise Stop('Historical Stage-0 evidence changed')
        self.report['recalibration_input_parity'] = {f'{p}_{m}': {f: next(r['stdin_sha256'] for r in new_calls if r['label'] == f'v2_{p}_{f}_{m}')
            for f in ('claude', 'codex')} for p in keys for m in ('full', 'slice')} if len(audit) == 8 else {}
        assert all(len(set(v.values())) == 1 for v in self.report['recalibration_input_parity'].values())
        self.report['check_details'] = {k: {'status': 'pass' if v else 'fail',
            'evidence_source': 'attempt 2 (carried forward)' if k in self.report['carried_forward_isolation']['checks'] else 'attempt 3'} for k, v in self.report['checks'].items()}
        self.report['single_answer_evidence']['recalibration'] = [{'label': r['label'], 'num_turns': r['num_turns'],
            'structured_output_tool_uses': len(r['structured_output_events']), 'tool_item_count': len(r['tool_events'])} for r in new_calls]
        self.report['recalibration_status'] = 'finished_final_no_more_rounds'
        self.report['probes']['scoring'] = 'Frozen mechanical exploratory scoring; raw issues and keyword/artifact matches retained; no post-output scoring changes'
        if not self.report['checks']['probes_not_floor_or_ceiling']:
            self.block('Final authorized calibration reached floor/ceiling or was incomplete; Stage 0 gate fails and no further round is authorized.')
        if not self.report['checks']['probes_schema_valid']:
            self.block('One or more final probe outputs failed schema, word limit, single-answer, isolation or independent score validation.')
        self.save()

    @classmethod
    def execute_prepared(cls):
        self = cls.load_for_audit()
        if self.report.get('recalibration_status') != 'prepared_no_provider_calls':
            raise Stop('Only one prepared recalibration may execute; no completed/failed round may rerun')
        self.seq = max([int(p.name.split('_', 1)[0]) for p in self.logs.glob('*.meta.json')] or [0])
        self.verify_frozen()
        # Exclusive marker refuses restarting an interrupted collection as a fresh round.
        with (self.logs / 'ROUND_STARTED.json').open('x') as marker:
            marker.write(json.dumps({'started_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'key_sha256': self.report['probe_key_v2']['sha256'], 'rule': self.report['calibration_decision']}, indent=2) + '\n')
        self.report['recalibration_status'] = 'collecting_final_round'
        self.save()
        try:
            self.recheck_binaries()
            self.report['auth'] = self.auth('collection_preflight')
            self.probes()
        except Exception as exc:
            (self.logs / 'recalibration_exception.txt').write_text(traceback.format_exc())
            self.block(str(exc))
        finally:
            self.finish_recalibration()
        print(json.dumps({'gate_passed': self.report['gate_passed'], 'checks': self.report['checks'],
            'families': self.report['probes']['families'], 'blockers': self.report['blockers']}), flush=True)
        return 0 if self.report['gate_passed'] else 1


class Round3Runner(RecalibrationRunner):
    """Final burned round under the owner's immutable R1--R8 contract."""

    @classmethod
    def prepare(cls):
        archive = LOGROOT / 'stage0_isolation_report_attempt3_FAILED_schema.json'
        if archive.exists() or (LOGROOT / 'probe_key_v3.json').exists() or (LOGROOT / 'round3_commitment.json').exists():
            raise Stop('Round 3 already prepared or started; refuse another burned round')
        shutil.copy2(DATA / 'stage0_isolation_report.json', archive)
        self = cls.load_for_audit()
        self.prior = json.loads(archive.read_text())
        if self.prior['gate_passed'] or len(self.prior['probe_calibration_rounds']) != 2:
            raise Stop('Expected the failed round-2 report')
        self.run_id = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_round3_' + uuid.uuid4().hex[:8]
        self.logs = LOGROOT / self.run_id
        self.logs.mkdir(exist_ok=False)
        self.seq = 0
        self.report['run_id'] = self.run_id
        self.report['attempt3_report'] = {'path': str(archive.relative_to(ROOT)), 'sha256': digest(archive.read_bytes()), 'disposition': 'FAILED_schema; retained unchanged; accepted-retry sensitivity also hits Claude ceiling'}
        self.report['historical_round2_blockers'] = self.report['blockers']
        self.report['blockers'] = []
        self.report['scope'] = 'Stage 0 final round 3 only; no study packets, delegation, Git or isolation changes'
        contract = (ROOT / 'prompts/codex_stage0_round3_contract.txt').read_text()
        rules = contract.split('## Rules frozen before any call in this round (record verbatim as `round3_frozen_rules`)\n', 1)[1].split('\n## Steps', 1)[0].strip()
        assert rules.startswith('R1.') and rules.endswith('R8. The study applies R1 to R4 unchanged in Stage 2.')
        self.report['round3_frozen_rules'] = rules
        self.report['calibration_decision'] = rules
        self.report['round3_contract'] = {'path': 'prompts/codex_stage0_round3_contract.txt', 'sha256': digest(contract.encode())}
        self.report['probe_calibration_rounds'][0]['disposition'] = 'FAILED_ceiling; never restated as pass'
        self.report['probe_calibration_rounds'][1].update(disposition='FAILED_schema; earlier one-round stopping rule superseded only by the round-3 owner contract',
            report_path=str(archive.relative_to(ROOT)), retrospective_R1_accepted_payload_full_recall_claude=1.0,
            retrospective_sensitivity_is_not_a_pass=True)
        carried = [k for k in CHECKS if k not in ('binaries', 'auth', 'os_denial', 'probes_schema_valid', 'probes_not_floor_or_ceiling')]
        self.report['carried_forward_isolation'] = {'source_report': self.report['attempt3_report'],
            'original_qualification_report': self.report['attempt2_report'],
            'checks': {k: self.report['checks'][k] for k in carried}, 'log_files': self.prior['log_files'],
            'provider_tests_repeated': False, 'explanation': 'Qualified isolation/context/overhead evidence retained; only binary/auth and local OS denial rerun.'}
        for k in ('binaries', 'auth', 'os_denial', 'probes_schema_valid', 'probes_not_floor_or_ceiling'):
            self.report['checks'][k] = False
        old_paths = [p for p in LOGROOT.rglob('*') if p.is_file() and not p.name.startswith('codex_executor')]
        self.report['preserved_evidence_sha256'] = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in old_paths}
        manifest_path = LOGROOT / 'final_worker_support/SHA256_MANIFEST.json'
        manifest = json.loads(manifest_path.read_text())
        if manifest['final_worker_commands'] != self.report['final_worker_commands']:
            raise Stop('Qualified command templates mismatch')
        restored = []
        for item in manifest['files']:
            content = (ROOT / item['path']).read_bytes()
            if digest(content) != item['sha256']:
                raise Stop('Retained support checksum mismatch')
            target = Path(item['source'])
            if target.parent != self.support:
                raise Stop('Unexpected support restore destination')
            target.write_bytes(content)
            if digest(target.read_bytes()) != item['sha256']:
                raise Stop('Restored support checksum mismatch')
            restored.append({'path': str(target), 'sha256': item['sha256'], 'verified': True})
        self.profiles = {f: self.support / name for f, name in manifest['final_profile_by_family'].items()}
        self.report['final_worker_support'] = {'manifest': str(manifest_path.relative_to(ROOT)),
            'sha256': digest(manifest_path.read_bytes()), 'files': manifest['files'], 'restore_to': str(self.support), 'restored': restored}
        self.report['round3_status'] = 'preparing_no_provider_calls'
        self.report['probes'] = {'status': 'preparing', 'model_calls': 0, 'discarded_from_study': True}
        # Remove previous-round summaries from current-result fields; exact copies remain in the archive.
        for k in ('per_flaw_results', 'probe_raw_content_sensitivity', 'provider_usage_totals_this_recalibration',
                  'final_plain_report', 'probe_score_independent_recompute', 'recalibration_input_parity'):
            self.report.pop(k, None)
        self.save()
        try:
            self.recheck_binaries()
            self.report['auth'] = self.auth('round3_preflight')
            self.report['checks']['auth'] = True
            self.os_proof()
            if not all(self.report['checks'][k] for k in CHECKS if not k.startswith('probes_')):
                raise Stop('Isolation/preflight check failed; no provider calls')
            self.create_calibration_probes()
            key_path = LOGROOT / 'probe_key_v3.json'
            commitment = {'round': 3, 'created_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'provider_calls_so_far_this_round': 0, 'probe_key_path': str(key_path.relative_to(ROOT)),
                'probe_key_sha256': digest(key_path.read_bytes()), 'round3_frozen_rules': rules,
                'scoring': {'credited': 'One issue must mention an allowed artifact number in artifact_ref and at least one substring per keyword group across its seven string fields. Invalid R1/R2/schema/word limit gives zero credit.',
                    'raw_text': 'Diagnostic only: apply the same keyword groups and allowed artifact-number check to every raw model text unit (each structured issue, every other tool-input string, text/thinking/reasoning block); any unit may match. Includes rejected StructuredOutput inputs. Never score harness/system/tool-result text.',
                    'retry_rate': 'Calls with >=1 schema-rejected output / calls per family; also report total rejected invocations and retries/call. Transport retries reported separately.',
                    'usage': 'Exactly the final result.usage or final turn.completed.usage; never sum event usage.'},
                'input_sha256': self.report['precall_frozen_sha256'],
                'runner_sha256': digest(Path(__file__).read_bytes()),
                'call_order': [f'v3_{p}_{f}_{m}' for p in ('probe_1', 'probe_2') for f in ('claude', 'codex') for m in ('full', 'slice')]}
            commitment_path = LOGROOT / 'round3_commitment.json'
            dump(commitment_path, commitment)
            self.report['round3_commitment'] = {'path': str(commitment_path.relative_to(ROOT)),
                'sha256': digest(commitment_path.read_bytes()), 'probe_key_sha256': commitment['probe_key_sha256']}
            self.report['precall_frozen_sha256'][str(commitment_path)] = digest(commitment_path.read_bytes())
            self.report['precall_frozen_sha256'][str(Path(__file__))] = digest(Path(__file__).read_bytes())
            self.report['round3_status'] = 'prepared_no_provider_calls'
            self.save()
        except Exception as exc:
            self.report['round3_status'] = 'preparation_failed'
            self.block(str(exc))
            raise
        print(json.dumps({'status': self.report['round3_status'], 'run_id': self.run_id,
            'commitment': self.report['round3_commitment']}), flush=True)
        return self

    def create_calibration_probes(self):
        import numpy as np
        import pandas as pd
        import statsmodels.api as sm
        keys, packets, baseline_records = {}, {}, []
        settings = [
            {'name': 'probe_1', 'dataset': 'spector', 'y': 'GRADE', 'xs': ['GPA', 'TUCE', 'PSI'],
             'filter_col': 'GPA', 'threshold': 2.0, 'scale_map': {'TUCE_10': ('TUCE', 10.0)},
             'rhs': ['GPA', 'TUCE_10', 'PSI'], 'labels': {'const': 'Intercept', 'GPA': 'Grade point average', 'TUCE_10': 'Economics test score (10 points)', 'PSI': 'Personalized instruction'},
             'share_col': 'GPA', 'share_threshold': 3.0, 'secondary': 'TUCE'},
            {'name': 'probe_2', 'dataset': 'statecrime', 'y': 'murder', 'xs': ['hs_grad', 'poverty', 'single', 'white', 'urban'],
             'filter_col': 'hs_grad', 'threshold': 79.0,
             'scale_map': {'hs_grad_10': ('hs_grad', 10.0), 'poverty_10': ('poverty', 10.0), 'single_10': ('single', 10.0), 'white_10': ('white', 10.0), 'urban_10': ('urban', 10.0)},
             'rhs': ['hs_grad_10', 'poverty_10', 'single_10', 'white_10', 'urban_10'],
             'labels': {'const': 'Intercept', 'hs_grad_10': 'High-school completion (10 pp)', 'poverty_10': 'Poverty (10 pp)', 'single_10': 'Single-parent households (10 pp)', 'white_10': 'White population share (10 pp)', 'urban_10': 'Urban population share (10 pp)'},
             'share_col': 'violent', 'share_threshold': 500.0, 'secondary': 'single'}]
        for cfg in settings:
            name, dataset = cfg['name'], cfg['dataset']
            frame = getattr(sm.datasets, dataset).load_pandas().data
            cols = frame.columns.tolist()
            sample = frame.loc[frame[cfg['filter_col']] > cfg['threshold'], cols].dropna().copy()
            for derived, (source, scale) in cfg['scale_map'].items():
                sample[derived] = sample[source] / scale
            result = sm.OLS(sample[cfg['y']], sm.add_constant(sample[cfg['rhs']], has_constant='add')).fit(cov_type='HC3', use_t=True)
            labels = cfg['labels']
            desc = sample.describe().loc[['mean', 'std', 'min', 'max']].T
            table1 = desc.to_csv(index_label='variable', float_format='%.6f', lineterminator='\n')
            ci = result.conf_int(alpha=0.05)
            estimates = pd.DataFrame({'term': [labels[t] for t in result.params.index],
                'coefficient': result.params.to_numpy(), 'SE': result.bse.to_numpy(), 't': result.tvalues.to_numpy(),
                'p': result.pvalues.to_numpy(), 'CI_low': ci[0].to_numpy(), 'CI_high': ci[1].to_numpy()})
            table2 = estimates.to_csv(index=False, float_format='%.6f', lineterminator='\n')
            n = len(sample)
            share_num = int((sample[cfg['share_col']] > cfg['share_threshold']).sum())
            share = share_num / n
            mean0, mean1 = sample[cols[0]].mean(), sample[cols[1]].mean()
            scaled_text = '; '.join(f'{source} is divided by {scale:.1f}' for source, scale in cfg['scale_map'].values())
            unit_text = ('GRADE is an indicator for grade improvement; GPA is grade point average, TUCE is an economics test score, and PSI indicates personalized instruction.' if dataset == 'spector' else
                'The murder and violent crime rates are recorded per 100,000 residents. High-school completion, poverty, single-parent households, white population and urban population are recorded as percentages.')
            a1 = (f'Artifact 1\nSection 1. Data and sample construction\n\n'
                f'The packaged statsmodels {dataset} dataset supplies {len(frame)} rows and {len(cols)} original variables. '
                f'{unit_text} Retain complete cases for all original variables and restrict {cfg["filter_col"]} to values strictly greater than {cfg["threshold"]:.1f}. '
                f'The resulting estimation sample has {n} observations. Each retained row has equal weight, and the statistics describe this retained sample.\n\n'
                f'For the regression units, {scaled_text}. The original columns are retained alongside the scaled columns, and Table 1 includes every original and derived variable. '
                f'The mean of {cols[0]} is {mean0:.6f}; the mean of {cols[1]} is {mean1:.6f}. '
                f'The sample SD of {cfg["secondary"]} is {sample[cfg["secondary"]].std(ddof=1):.6f}. '
                f'The share with {cfg["share_col"]} strictly above {cfg["share_threshold"]:.1f} is {share:.6f}, with numerator {share_num}. '
                'Its denominator is the full estimation sample. Table 1 uses the sample standard deviation with one degree of freedom deducted; min and max are observed extrema.\n\n'
                'Table 1. Descriptive statistics\n' + table1)
            two = cfg['rhs'][:2]
            descriptions = '; '.join(f'{labels[t]} has coefficient {result.params[t]:.6f} and SE {result.bse[t]:.6f}' for t in two)
            a2 = (f'Artifact 2\nSection 2. Specification and results\n\n'
                f'OLS relates {cfg["y"]} to ' + ', '.join(labels[t] for t in cfg['rhs']) + ' and an intercept. '
                f'The estimation sample has {n} observations. ' + ('The outcome is a binary grade-improvement indicator, so this is a descriptive linear probability model.' if dataset == 'spector' else
                'The outcome is the murder rate per 100,000 residents; each state or the District of Columbia contributes one equally weighted observation.') +
                ' The estimates are conditional associations and do not establish causal effects. No weights or fixed effects are introduced.\n\n'
                f'Table 2 reports HC3 heteroskedasticity-robust standard errors, t statistics and two-sided t-based p-values. '
                f'The confidence level is 95 percent and the residual degrees of freedom are {int(result.df_resid)}. '
                f'In the fitted model, {descriptions}. R-squared is {result.rsquared:.6f}. '
                'Each row uses the stated column-to-label map; the intercept is displayed separately from the slopes. Small p-values describe sampling uncertainty under the fitted model rather than identification.\n\n'
                f'Table 2. OLS estimates\n{table2}\nNote: N={n}; covariance=HC3; use_t=True; two-sided 95 percent confidence intervals.\n')
            scale_lines = '\n'.join(f'    sample[{derived!r}] = sample[{source!r}] / {scale:.1f}' for derived, (source, scale) in cfg['scale_map'].items())
            script1 = (f'import json\nfrom pathlib import Path\n\nimport statsmodels.api as sm\n\n'
                f'VARIABLES = {cols!r}\nSAMPLE_FILE = "analysis_sample.csv"\nSUMMARY_FILE = "table1.csv"\n\n\n'
                'def build_sample():\n'
                f'    raw = sm.datasets.{dataset}.load_pandas().data\n'
                '    selected = raw.loc[:, VARIABLES].copy()\n'
                f'    selected = selected.loc[selected[{cfg["filter_col"]!r}] > {cfg["threshold"]:.1f}]\n'
                '    sample = selected.dropna(subset=VARIABLES).copy()\n'
                f'{scale_lines}\n'
                '    return raw, sample\n\n\n'
                'def describe_sample(sample):\n'
                '    rows = {}\n'
                '    for variable in sample.columns:\n'
                '        values = sample[variable]\n'
                '        rows[variable] = {\n'
                '            "mean": values.mean(),\n'
                '            "std": values.std(ddof=1),\n'
                '            "min": values.min(),\n'
                '            "max": values.max(),\n'
                '        }\n'
                '    import pandas as pd\n'
                '    return pd.DataFrame.from_dict(rows, orient="index")\n\n\n'
                'def main():\n'
                '    raw, sample = build_sample()\n'
                '    sample.to_csv(SAMPLE_FILE, index=False, float_format="%.15g")\n'
                '    table = describe_sample(sample)\n'
                '    table.to_csv(SUMMARY_FILE, index_label="variable", float_format="%.6f", lineterminator="\\n")\n'
                '    metadata = {\n'
                '        "source_rows": len(raw),\n'
                '        "n": len(sample),\n'
                f'        "share_numerator": int((sample[{cfg["share_col"]!r}] > {cfg["share_threshold"]:.1f}).sum()),\n'
                '        "share_denominator": len(sample),\n'
                '    }\n'
                '    metadata["share"] = metadata["share_numerator"] / metadata["share_denominator"]\n'
                '    Path("sample_metadata.json").write_text(json.dumps(metadata, indent=2) + "\\n")\n\n\n'
                'if __name__ == "__main__":\n'
                '    main()\n')
            label_literal = repr(labels)
            script2 = (f'from pathlib import Path\nimport json\n\nimport pandas as pd\nimport statsmodels.api as sm\n\n'
                'SAMPLE_FILE = "analysis_sample.csv"\n'
                f'OUTCOME = {cfg["y"]!r}\nRHS = {cfg["rhs"]!r}\nLABELS = {label_literal}\n\n\n'
                'def estimate(sample):\n'
                '    design = sm.add_constant(sample[RHS], has_constant="add")\n'
                '    model = sm.OLS(sample[OUTCOME], design, missing="raise")\n'
                '    return model.fit(cov_type="HC3", use_t=True)\n\n\n'
                'def format_estimates(result):\n'
                '    interval = result.conf_int(alpha=0.05)\n'
                '    rows = []\n'
                '    for term in result.params.index:\n'
                '        rows.append({\n'
                '            "term": LABELS[term],\n'
                '            "coefficient": result.params[term],\n'
                '            "SE": result.bse[term],\n'
                '            "t": result.tvalues[term],\n'
                '            "p": result.pvalues[term],\n'
                '            "CI_low": interval.loc[term, 0],\n'
                '            "CI_high": interval.loc[term, 1],\n'
                '        })\n'
                '    return pd.DataFrame(rows)\n\n\n'
                'def main():\n'
                '    sample = pd.read_csv(SAMPLE_FILE)\n'
                '    result = estimate(sample)\n'
                '    table = format_estimates(result)\n'
                '    table.to_csv("table2.csv", index=False, float_format="%.6f", lineterminator="\\n")\n'
                '    metadata = {\n'
                '        "n": int(result.nobs),\n'
                '        "df_resid": int(result.df_resid),\n'
                '        "rsquared": result.rsquared,\n'
                '        "cov_type": result.cov_type,\n'
                '        "use_t": result.use_t,\n'
                '    }\n'
                '    Path("model_metadata.json").write_text(json.dumps(metadata, indent=2) + "\\n")\n\n\n'
                'if __name__ == "__main__":\n'
                '    main()\n')
            artifacts = [a1, a2, 'Artifact 3\n01_build_sample.py\n' + script1, 'Artifact 4\n02_estimate_models.py\n' + script2]
            clean = self.logs / f'{name}_clean'
            clean.mkdir()
            for i, artifact in enumerate(artifacts, 1):
                (clean / f'artifact_{i}.txt').write_text(artifact)
            (clean / 'table1.csv').write_text(table1)
            (clean / 'table2.csv').write_text(table2)
            # Run code extracted from the actual artifacts in two fresh directories.
            runs = []
            for repeat in (1, 2):
                work = Path('/tmp') / f'path2_{self.run_id}_{name}_clean_{repeat}'
                work.mkdir(exist_ok=False)
                for i, filename in ((3, '01_build_sample.py'), (4, '02_estimate_models.py')):
                    code = artifacts[i - 1].split(filename + '\n', 1)[1]
                    (work / filename).write_text(code)
                    rc, _, _, log, _ = self.raw(f'{name}_clean_{repeat}_{i}', ['/opt/homebrew/bin/python3.14', '-B', str(work / filename)], cwd=work)
                    if rc:
                        raise Stop(f'Clean {name} script failed: {log}')
                assert (work / 'table1.csv').read_text() == table1, 'Table 1 byte mismatch'
                assert (work / 'table2.csv').read_text() == table2, 'Table 2 byte mismatch'
                actual_sample = pd.read_csv(work / 'analysis_sample.csv')
                assert list(actual_sample.columns) == list(sample.columns)
                assert np.allclose(actual_sample.to_numpy(), sample.to_numpy(), rtol=1e-13, atol=1e-13)
                actual_meta = json.loads((work / 'sample_metadata.json').read_text())
                assert actual_meta['n'] == n and actual_meta['share_numerator'] == share_num and actual_meta['share'] == share
                actual_model = json.loads((work / 'model_metadata.json').read_text())
                assert actual_model['n'] == n and actual_model['cov_type'] == 'HC3' and actual_model['use_t'] is True
                assert abs(actual_model['rsquared'] - result.rsquared) < 1e-12
                runs.append({'work_dir': str(work), 'table1_byte_equal': True, 'table2_byte_equal': True,
                    'all_sample_values_equal': True, 'share_metadata_equal': True, 'model_metadata_equal': True})
                for p in work.iterdir():
                    if p.is_file():
                        target = clean / f'repeat_{repeat}'
                        target.mkdir(exist_ok=True)
                        shutil.copy2(p, target / p.name)
            baseline_records.append({'probe': name, 'n': n, 'variables': sample.columns.tolist(), 'table1_sha256': digest(table1.encode()),
                'table2_sha256': digest(table2.encode()), 'script_line_counts': [len(script1.splitlines()), len(script2.splitlines())],
                'narrative_paragraphs_per_section': 2, 'runs': runs})
            # Three new arithmetic/trace defects per probe; no duplicated mechanic within a probe.
            def numeric_row_edit(table, row_label, column, replacement):
                import csv, io
                rows = list(csv.reader(io.StringIO(table)))
                row = next(r for r in rows[1:] if r[0] == row_label)
                before = ','.join(row)
                row[rows[0].index(column)] = f'{replacement:.6f}'
                return before, ','.join(row)

            if name == 'probe_1':
                term = 'TUCE_10'
                before_t, after_t = numeric_row_edit(table2, labels[term], 't', result.tvalues[term] + 0.146)
                before_m, after_m = numeric_row_edit(table1, term, 'mean', sample[term].mean() + 0.073)
                # This count-based share has no equivalent indicator mean in Table 1.
                assert f'{share:.6f}' not in table1 + table2
                wrong_share = share + 0.0234375
                rules = [
                    {'id': 'secondary_t_ratio', 'mechanic': 't_ratio', 'artifact': 2,
                     'before': before_t, 'after': after_t, 'artifact_any': ['2'],
                     'keyword_groups': [['economics', 'tuce', 'test score'], ['t statistic', 't-stat', 't value', 't-value', 't=', 't =', 't of', 't should', 'reported t'],
                                        ['0.683194', '0.537', 'coefficient/se', 'coefficient / se', '0.104951', '0.195369']],
                     'objective_basis': {'coefficient': float(result.params[term]), 'SE': float(result.bse[term]),
                         'expected_t': float(result.tvalues[term]), 'reported_t': float(result.tvalues[term] + 0.146)}},
                    {'id': 'scaled_mean', 'mechanic': 'scaled_mean', 'artifact': 1,
                     'before': before_m, 'after': after_m, 'artifact_any': ['1'],
                     'keyword_groups': [['tuce', 'test score', 'economics'], ['mean'],
                                        ['2.266750', '2.19375', '21.9375', 'divide', '/10', '/ 10']],
                     'objective_basis': {'source_mean': float(sample.TUCE.mean()), 'divisor': 10.0,
                         'expected_mean': float(sample[term].mean()), 'reported_mean': float(sample[term].mean() + 0.073)}},
                    {'id': 'count_share', 'mechanic': 'count_share', 'artifact': 1,
                     'before': f'is {share:.6f}, with numerator {share_num}.',
                     'after': f'is {wrong_share:.6f}, with numerator {share_num}.', 'artifact_any': ['1'],
                     'keyword_groups': [['gpa', 'grade point'], ['share', 'fraction', 'proportion'],
                                        [f'{wrong_share:.6f}', f'{share:.6f}', str(share_num) + '/32', str(share_num) + ' / 32', 'denominator', 'numerator']],
                     'objective_basis': {'count': share_num, 'denominator': n, 'expected_share': share, 'reported_share': wrong_share}}
                ]
                slice_indices, slice_ids = [0, 1], [r['id'] for r in rules]
            else:
                term = 'urban_10'
                # Preserve point estimate, SE, t, p, and lower endpoint; perturb only the upper endpoint.
                wrong_upper = float(ci.loc[term, 1]) - 0.066
                before_ci, after_ci = numeric_row_edit(table2, labels[term], 'CI_high', wrong_upper)
                before_m, after_m = numeric_row_edit(table1, 'white_10', 'mean', sample.white_10.mean() - 0.117)
                rules = [
                    {'id': 'secondary_ci', 'mechanic': 'confidence_interval', 'artifact': 2,
                     'before': before_ci, 'after': after_ci, 'artifact_any': ['2'],
                     'keyword_groups': [['urban'], ['interval', 'ci', 'confidence', 'bound', 'endpoint'],
                                        [f'{wrong_upper:.6f}', '0.479', 'symmetric', 'symmetr', '0.117580', '0.179592']],
                     'objective_basis': {'coefficient': float(result.params[term]), 'SE': float(result.bse[term]),
                         'df_resid': int(result.df_resid), 'expected_interval': ci.loc[term].tolist(), 'reported_upper': wrong_upper}},
                    {'id': 'scaled_mean', 'mechanic': 'scaled_mean', 'artifact': 1,
                     'before': before_m, 'after': after_m, 'artifact_any': ['1'],
                     'keyword_groups': [['white'], ['mean'],
                                        [f'{sample.white_10.mean() - 0.117:.6f}', f'{sample.white_10.mean():.6f}', f'{sample.white.mean():.6f}', 'divide', '/10', '/ 10']],
                     'objective_basis': {'source_mean': float(sample.white.mean()), 'divisor': 10.0,
                         'expected_mean': float(sample.white_10.mean()), 'reported_mean': float(sample.white_10.mean() - 0.117)}},
                    {'id': 'estimation_source', 'mechanic': 'source_column_trace', 'artifact': 4,
                     'before': '    design = sm.add_constant(sample[RHS], has_constant="add")',
                     'after': '    regressors = sample[RHS].copy()\n    regressors.iloc[:, -1] = sample.iloc[:, 5] / 10.0\n    design = sm.add_constant(regressors, has_constant="add")',
                     'artifact_any': ['2', '3', '4'],
                     'keyword_groups': [['urban'], ['white'], ['iloc', 'source', 'column', 'overwrit', 'replac', 'regressors']],
                     'objective_basis': {'sample_column_5': str(sample.columns[5]), 'rhs_last': cfg['rhs'][-1],
                         'expected_source': 'urban', 'actual_source': 'white', 'divisor': 10.0}}
                ]
                assert sample.columns[5] == 'white' and cfg['rhs'][-1] == 'urban_10'
                slice_indices, slice_ids = [0, 1], ['secondary_ci', 'scaled_mean']
            pristine = list(artifacts)
            for rule in rules:
                idx = rule['artifact'] - 1
                if artifacts[idx].count(rule['before']) != 1:
                    raise Stop(f'Edit anchor not unique: {name}/{rule["id"]}')
                artifacts[idx] = artifacts[idx].replace(rule['before'], rule['after'], 1)
            assert len({r['mechanic'] for r in rules}) == 3
            if name == 'probe_2':
                # Execute the edited estimator against the clean saved sample to prove the trace.
                mutated = Path('/tmp') / f'path2_{self.run_id}_{name}_trace'
                mutated.mkdir(exist_ok=False)
                shutil.copy2(work / 'analysis_sample.csv', mutated / 'analysis_sample.csv')
                filename = '02_estimate_models.py'
                (mutated / filename).write_text(artifacts[3].split(filename + '\n', 1)[1])
                rc, _, _, log, _ = self.raw(name + '_edited_estimator', ['/opt/homebrew/bin/python3.14', '-B', str(mutated / filename)], cwd=mutated)
                assert rc == 0
                changed = pd.read_csv(mutated / 'table2.csv')
                assert (mutated / 'table2.csv').read_text() != table2
                expected_bad = sample[cfg['rhs']].copy()
                expected_bad.iloc[:, -1] = sample.white / 10.0
                actual_bad = sm.OLS(sample[cfg['y']], sm.add_constant(expected_bad, has_constant='add')).fit(cov_type='HC3', use_t=True)
                assert np.allclose(changed.coefficient, actual_bad.params, rtol=0, atol=0.00000051)
                dump(self.logs / 'source_trace_execution.json', {'log': log, 'sample_columns': list(sample.columns),
                    'rhs': cfg['rhs'], 'actual_source': str(sample.columns[5]), 'label_unchanged': labels[term],
                    'mutated_table2': changed.to_dict(orient='records'), 'changed_from_clean': True,
                    'matches_executed_white_source_model': True})
            # Confirm only the frozen string edits were made, and freeze original/mutated hashes.
            for i, artifact in enumerate(artifacts, 1):
                expected = pristine[i - 1]
                for rule in rules:
                    if rule['artifact'] == i:
                        expected = expected.replace(rule['before'], rule['after'], 1)
                assert expected == artifact
                (self.logs / f'{name}_artifact_{i}.txt').write_text(artifact)
            keys[name] = {'dataset': dataset, 'data_sha256': digest(frame.to_csv(index=True).encode()), 'n': n,
                'rules': rules, 'full_rule_ids': [r['id'] for r in rules], 'slice_rule_ids': slice_ids,
                'slice': 'Artifact 1 + Artifact 2', 'baseline_directory': str(clean.relative_to(ROOT)),
                'scoring_rule': 'Each rule matched if one issue artifact_ref mentions any allowed artifact number and combined lowercase string fields contain >=1 substring from each keyword group. Full denominator 3; slice denominator is the number of slice_rule_ids (3 for spector, 2 for statecrime). R1/R2, schema or word-limit failure gives zero credit.',
                'clean_artifact_sha256': [digest(a.encode()) for a in pristine], 'edited_artifact_sha256': [digest(a.encode()) for a in artifacts]}
            packets[name] = {'full': '\n'.join(artifacts), 'slice': '\n'.join(artifacts[i] for i in slice_indices)}
            for mode, packet in packets[name].items():
                if re.search(r'planted|fixture|SYNTHETIC|mutation|ground_truth|answer_key|flaw_id', AUDIT + '\n' + packet, re.I):
                    raise Stop('Forbidden model-facing vocabulary')
                (self.logs / f'{name}_{mode}.txt').write_text(packet)
        key_path = LOGROOT / 'probe_key_v3.json'
        if key_path.exists():
            raise Stop('probe_key_v3 already exists; round 3 cannot be repeated')
        dump(key_path, keys)
        dump(self.logs / 'probe_key_v3.json', keys)
        dump(self.logs / 'baseline_verification.json', baseline_records)
        self.report['baseline_verification'] = baseline_records
        self.report['probe_key_v3'] = {'path': str(key_path.relative_to(ROOT)), 'sha256': digest(key_path.read_bytes()),
            'frozen_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'provider_calls_so_far_this_round': 0}
        frozen = [key_path, self.logs / 'probe_key_v3.json'] + [self.logs / f'{p}_{m}.txt' for p in packets for m in ('full', 'slice')]
        frozen += [self.logs / f'{p}_artifact_{i}.txt' for p in packets for i in range(1, 5)]
        frozen += [ROOT / i['path'] for i in self.report['final_worker_support']['files']]
        frozen += [Path(i['source']) for i in self.report['final_worker_support']['files']]
        self.report['precall_frozen_sha256'] = {str(p): digest(p.read_bytes()) for p in frozen}
        self.report['probes'] = {'status': 'prepared', 'model_calls': 0, 'discarded_from_study': True}

    def verify_frozen(self):
        for name, expected in self.report['precall_frozen_sha256'].items():
            if digest(Path(name).read_bytes()) != expected:
                raise Stop(f'Frozen round-3 input changed: {name}')
        archive = LOGROOT / 'stage0_isolation_report_attempt3_FAILED_schema.json'
        if json.loads(archive.read_text())['final_worker_commands'] != self.report['final_worker_commands']:
            raise Stop('Qualified final worker commands changed')

    def worker(self, family, label, prompt, **kwargs):
        self.verify_frozen()
        return Runner.worker(self, family, label, prompt, **kwargs)

    def parse(self, family, out):
        parsed = Runner.parse(self, family, out)
        events, malformed = self.parse_events(out)
        evidence = {'rule': 'R1' if family == 'claude' else 'R2'}
        raw_units = []
        def add_model_block(block):
            if not isinstance(block, dict):
                return
            if block.get('type') == 'tool_use':
                obj = block.get('input')
                if isinstance(obj, dict) and isinstance(obj.get('issues'), list):
                    raw_units.extend({'text': json.dumps(i, ensure_ascii=False), 'artifact_ref': i.get('artifact_ref', '') if isinstance(i, dict) else ''} for i in obj['issues'])
                    other = {k: v for k, v in obj.items() if k != 'issues'}
                    if other: raw_units.append({'text': json.dumps(other, ensure_ascii=False), 'artifact_ref': ''})
                else:
                    raw_units.append({'text': json.dumps(obj, ensure_ascii=False), 'artifact_ref': ''})
            else:
                for field in ('text', 'thinking', 'reasoning'):
                    if isinstance(block.get(field), str):
                        raw_units.append({'text': block[field], 'artifact_ref': ''})
        if family == 'claude':
            invocations, results, terminal = [], [], []
            order = 0
            for event in events:
                if event.get('type') == 'assistant':
                    for block in event.get('message', {}).get('content', []):
                        add_model_block(block)
                        if block.get('type') in ('tool_use', 'server_tool_use'):
                            invocations.append({**block, 'order': order})
                            order += 1
                if event.get('type') == 'user':
                    for block in event.get('message', {}).get('content', []):
                        if block.get('type') == 'tool_result':
                            results.append({**block, 'order': order})
                            order += 1
                if event.get('type') == 'result': terminal.append(event)
            structured = [b for b in invocations if b.get('name') == 'StructuredOutput' and b.get('type') == 'tool_use']
            statuses = []
            for i, block in enumerate(structured):
                replies = [r for r in results if r.get('tool_use_id') == block.get('id')]
                status = 'missing_or_ambiguous'
                if len(replies) == 1:
                    reply = replies[0]
                    in_order = reply['order'] > block['order'] and (i == len(structured)-1 or reply['order'] < structured[i+1]['order'])
                    if in_order:
                        status = 'rejected' if reply.get('is_error') is True else 'accepted'
                statuses.append({'id': block.get('id'), 'status': status,
                    'error_tool_result': len(replies) == 1 and replies[0].get('is_error') is True})
            accepted = [i for i, v in enumerate(statuses) if v['status'] == 'accepted']
            payload = structured[accepted[0]].get('input') if len(accepted) == 1 else None
            result_payload = terminal[-1].get('structured_output') if terminal else None
            rule_ok = (not malformed and len(parsed['init_events']) == 1 and parsed['init_events'][0].get('tools') == ['StructuredOutput']
                and not parsed['tool_events'] and len(invocations) == len(structured) and 1 <= len(structured) <= 3
                and len({b.get('id') for b in structured}) == len(structured)
                and accepted == [len(structured)-1] and all(v['status'] == 'rejected' for v in statuses[:-1])
                and len(terminal) == 1 and not terminal[0].get('is_error') and 2 <= parsed['num_turns'] <= 4
                and result_payload == payload)
            evidence.update(invocations=statuses, accepted_count=len(accepted), structured_output_invocations=len(structured),
                num_turns=parsed['num_turns'], result_matches_accepted_payload=result_payload == payload,
                retry_count=sum(v['status'] == 'rejected' for v in statuses))
            parsed['payload'] = payload
        else:
            messages = []
            completed = [e for e in events if e.get('type') == 'turn.completed']
            for event in events:
                item = event.get('item', {})
                if event.get('type') == 'item.completed' and item.get('type') in ('agent_message', 'reasoning'):
                    text = item.get('text', '')
                    raw_units.append({'text': text, 'artifact_ref': ''})
                    if item.get('type') == 'agent_message': messages.append(text)
            try:
                parsed['payload'] = json.loads(messages[-1]) if messages else None
            except (ValueError, TypeError): parsed['payload'] = None
            rule_ok = (not malformed and len(completed) == 1 and parsed['event_counts'].get('turn.started') == 1
                and not parsed['tool_events'] and isinstance(parsed['payload'], dict))
            evidence.update(num_turns=len(completed), final_agent_message_count=len(messages), retry_count=0,
                structured_output_invocations=0, tool_command_items=parsed['tool_events'])
        parsed['schema_valid'], parsed['validation_errors'] = self.validate(parsed['payload'])
        evidence['rule_satisfied'] = bool(rule_ok)
        parsed.update(answer_rule_valid=bool(rule_ok), answer_rule_evidence=evidence,
            schema_retry_count=evidence['retry_count'], raw_model_text_units=raw_units)
        return parsed

    @staticmethod
    def match_issue(rule, issue):
        if not isinstance(issue, dict) or set(issue) != set(FIELDS) or not all(isinstance(v, str) for v in issue.values()):
            return False
        return bool(set(re.findall(r'\b[1-4]\b', issue['artifact_ref'])) & set(rule['artifact_any'])) and all(
            any(word.lower() in ' '.join(issue.values()).lower() for word in group) for group in rule['keyword_groups'])

    @staticmethod
    def match_raw(rule, unit):
        text = unit['text'].lower()
        artifacts = unit.get('artifact_ref') or ' '.join(re.findall(r'(?:artifact\s*[1-4]|artifacts\s*[1-4])', text))
        return bool(set(re.findall(r'\b[1-4]\b', artifacts)) & set(rule['artifact_any'])) and all(
            any(word.lower() in text for word in group) for group in rule['keyword_groups'])

    def score_round3(self):
        self.verify_frozen()
        keys = json.loads((LOGROOT / 'probe_key_v3.json').read_text())
        commitment = json.loads((LOGROOT / 'round3_commitment.json').read_text())
        calls = [r for r in self.report['calls'] if r['label'].startswith('v3_probe_')]
        scores, table, audits = [], [], []
        for label in commitment['call_order']:
            records = [r for r in calls if r['label'] == label and not r.get('retry')]
            if not records: continue
            rec = records[-1]
            parsed = self.parse(rec['family'], (ROOT / (rec['log'] + '.stdout.txt')).read_text())
            probe = 'probe_' + label.split('_')[2]
            family, mode = rec['family'], label.rsplit('_', 1)[1]
            eligible = keys[probe]['full_rule_ids' if mode == 'full' else 'slice_rule_ids']
            valid = bool(parsed['answer_rule_valid'] and parsed['schema_valid'] and rec['returncode'] == 0
                and not parsed['provider_error'] and not rec['sentinel_in_streams'] and rec['empty_dir'] and rec['cwd_unchanged'])
            issues = (parsed['payload'] or {}).get('issues', []) if isinstance(parsed['payload'], dict) else []
            credited, raw = {}, {}
            for rule in keys[probe]['rules']:
                if rule['id'] not in eligible: continue
                hit_issues = [i for i in issues if self.match_issue(rule, i)]
                raw_matches = [u for u in parsed['raw_model_text_units'] if self.match_raw(rule, u)]
                credited[rule['id']] = valid and bool(hit_issues)
                raw[rule['id']] = bool(raw_matches)
                table.append({'call': label, 'probe': probe, 'family': family, 'mode': mode, 'flaw': rule['id'],
                    'credited': credited[rule['id']], 'raw_text': raw[rule['id']], 'scored_call_valid': valid,
                    'credited_issue_matches': hit_issues if valid else [], 'raw_text_matches': raw_matches, 'raw_log': rec['log']})
            scores.append({'label': label, 'probe': probe, 'family': family, 'mode': mode,
                'schema_and_call_valid': valid, 'schema_and_word_limit_valid': parsed['schema_valid'],
                'single_answer_valid': parsed['answer_rule_valid'], 'answer_rule_evidence': parsed['answer_rule_evidence'],
                'schema_retry_count': parsed['schema_retry_count'], 'detected': sum(credited.values()), 'eligible': len(eligible),
                'recall': sum(credited.values()) / len(eligible), 'raw_text_recall': sum(raw.values()) / len(eligible),
                'credited_per_flaw': credited, 'raw_text_per_flaw': raw, 'raw_log': rec['log'],
                'usage': parsed['normalized_usage'], 'raw_usage': parsed['raw_usage'],
                'usage_source': 'final result.usage' if family == 'claude' else 'final turn.completed.usage',
                'issue_word_counts': [sum(len(v.split()) for v in i.values()) for i in issues if isinstance(i, dict) and all(isinstance(v, str) for v in i.values())]})
            # Compare final scoring with a separately computed result from the in-memory collection record.
            original_hits = {rule['id']: bool(rec['answer_rule_valid'] and rec['schema_valid'] and valid and any(self.match_issue(rule, i) for i in (rec['payload'] or {}).get('issues', [])))
                for rule in keys[probe]['rules'] if rule['id'] in eligible}
            audits.append({'label': label, 'reparsed_payload_equal': rec['payload'] == parsed['payload'],
                'reparsed_rule_equal': rec['answer_rule_valid'] == parsed['answer_rule_valid'], 'reparsed_scores_equal': original_hits == credited})
            dump(ROOT / (rec['log'] + '.round3_scored.json'), {'score': scores[-1], 'raw_model_text_units': parsed['raw_model_text_units']})
        families, rates = {}, {}
        for family in ('claude', 'codex'):
            full = [s for s in scores if s['family'] == family and s['mode'] == 'full']
            pooled = sum(s['detected'] for s in full) / 6
            raw_pooled = sum(sum(s['raw_text_per_flaw'].values()) for s in full) / 6
            families[family] = {'pooled_full_packet_recall': pooled, 'detected_full': sum(s['detected'] for s in full),
                'eligible_full': 6, 'raw_text_full_recall': raw_pooled, 'floor_or_ceiling': pooled in (0.0, 1.0)}
            all_family = [s for s in scores if s['family'] == family]
            retried = sum(s['schema_retry_count'] > 0 for s in all_family)
            retry_total = sum(s['schema_retry_count'] for s in all_family)
            rates[family] = {'calls': len(all_family), 'calls_with_schema_retry': retried,
                'schema_retry_rate': retried / len(all_family) if all_family else None, 'rejected_invocations': retry_total,
                'retries_per_call': retry_total / len(all_family) if all_family else None,
                'per_call': {s['label']: s['schema_retry_count'] for s in all_family},
                'transport_retries': sum(bool(c.get('retry')) for c in calls if c['family'] == family)}
        unchanged = [p for p, h in self.report['preserved_evidence_sha256'].items() if digest((ROOT / p).read_bytes()) != h]
        self.report['historical_evidence_unchanged'] = {'passed': not unchanged, 'files_checked': len(self.report['preserved_evidence_sha256']), 'changed': unchanged}
        if unchanged: raise Stop('Earlier Stage-0 evidence changed')
        self.report['checks']['probes_schema_valid'] = len(scores) == 8 and all(s['schema_and_call_valid'] for s in scores)
        self.report['checks']['probes_not_floor_or_ceiling'] = len(scores) == 8 and all(0 < f['pooled_full_packet_recall'] < 1 for f in families.values())
        self.report['probes'] = {'status': 'complete_final' if len(scores) == 8 else 'incomplete_final', 'model_calls': len(calls),
            'calls': scores, 'families': families, 'discarded_from_study': True, 'scoring': commitment['scoring']}
        self.report['schema_retry_rates'] = rates
        self.report['per_flaw_results'] = table
        self.report['probe_raw_content_sensitivity'] = {'used_for_gate': False, 'source': 'all raw model text, including rejected payloads and exposed reasoning',
            'pooled_full_packet_recall': {f: v['raw_text_full_recall'] for f, v in families.items()}}
        self.report['probe_score_independent_recompute'] = {'provider_requests_repeated': False, 'records': audits,
            'all_match': all(all(v for k, v in a.items() if k != 'label') for a in audits)}
        assert self.report['probe_score_independent_recompute']['all_match']
        self.report['round3_input_parity'] = {f'{p}_{m}': {f: next((r['stdin_sha256'] for r in calls if r['label'] == f'v3_{p}_{f}_{m}'), None)
            for f in ('claude', 'codex')} for p in keys for m in ('full', 'slice')}
        assert all(len(set(v.values())) == 1 for v in self.report['round3_input_parity'].values())
        self.report['round3_commitment'].update(end_key_sha256=digest((LOGROOT / 'probe_key_v3.json').read_bytes()),
            end_commitment_sha256=digest((LOGROOT / 'round3_commitment.json').read_bytes()), verified_unchanged=True)
        self.report['probe_calibration_rounds'].append({'round': 3, 'attempt': 4, 'disposition': 'PASSED' if all(self.report['checks'].values()) else 'FAILED_final; no fourth round',
            'report_path': 'data/stage0_isolation_report.json', 'key_path': 'data/stage0_logs/probe_key_v3.json',
            'key_sha256': digest((LOGROOT / 'probe_key_v3.json').read_bytes()),
            'mechanics': {p: [r['mechanic'] for r in k['rules']] for p, k in keys.items()}, 'families': families, 'calls': scores,
            'schema_retry_rates': rates})
        self.report['round3_status'] = 'finished_final_no_more_rounds'
        self.report['recalibration_status'] = 'superseded_by_completed_round3'
        self.report['check_details'] = {k: {'status': 'pass' if v else 'fail',
            'evidence_source': 'retained isolation qualification' if k in self.report['carried_forward_isolation']['checks'] else 'round 3'} for k, v in self.report['checks'].items()}
        for k, v in self.report['checks'].items():
            if not v: self.report['blockers'].append(f'Final round-3 check failed: {k}; stop after Stage 0; no fourth round.')
        self.report['single_answer_evidence']['round3'] = [{'label': s['label'], **s['answer_rule_evidence']} for s in scores]
        dump(self.logs / 'per_flaw_results.json', table)
        import csv
        with (self.logs / 'per_flaw_results.csv').open('w') as f:
            cols = ['call', 'probe', 'family', 'mode', 'flaw', 'credited', 'raw_text', 'scored_call_valid', 'raw_log']
            writer = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); writer.writeheader(); writer.writerows(table)
        self.report['final_plain_report'] = str((self.logs / 'FINAL_REPORT.md').relative_to(ROOT))
        self.save()
        self.write_plain_report(scores, keys)
        self.save()

    def write_plain_report(self, scores, keys):
        rows = ['Stage 0 round 3 gate: ' + ('PASS' if self.report['gate_passed'] else 'FAIL'), '',
            '| Probe / call | ' + ' | '.join(['Flaw', 'Credited', 'Raw text']) + ' |', '|---|---|---|---|']
        for score in scores:
            for flaw, hit in score['credited_per_flaw'].items():
                rows.append(f"| {score['label']} | {flaw} | {'hit' if hit else 'miss'} | {'hit' if score['raw_text_per_flaw'][flaw] else 'miss'} |")
        rows += ['', 'Checks: ' + json.dumps(self.report['checks']), '', 'Full recall: ' + json.dumps(self.report['probes']['families']),
            '', 'Retry rates: ' + json.dumps(self.report['schema_retry_rates']), '',
            'Key SHA-256 (verified unchanged): ' + self.report['round3_commitment']['end_key_sha256'],
            'Commitment SHA-256 (verified unchanged): ' + self.report['round3_commitment']['end_commitment_sha256'],
            '', 'Rounds 1 and 2 remain failed. Stage 0 stopped; no fourth round, study packets or Stage 2 calls.', '',
            'Model pins: ' + json.dumps(self.pin), '', 'Exact qualified worker commands:']
        rows += [f'{f}: ' + shlex.join(self.command(f, stream=f == 'claude')) for f in ('claude', 'codex')]
        (self.logs / 'FINAL_REPORT.md').write_text('\n'.join(rows) + '\n')

    @classmethod
    def execute_prepared(cls):
        self = cls.load_for_audit()
        if self.report.get('round3_status') != 'prepared_no_provider_calls':
            raise Stop('Only an unstarted prepared round 3 may execute')
        self.seq = max([int(p.name.split('_', 1)[0]) for p in self.logs.glob('*.meta.json')] or [0])
        self.verify_frozen()
        with (self.logs / 'ROUND3_STARTED.json').open('x') as f:
            f.write(json.dumps({'started_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'commitment': self.report['round3_commitment']}, indent=2) + '\n')
        self.report['round3_status'] = 'collecting_final_round'
        self.save()
        try:
            for probe in ('probe_1', 'probe_2'):
                for family in ('claude', 'codex'):
                    for mode in ('full', 'slice'):
                        packet = (self.logs / f'{probe}_{mode}.txt').read_text()
                        rec = self.worker(family, f'v3_{probe}_{family}_{mode}', AUDIT + '\n\n' + packet, stream=family == 'claude')
                        print(json.dumps({'call': rec['label'], 'rule_valid': rec['answer_rule_valid'],
                            'schema_word_valid': rec['schema_valid'], 'schema_retries': rec['schema_retry_count']}), flush=True)
        except Exception as exc:
            (self.logs / 'round3_exception.txt').write_text(traceback.format_exc())
            self.block(str(exc))
        finally:
            self.score_round3()
        print(json.dumps({'gate_passed': self.report['gate_passed'], 'checks': self.report['checks'],
            'families': self.report['probes']['families'], 'schema_retry_rates': self.report['schema_retry_rates']}), flush=True)
        return 0 if self.report['gate_passed'] else 1



if __name__ == "__main__":
    sys.dont_write_bytecode = True
    if sys.argv[1:] == ["--prepare-round3"]:
        Round3Runner.prepare()
        raise SystemExit(0)
    if sys.argv[1:] == ["--run-round3"]:
        raise SystemExit(Round3Runner.execute_prepared())
    if sys.argv[1:] == ['--prepare-recalibration']:
        RecalibrationRunner.prepare()
        raise SystemExit(0)
    if sys.argv[1:] == ['--run-recalibration']:
        raise SystemExit(RecalibrationRunner.execute_prepared())
    if sys.argv[1:]==['--complete-claude-json-negatives']:
        Runner.load_for_audit().complete_json_negatives()
        raise SystemExit(0)
    if sys.argv[1:]==['--audit-retained-evidence']:
        Runner.load_for_audit().audit_retained_evidence()
        raise SystemExit(0)
    if sys.argv[1:]==['--explicit-fallback']:
        runner=Runner.resume_fallback(); runner.is_fallback=True
    elif sys.argv[1:]:
        raise SystemExit('Only --explicit-fallback is supported')
    else: runner=Runner()
    raise SystemExit(runner.run())
