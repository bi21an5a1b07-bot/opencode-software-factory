# Generate the global OpenCode files (agents, commands) and the repo policy config
# from opencode/factory.jsonc (or src/factory.jsonc) and the prompt parts.
# Version 4.6 combined release: compact JSON permissions, GATE_FAST_TAIL (without GMQ-4),
# STASH_TAIL, CALLERS_TAIL, and VERIFIER_COMMIT_TAIL.
import json, re, copy, os

def strip_jsonc(t):
    out=[];i=0;n=len(t);ins=False
    while i<n:
        c=t[i]
        if ins:
            out.append(c)
            if c=='\\': out.append(t[i+1]); i+=2; continue
            if c=='"': ins=False
            i+=1; continue
        if c=='"': ins=True; out.append(c); i+=1; continue
        if t.startswith('//',i):
            while i<n and t[i]!='\n': i+=1
            continue
        out.append(c); i+=1
    s=''.join(out)
    return re.sub(r',(\s*[}\]])',r'\1',s)

_cfg_path = 'src/factory.jsonc' if os.path.exists('src/factory.jsonc') else 'opencode/factory.jsonc'
cfg=json.loads(strip_jsonc(open(_cfg_path).read()))

# factory-builder-strong: the builder with the strong model (version 3.7), for /factory-escalate and
# /factory-resolve. Same rules and permissions as the builder.
_ag={}
for _k,_v in cfg['agents'].items():
    _ag[_k]=_v
    if _k=='builder':
        _b=copy.deepcopy(_v)
        _b['description']='STRONG model. The builder rules and permissions, for an escalation or a merge conflict. The user clicks to start it.'
        _b['model']='PROVIDER/UNCONFIGURED'
        _ag['builder-strong']=_b
cfg['agents']=_ag

def part(n):
    p = os.path.join('parts', n)
    if not os.path.isfile(p):
        raise FileNotFoundError(f"parts/{n} is not present in this release repository tree")
    with open(p, encoding='utf-8') as f:
        return f.read().rstrip('\n')
REN={'orchestrator':'factory-orchestrator','planner':'factory-planner','builder':'factory-builder','builder-strong':'factory-builder-strong','verifier':'factory-verifier','reviewer':'factory-reviewer','review-rules':'factory-review-rules','review-bugs':'factory-review-bugs','review-history':'factory-review-history','review-score':'factory-review-score'}
TOP=cfg['permissions']
# Repo-level hard policies enforced via factory-repo.jsonc without duplicating into agent frontmatter
# (keeps factory-builder.md well below the 65,536-byte limit).
_REPO_ONLY_POLICIES = (
    'shell:*checks.txt*',
    'shell:*FACTORY_MODELS_CMD*',
    'shell:*_FACTORY_PATH_APPLIED*',
    'shell:*FACTORY_HOOK*',
    'shell:*FACTORY_STATE_FILE*',
    'shell:*FACTORY_GATE_PENDING*',
    'shell:rg *--no-ignore*',
    'shell:rg *--unrestricted*',
    'edit:*.semgrep.yml',
    'edit:*.semgrep.yaml',
    'edit:*.semgrep/*',
    'edit:.pi/*',
    'edit:*.pi/*',
    'edit:.factory/workflows.json',
    'edit:*.factory/workflows.json',
    'shell:*workflows.json*',
    'edit:.factory/workflows.cksum',
    'edit:*.factory/workflows.cksum',
    'shell:*workflows.cksum*',
    'edit:.factory/security.txt',
    'edit:*.factory/security.txt',
    'shell:*security.txt*',
)
# Shared deny rules enforced by the repository policies. Pi retains the full ordered lists.
_SHARED_REPO_POLICIES = (
    'edit:*.env',
    'edit:*.env.*',
    'edit:*.factory/approved/*',
    'edit:*.factory/backup/*',
    'edit:*.factory/bombadil.txt',
    'edit:.factory/hygiene.py',
    'edit:*.factory/checks.txt',
    'edit:*.factory/hygiene.py',
    'edit:*.factory/claims/*',
    'edit:*.factory/layout',
    'edit:*.factory/load.txt',
    'edit:*.factory/locks/*',
    'edit:*.factory/protected-paths.txt',
    'edit:*.factory/requests/*',
    'edit:*.factory/verify/*',
    'edit:*.opencode/*',
    'edit:*/.git/*',
    'edit:*factory-kit/*',
    'edit:.git/*',
    'shell:* .env',
    'shell:* .env *',
    'shell:* .env.*',
    'shell:* aws *',
    'shell:* az *',
    'shell:* flux *',
    'shell:*".env*',
    'shell:*"aws *',
    'shell:*"az *',
    'shell:*"flux *',
    "shell:*'.env*",
    "shell:*'aws *",
    "shell:*'az *",
    "shell:*'flux *",
    'shell:*--approve-hygiene*',
    'shell:*--push*',
    'shell:*.buildkite/*',
    'shell:*.circleci/*',
    'shell:*.cirrus.yml*',
    'shell:*.drone.yml*',
    'shell:*.factory/verify*',
    'shell:*.github/actions/*',
    'shell:*.github/workflows/*',
    'shell:*.gitlab-ci.yaml*',
    'shell:*.gitlab-ci.yml*',
    'shell:*.gitlab/*',
    'shell:*.travis.yml*',
    'shell:*.woodpecker*',
    'shell:*/.env',
    'shell:*/.env *',
    'shell:*/.env.*',
    'shell:*/aws *',
    'shell:*/az *',
    'shell:*/curl *',
    'shell:*/flux *',
    'shell:*/gh *',
    'shell:*/wget *',
    'shell:*FACTORY_GATE_FULL_BY_USER*',
    'shell:*FACTORY_HOME*',
    'shell:*FACTORY_KIT*',
    'shell:*FACTORY_OPENCODE_DB*',
    'shell:*FACTORY_PROOF*',
    'shell:*FACTORY_RULES_FILE*',
    'shell:*FACTORY_VERIFY=*',
    'shell:*Jenkinsfile*',
    'shell:*argocd *',
    'shell:*azure-pipelines*.y*ml*',
    'shell:*bitbucket-pipelines.yml*',
    'shell:*buildah push*',
    'shell:*cargo publish*',
    'shell:*crane *',
    'shell:*docker compose push*',
    'shell:*docker context*',
    'shell:*docker image push*',
    'shell:*docker login*',
    'shell:*docker manifest push*',
    'shell:*docker push*',
    'shell:*doctl *',
    'shell:*factory-eval*',
    'shell:*factory-init*--remove*',
    'shell:*factory-parallel *_hold*',
    'shell:*factory-parallel *claim*',
    'shell:*factory-parallel *migrate*',
    'shell:*factory-parallel *unclaim*',
    'shell:*factory-parallel *undo*',
    'shell:*factory-review *--seen*',
    'shell:*factory-run *--accept-file*',
    'shell:*factory-run *--allow-size*',
    'shell:*factory-run *--unclaim*',
    'shell:*factory-state commit*',
    'shell:*factory-state key*',
    'shell:*factory-state record*',
    'shell:*factory-uninstall*',
    'shell:*factory_lock*',
    'shell:*gcloud *',
    'shell:*git --git-dir*',
    'shell:*git --work-tree*',
    'shell:*git -C *',
    'shell:*git -C * worktree*',
    'shell:*git add --force*',
    'shell:*git add -f*',
    'shell:*git add*.factory*',
    'shell:*git add*.opencode*',
    'shell:*git clean*',
    'shell:*git commit* -n',
    'shell:*git commit* -n *',
    'shell:*git commit*--no-verify*',
    'shell:*git config*alias*',
    'shell:*git push* +*',
    'shell:*git push* -f*',
    'shell:*git push*--delete*',
    'shell:*git push*--force*',
    'shell:*git push*--force-with-lease*',
    'shell:*git push*--mirror*',
    'shell:*git push*--no-verify*',
    'shell:*git*worktree*',
    'shell:*glab *',
    'shell:*gradle*--publishImage*',
    'shell:*gradle*deploy*',
    'shell:*gradle*jib*',
    'shell:*gradle*publish*',
    'shell:*gsutil *',
    'shell:*helm *--validate*',
    'shell:*hygiene.py*',
    'shell:*helm delete*',
    'shell:*helm diff*',
    'shell:*helm get *',
    'shell:*helm history*',
    'shell:*helm install*',
    'shell:*helm list*',
    'shell:*helm plugin*',
    'shell:*helm push*',
    'shell:*helm registry*',
    'shell:*helm rollback*',
    'shell:*helm status*',
    'shell:*helm test*',
    'shell:*helm uninstall*',
    'shell:*helm upgrade*',
    'shell:*ibmcloud *',
    'shell:*info/exclude*',
    'shell:*k9s*',
    'shell:*kubectl *',
    'shell:*mvn*deploy*',
    'shell:*mvn*jib:build*',
    'shell:*mvn*release:*',
    'shell:*npm publish*',
    'shell:*oras *',
    'shell:*pnpm publish*',
    'shell:*podman push*',
    'shell:*poetry publish*',
    'shell:*protected-paths*',
    'shell:*refs/notes*',
    'shell:*rm --recursive*',
    'shell:*rm -R -f*',
    'shell:*rm -Rf*',
    'shell:*rm -f -r*',
    'shell:*rm -fR*',
    'shell:*rm -fr*',
    'shell:*rm -r -f*',
    'shell:*rm -rf*',
    'shell:*skopeo *',
    'shell:*twine upload*',
    'shell:*uv publish*',
    'shell:*wt * -y*',
    'shell:*wt *--yes*',
    'shell:*wt *config*',
    'shell:*wt *hook*',
    'shell:*wt *merge*',
    'shell:*wt *remove* -D*',
    'shell:*wt *remove* -f*',
    'shell:*wt *remove*--force*',
    'shell:*wt *remove*--reap*',
    'shell:*wt *step*',
    'shell:*wt *switch* -x*',
    'shell:*wt *switch*--clobber*',
    'shell:*wt *switch*--execute*',
    'shell:*wt *switch*--path*',
    'shell:*wt *switch*--prs*',
    'shell:*wt *switch*mr:*',
    'shell:*wt *switch*pr:*',
    'shell:*wt -y*',
    'shell:*yarn npm publish*',
    'shell:*yarn publish*',
    'shell:.env',
    'shell:.env *',
    'shell:.env.*',
    'shell:aws *',
    'shell:az *',
    'shell:curl *',
    'shell:flux *',
    'shell:gh *',
    'shell:git checkout*',
    'shell:git fetch*',
    'shell:git merge *',
    'shell:git pull*',
    'shell:git push',
    'shell:git push *',
    'shell:git rebase*',
    'shell:git remote*',
    'shell:git reset*',
    'shell:git stash*',
    'shell:git switch*',
    'shell:git worktree',
    'shell:git worktree *',
    'shell:oci *',
    'shell:osascript *',
    'shell:sudo *',
    'shell:wget *',
)
_active_hard = {p['resource'] for p in cfg['policies'] if p['action']=='tool.use' and p['effect']=='deny'}
_missing_shared = set(_SHARED_REPO_POLICIES) - _active_hard
if _missing_shared:
    raise ValueError('Shared repository policies are missing: %s' % ', '.join(sorted(_missing_shared)))
_REPO_ONLY_CHAIN_PREFIXES = ('shell:*factory-gate*', 'shell:*factory-checks*', 'shell:*factory-integrity*')

POL=[]
for p in cfg['policies']:
    if p['action']=='tool.use' and p['effect']=='deny':
        rfull = p['resource']
        if rfull in _REPO_ONLY_POLICIES or any(rfull.startswith(px) for px in _REPO_ONLY_CHAIN_PREFIXES):
            continue
        kind,res=rfull.split(':',1)
        if kind in ('shell','edit'): POL.append({'action':kind,'resource':res,'effect':'deny'})
_REPO_ONLY_POLICIES = tuple(dict.fromkeys(_REPO_ONLY_POLICIES + _SHARED_REPO_POLICIES))
EDIT_PROTECTED_REPO=[r for r in cfg.get('edit_protected_repo',[])]
EDIT_PROTECTED_CONTROL_PLANE=[r for r in cfg.get('edit_protected_control_plane',[])]
FACTORY_AGENT_DENIES=[dict(r) for r in cfg.get('factory_agent_denies',[])]
GATE_FULL_DENIES=[dict(r) for r in cfg.get('gate_full_denies',[])]

# Version 4.6: builder rules keeping builders on factory-gate fast (without GMQ-4 literal allows;
# includes standalone exec factory-gate fast). Ordered after *factory-gate* deny.
GATE_FAST_TAIL=[
    ('*factory-gate*','deny'),
    ('factory-gate fast','allow'),
    ('~/factory-kit/bin/factory-gate fast','allow'),
    ('$HOME/factory-kit/bin/factory-gate fast','allow'),
    ('FACTORY_MUTATION=1 factory-gate fast','allow'),
    ('factory-standalone exec factory-gate fast','allow'),
    ('~/factory-kit/bin/factory-standalone exec factory-gate fast','allow'),
    ('$HOME/factory-kit/bin/factory-standalone exec factory-gate fast','allow'),
]

SHELL_META_CHARS = ('>', '<', ';', '&', '|', '#', '$', '`', '\\')
SHELL_CTRL_SEQS = ('\\n', '\n', '\\t', '\t', '\\r', '\r')
GIT_OVERRIDE_FLAGS = (' -C*', '--git-dir*', '--work-tree*', ' -c *', ' -c')


def command_tail(cmd, *, allow_bare=False, block_git_flags=True, extra_denies=()):
    """Build canonical allow + shell-metacharacter/git-flag deny rules for a factory-* command."""
    rules = []
    prefixes = ('', '~/factory-kit/bin/', '$HOME/factory-kit/bin/')
    for pref in prefixes:
        if allow_bare:
            rules.append((f'{pref}{cmd}', 'allow'))
        rules.append((f'{pref}{cmd} *', 'allow'))
    for ch in SHELL_META_CHARS:
        rules.append((f'*{cmd}*{ch}*', 'deny'))
    for seq in SHELL_CTRL_SEQS:
        rules.append((f'*{cmd}*{seq}*', 'deny'))
    if block_git_flags:
        for flag in GIT_OVERRIDE_FLAGS:
            rules.append((f'*{cmd}*{flag}', 'deny'))
    for pat in extra_denies:
        rules.append((f'*{cmd}*{pat}', 'deny'))
    return rules


# Version 4.6: builder factory-stash rules (allows, then trailing denies for shell signs and git flags).
STASH_TAIL = command_tail('factory-stash', allow_bare=True, block_git_flags=True)

# Version 4.6: verifier factory-callers rules go after factory_agent_denies *factory-callers*.
CALLERS_TAIL = command_tail('factory-callers', allow_bare=False, block_git_flags=True)

# Version 4.6: verifier factory-verifier-commit rules go after factory_agent_denies *factory-verifier-commit*.
VERIFIER_COMMIT_TAIL = command_tail('factory-verifier-commit', allow_bare=False, block_git_flags=True)

# Version 4.7: verifier factory-workflows rules (final-task deterministic workflow verification).
WORKFLOWS_TAIL = command_tail(
    'factory-workflows',
    allow_bare=False,
    block_git_flags=True,
    extra_denies=('--file*', '--repo*'),
)

def yv(v): return json.dumps(v,separators=(',',':')) if isinstance(v,list) else json.dumps(v)
def frontmatter(d):
    return '---\n'+''.join(f'{k}: {yv(v)}\n' for k,v in d.items())+'---\n'

def full_agent_frontmatter(name):
    a=cfg['agents'][name]
    bld = name in ('builder','builder-strong')
    _ep_repo=[{'action':'edit','resource':r,'effect':'ask' if bld else 'deny'} for r in EDIT_PROTECTED_REPO]
    _ep_cp=[{'action':'edit','resource':r,'effect':'deny'} for r in EDIT_PROTECTED_CONTROL_PLANE]
    _fd=[dict(r) for r in FACTORY_AGENT_DENIES]
    _gf=[] if name=='verifier' else [dict(r) for r in GATE_FULL_DENIES]
    perms=[dict(r) for r in TOP]+[dict(r) for r in a.get('permissions',[])]+POL+_ep_repo+_ep_cp+_gf+_fd
    _seen=set(); _o=[]
    for r in reversed(perms):
        k=(r['action'],r['resource'])
        if k not in _seen: _seen.add(k); _o.append(r)
    perms=_o[::-1]
    if bld:
        _st=[r for r in perms if r.get('action')=='shell' and (r.get('resource'),r.get('effect')) in STASH_TAIL]
        _st.sort(key=lambda r: STASH_TAIL.index((r['resource'],r['effect'])))
        perms=[r for r in perms if not any(r is x for x in _st)]+_st
        _gt=[r for r in perms if r.get('action')=='shell' and (r.get('resource'),r.get('effect')) in GATE_FAST_TAIL]
        _gt.sort(key=lambda r: GATE_FAST_TAIL.index((r['resource'],r['effect'])))
        perms=[r for r in perms if not any(r is x for x in _gt)]+_gt
    if name=='verifier':
        _ct=[r for r in perms if r.get('action')=='shell' and (r.get('resource'),r.get('effect')) in CALLERS_TAIL]
        _ct.sort(key=lambda r: CALLERS_TAIL.index((r['resource'],r['effect'])))
        perms=[r for r in perms if not any(r is x for x in _ct)]+_ct
        _vt=[r for r in perms if r.get('action')=='shell' and (r.get('resource'),r.get('effect')) in VERIFIER_COMMIT_TAIL]
        _vt.sort(key=lambda r: VERIFIER_COMMIT_TAIL.index((r['resource'],r['effect'])))
        perms=[r for r in perms if not any(r is x for x in _vt)]+_vt
        _wt=[r for r in perms if r.get('action')=='shell' and (r.get('resource'),r.get('effect')) in WORKFLOWS_TAIL]
        _wt.sort(key=lambda r: WORKFLOWS_TAIL.index((r['resource'],r['effect'])))
        perms=[r for r in perms if not any(r is x for x in _wt)]+_wt
    for r in perms:
        if r['action']=='subagent' and r['resource'] in REN: r['resource']=REN[r['resource']]
    fm={'description':a['description'],'mode':a.get('mode','primary')}
    if 'model' in a: fm['model']=a['model']
    if 'color' in a: fm['color']=a['color']
    fm['permissions']=perms
    return fm

def agent_frontmatter(name):
    fm=full_agent_frontmatter(name)
    shared=set(_SHARED_REPO_POLICIES)
    fm['permissions']=[r for r in fm['permissions']
                       if not (r['effect']=='deny' and r['action']+':'+r['resource'] in shared)]
    return fm

def permission_merge_data(data):
    data=copy.deepcopy(data)
    tail=int(data.get('tail',0))
    tails={}
    for name,ren in REN.items():
        perms=full_agent_frontmatter(name)['permissions']
        cut=max(0,len(perms)-tail) if tail>0 else len(perms)
        shared=set(_SHARED_REPO_POLICIES)
        tails[ren+'.md']=sum(1 for r in perms[cut:]
                            if not (r['effect']=='deny' and r['action']+':'+r['resource'] in shared))
    data['opencode_agent_tails']=tails
    data['moved_to_repo_policies']=[[x.split(':',1)[0],x.split(':',1)[1],'deny'] for x in _SHARED_REPO_POLICIES]
    return data

def agents():
    out=[]
    for name,a in cfg['agents'].items():
        if name not in REN: continue
        fm=agent_frontmatter(name)
        prompt=part(re.search(r'prompts/(\w+)\.md',a['system']).group(1)+'.md')
        body=GATE['orchestrator' if name=='orchestrator' else ('review' if name.startswith('review-') else ('worker' if name in ('builder','builder-strong','verifier','reviewer') else 'default'))]+'\n'+prompt
        out.append((f'opencode/agents/{REN[name]}.md', frontmatter(fm)+body))
    return out

def commands():
    out=[]
    for name,c in cfg['commands'].items():
        fm={'description':c['description'],'agent':REN[c['agent']]}
        if 'model' in c: fm['model']=c['model']
        body=part('cmd_'+re.search(r'commands/(\w+)\.md',c['template']).group(1)+'.md')
        cname='factory' if name=='factory' else 'factory-'+name
        out.append((f'opencode/commands/{cname}.md', frontmatter(fm)+body))
    for cname,fm,pn in [('factory-init',{'description':'Turn on the software factory in this repo (run in the main or master worktree). /factory-init --check only checks.','agent':'factory-orchestrator'},'cmd_init.md'),
                        ('factory-status',{'description':'Show the active factory agent, its model, the repo state and the request table.','agent':'factory-orchestrator'},'cmd_status.md')]:
        out.append((f'opencode/commands/{cname}.md', frontmatter(fm)+part(pn)))
    return out

def repo_config():
    keep={k:cfg[k] for k in ('$schema','model','instructions','share','compaction','experimental','mcp','policies') if k in cfg}
    keep['default_agent']='factory-orchestrator'
    keep['agents']={k:cfg['agents'][k] for k in ('plan','build','title','compaction') if k in cfg['agents']}
    for _k in ('plan','build'):
        if _k in keep['agents'] and 'permissions' in keep['agents'][_k]:
            keep['agents'][_k]=dict(keep['agents'][_k], permissions=list(keep['agents'][_k]['permissions'])+[dict(r) for r in GATE_FULL_DENIES])
    head=('// ~/factory-kit/opencode/factory-repo.jsonc: the per-repo part of the factory.\n'
          '// factory-init links it as .opencode/opencode.jsonc in each worktree of a factory repo\n'
          '// (ignored by .git/info/exclude, never committed). It holds only what must be\n'
          '// repo-scoped: hard policies (saved approvals cannot undo them), the factory rules\n'
          '// as instructions, and factory-orchestrator as the default agent in this repo only.\n'
          '// The agents, commands and skills are global (~/.config/opencode).\n'
          '// Version 4.6: compaction (auto, keep 64,000 tokens, buffer 65%, not in the background),\n'
          '// the compaction model, and the plan agent may edit business-rules/ (only that).\n'
          '// Models (version 3.7): the root "model", title and compaction hold PROVIDER/<model name>\n'
          '// until you run factory_models.py allow with your own list of model IDs.\n'
          '// Each factory agent file has its own model line. Check them with opencode models\n'
          '// and factory-status --models. The review agents are read-only.\n')
    return ('opencode/factory-repo.jsonc', head+json.dumps(keep,indent=2)+'\n')


def write_pi_policy(out_path='pi/policy-template.json'):
    import gen_pi
    return gen_pi.write_policy_template(cfg, full_agent_frontmatter, REN, out_path)


if __name__ == '__main__':
    import sys
    _, rc_text = repo_config()
    with open('opencode/factory-repo.jsonc.tmpl', 'w', encoding='utf-8') as f:
        f.write(rc_text)
    p = write_pi_policy('pi/policy-template.json')
    for _name, _ren in REN.items():
        _path = 'opencode/agents-src/' + _ren + '.md'
        with open(_path, encoding='utf-8') as _f:
            _old = _f.read()
        _parts = _old.split('---\n', 2)
        if len(_parts) != 3 or _parts[0] != '':
            raise ValueError('Invalid agent frontmatter: ' + _path)
        with open(_path, 'w', encoding='utf-8') as _f:
            _f.write(frontmatter(agent_frontmatter(_name)) + _parts[2])
    with open('opencode/permission-merge.json', encoding='utf-8') as _f:
        _merge = json.load(_f)
    with open('opencode/permission-merge.json', 'w', encoding='utf-8') as _f:
        _f.write(json.dumps(permission_merge_data(_merge), separators=(',', ':')) + '\n')
    print(f'Wrote opencode/factory-repo.jsonc.tmpl and {p}')
