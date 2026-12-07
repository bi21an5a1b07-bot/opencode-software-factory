# Generate the global OpenCode files (agents, commands) and the repo policy config
# from src/factory.jsonc and the prompt parts. Imported by build.py.
import json, re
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
cfg=json.loads(strip_jsonc(open('src/factory.jsonc').read()))
# factory-builder-strong: the builder with the strong model (version 3.7), for /factory-escalate and
# /factory-resolve. A subagent call has no model parameter, so the strong model needs
# its own agent. Same rules and permissions as the builder.
import copy
_ag={}
for _k,_v in cfg['agents'].items():
    _ag[_k]=_v
    if _k=='builder':
        _b=copy.deepcopy(_v)
        _b['description']='STRONG model. The builder rules and permissions, for an escalation or a merge conflict. The user clicks to start it.'
        _b['model']='PROVIDER/gemini-4-carbon'
        _ag['builder-strong']=_b
cfg['agents']=_ag
part=lambda n: open('parts/'+n).read().rstrip('\n')
REN={'orchestrator':'factory-orchestrator','planner':'factory-planner','builder':'factory-builder','builder-strong':'factory-builder-strong','verifier':'factory-verifier','reviewer':'factory-reviewer','review-rules':'factory-review-rules','review-bugs':'factory-review-bugs','review-history':'factory-review-history','review-score':'factory-review-score'}
TOP=cfg['permissions']
# Policies that are shell or edit denies become agent rules at the END of each
# factory agent list, so the agents are safe in any repo (also where no repo config is).
POL=[]
for p in cfg['policies']:
    if p['action']=='tool.use' and p['effect']=='deny':
        kind,res=p['resource'].split(':',1)
        if kind in ('shell','edit'): POL.append({'action':kind,'resource':res,'effect':'deny'})
GATE={'orchestrator':'''Factory check, first action of every session: run factory-status --summary.
- Exit 1 (NOT A FACTORY REPO): you may only run /factory-init (factory-init --main
  or factory-init --check). For anything else reply with its message and stop.
- Exit 0: begin your first reply with one line:
  "factory-orchestrator | model <configured model from the summary> | <repo> on <branch of this folder>"
  Then run factory-status --models once. Show the user each FAIL or WARN line from it
  (a model that is missing or a family clash), or write "models: OK".
''',
 'default':'''Factory check, first action: run factory-status --summary. If it exits 1 (NOT A
FACTORY REPO), reply with its message and stop. Do nothing else in this repo.
''',
 'review':'''Read-only review agent. Work only from the full SHAs in the brief, with git diff, git
log, git show and git blame. You cannot edit, write or run other commands. Do not read
the working copy of the code under review: this folder can be on another branch.
''',
 'worker':'''Factory check. When you run as a subagent, the prompt names a worktree. Then do
these steps first: move this session to that worktree with the session move tool
(opencode_session_move); in a later call run pwd and make sure that it prints the
worktree path. If it does not, reply only "BLOCKED: the session is not in the
worktree" and stop. Never edit a file before this check passes.
Then run factory-status --summary. If it exits 1 (NOT A FACTORY REPO), reply with
its message and stop. Do nothing else in this repo.
'''}
def yv(v): return json.dumps(v)
def frontmatter(d):
    return '---\n'+''.join(f'{k}: {yv(v)}\n' for k,v in d.items())+'---\n'
def agents():
    out=[]
    for name,a in cfg['agents'].items():
        if name not in REN: continue
        perms=[dict(r) for r in TOP]+[dict(r) for r in a.get('permissions',[])]+POL
        for r in perms:
            if r['action']=='subagent' and r['resource'] in REN: r['resource']=REN[r['resource']]
        fm={'description':a['description'],'mode':a.get('mode','primary')}
        # Version 3.7: every factory agent has a model line. The shipped value is PROVIDER/<model name>;
        # factory_models.py allow replaces PROVIDER with the provider of your own list.
        if 'model' in a: fm['model']=a['model']
        if 'color' in a: fm['color']=a['color']
        fm['permissions']=perms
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
    keep={k:cfg[k] for k in ('$schema','model','instructions','share','experimental','policies') if k in cfg}
    keep['default_agent']='factory-orchestrator'
    keep['agents']={'title':cfg['agents']['title']}
    head=('// ~/factory-kit/opencode/factory-repo.jsonc: the per-repo part of the factory.\n'
          '// factory-init links it as .opencode/opencode.jsonc in each worktree of a factory repo\n'
          '// (ignored by .git/info/exclude, never committed). It holds only what must be\n'
          '// repo-scoped: hard policies (saved approvals cannot undo them), the factory rules\n'
          '// as instructions, and factory-orchestrator as the default agent in this repo only.\n'
          '// The agents, commands and skills are global (~/.config/opencode).\n'
          '// Models (version 3.7): the root "model" and the title agent hold PROVIDER/<model name>\n'
          '// until you run factory_models.py allow with your own list of model IDs (Part 0).\n'
          '// Each factory agent file has its own model line. Check them with `opencode models`\n'
          '// and `factory-status --models`. The review agents read\n'
          '// only: no edit, no write, no network, git diff, log, show and blame only.\n')
    return ('opencode/factory-repo.jsonc', head+json.dumps(keep,indent=2))
