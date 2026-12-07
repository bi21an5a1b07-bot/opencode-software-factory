#!/usr/bin/env python3
"""Tests of the pstack items (R1 to R14) and the review fix rule in the factory 3.5 build
(.kitout, from build.py). Run: python3 tests/pstack35.py"""
import glob, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLDTOOL = 'her' + 'dr'  # the name of the old terminal tool: it must not appear
KIT = os.environ.get('KIT_OUT') or os.path.join(ROOT, '.kitout')
SRC = ROOT
PSTACK = os.environ.get('PSTACK_DIR', '')  # optional: a local copy of the pstack sources, for the copied-text check
fails = []; n = 0
def check(name, cond, extra=''):
    global n; n += 1
    if not cond: fails.append(name); print('FAIL', name, extra)
    else: print('ok  ', name)
def rd(p): return open(p).read()
ws = lambda t: re.sub(r'\s+', ' ', t)
ag = lambda a: rd(f'{KIT}/opencode/agents/factory-{a}.md')
orch = ag('orchestrator'); bld = ag('builder'); bst = ag('builder-strong'); ver = ag('verifier'); pln = ag('planner')
def perms(a):
    l = [x for x in ag(a).split('\n') if x.startswith('permissions:')][0]
    return json.loads(l[len('permissions:'):])
def body(a): return ag(a).split('\n---\n', 1)[1]
std = rd(f'{KIT}/standards/coding-standards.md'); findings = rd(f'{KIT}/templates/findings.md')
notes = rd(f'{KIT}/templates/notes.md'); task = rd(f'{KIT}/templates/task-template.md')
retro = rd(f'{KIT}/opencode/commands/factory-retro.md'); rework = rd(f'{KIT}/opencode/commands/factory-rework.md')
repro = rd(f'{KIT}/opencode/commands/factory-repro.md')
setup = rd(f'{ROOT}/factory-setup.md')

# ---- review fix: no click (the user, Dec 6) -------------------------------------------------
i = orch.index('   g. Kept 0: go to step 10'); j = orch.index('10. Show the user the summary')
g = orch[i:j]
check('9g: a review fix needs no approval click', 'needs no approval' in g and '--approve-fix' in g)
check('9g: the fix task is not approved with factory-approve', 'not factory-approve' in g and 'approve it (step 4)' not in g)
check('9g: fix task has the Review-fix line and one AC per kept issue', 'Review-fix: round 1' in g and 'one AC for each kept issue' in g)
check('9g: no third round, one fix task, the user can stop', 'Never start a third round' in g and 'never\n      more than one fix task' in g and 'stop the fix' in g)
check('9g: no "fix now, or accept" question any more', 'fix now, or accept' not in g)
check('step 4 still asks the user to approve normal tasks', 'factory-approve T-n --code <code>' in orch and 'OpenCode asks the user. Their click is the approval' in ws(orch))
check('step 11 still asks (factory-ship ask rule)', 'OpenCode asks the user;' in orch)
ap = [r for r in perms('orchestrator') if 'factory-approve' in r['resource']]
check('orchestrator: factory-approve --code stays ask', any(r['resource'] == 'factory-approve * --code *' and r['effect'] == 'ask' for r in ap))
sh = [r for r in perms('orchestrator') if r['resource'].startswith('factory-ship')]
check('orchestrator: factory-ship stays ask', sh and sh[-1]['effect'] == 'ask')
check('builder-strong still needs a click (subagent ask rule)', any(r['action'] == 'subagent' and r['resource'] == 'factory-builder-strong' and r['effect'] == 'ask' for r in perms('orchestrator')))
rv = rd(f'{SRC}/src/factory-review')
check('factory-review has --approve-fix with the round, kept, SHA and one-task guards', all(x in rv for x in ['--approve-fix', 'kept no issue', 'moved since the review', 'One fix task only', 'No fix task and no third round', 'Review-fix: round 1']))
check('setup text: no approval click for a review fix, other clicks stay', 'no approval click of yours' in ws(setup) and 'every other task still does' in ws(setup) and 'merge conflict click' in ws(setup))
check('setup text no longer says "your approval click" for the fix', 'your approval click and the builder' not in ws(setup))

# ---- R1 Attention, R7 body, R6 log, R8 shape, R10 repro ------------------------------------
check('R1: step 10 has the Attention block with how sure', 'Attention' in orch and '"measured"' in orch and '"read in the code"' in orch and 'Attention: none' in orch)
check('R7: orchestrator writes the body file and ships with --body-file', '-mr.md' in orch and '--body-file .factory/review/<request>-mr.md' in orch)
check('R7: body headings named in order', all(h in orch for h in ['## Why', '## What changed', '## Scope', '## Blast Radius', '## Verification']) and '40 lines or fewer' in orch)
check('R6: decision log rule in the orchestrator', 'factory-log <request> <phase>' in orch and 'only appends' in orch)
check('R8: orchestrator asks for Shape and two shapes for a one-way door', '"Shape" section' in orch and 'two shapes' in orch and '/factory-spec' in orch)
check('R8: planner writes Shape and two shapes', 'Shape' in body('planner') and 'two shapes' in body('planner'))
check('R10: step 9e2 repro, labels, never drops an issue', 'e2. Repro' in orch and 'RUN: reproduced' in orch and 'RUN: not reproduced' in orch and 'NOT RUN' in orch and 'never drops' in orch.replace('\n      ', ' ') or 'A label never drops an issue' in orch.replace('\n      ', ' '))
check('R10: repro uses the verifier with factory-run repro', 'factory-run <request> <last\n      task> repro' in orch)
check('R10: repro mode edits nothing and records no verdict', 'REPRO MODE' in body('verifier') and 'record\nno verdict' in body('verifier') and 'Edit nothing' in body('verifier'))
check('R10: repro command text', repro.startswith('---') and 'Repro request for the review of task' in repro)
r = perms('orchestrator')
check('orchestrator may run factory-run * repro', any(x['resource'] == 'factory-run * repro' and x['effect'] == 'allow' for x in r))
for a in ['builder', 'builder-strong', 'verifier', 'planner', 'reviewer', 'review-rules', 'review-bugs', 'review-history', 'review-score']:
    p = perms(a); last = [x for x in p if x['action'] == 'shell' and re.search(r'factory-log', x['resource'])]
    check(f'{a}: factory-log denied (last match)', last and last[-1]['effect'] == 'deny')
check('orchestrator: factory-log allow after the deny', [x['resource'] for x in r if 'factory-log' in x['resource']] == ['*factory-log*', 'factory-log *'])
check('orchestrator edit allow list unchanged by R6 (log written by the script only)', not any('decisions' in x['resource'] for x in r))
check('6a: Last task line for the verifier', 'Last task: yes' in orch)

# ---- R2, R4, R9, R13 verifier ------------------------------------------------------------
vb = body('verifier')
check('R2: two wrong versions of the code', 'Two wrong versions' in vb and 'weak test' in vb)
check('R2: bug red run from the handoff, labeled not repeated', 'red run: from the handoff, not repeated' in ws(vb))
check('R4: blast radius step, only for Blast: yes, 5 levels', '4b. Blast radius' in vb and 'Blast: yes' in vb and '5 you reproduced it' in vb and '1 or 2' in vb)
check('R9: smoke on the last task, else Not verified', '5a. Smoke' in vb and '## Smoke' in vb and 'no run of the real artifact' in vb)
check('R13: verifier runs the pin and compares with Pin before', 'Pin before:' in vb and 'Pin of the task file' in vb)
check('verifier keeps its steps 0 to 7 and the verdict format', all(x in vb for x in ['0. git rev-parse HEAD', '6. Record the verdict', '7. Hand back', 'Verdict: APPROVE | CHANGES | BLOCKED', 'Methods run:']))
check('verifier shell rules unchanged (no new allow)', not any('smoke' in x['resource'] for x in perms('verifier')))

# ---- R12, R13, R14 builder ------------------------------------------------------------------
bb = body('builder')
check('R12: root cause line and premise line', 'Root cause:' in bb and 'Premise:' in bb and 'Fix the cause, not the symptom' in bb)
check('R12: rework asks for the root cause', 'root cause' in rework and 'Premise' in rework)
check('R13: builder records Pin before', 'Pin before:' in bb and 'Task type refactor' in bb)
check('R14: builder comment rule', 'Comments: write a comment only for a reason' in bb and 'Keep the comment style of the file' in bb)
check('R14: standards comment rule (quotable by the review agent)', 'Comments give a reason that the code cannot show' in std)
check('builder and strong builder have the same prompt', body('builder') == body('builder-strong'))
check('the four Karpathy-style rules are still in the builder', all(f'Rule {k}.' in bb for k in '1234'))
check('builder keeps the Question/Options escalation', 'Question:' in bb and 'Options:' in bb)
# ---- planner and template -----------------------------------------------------------------------
check('R13/R4: task template has Type, Blast, Review-fix, Pin', all(x in task for x in ['Type: feature | bug | refactor', 'Blast: yes | no', 'Review-fix: round 1', 'Pin (refactor only)']))
check('planner: Type, Blast, Pin, Review-fix', all(x in body('planner') for x in ['"Type: feature | bug | refactor"', '"Blast: yes | no"', 'Pin', 'Review-fix: round 1']))
# ---- R5, R9 -----------------------------------------------------------------------------------------
check('R5: retro lists rules that failed twice and a rule table', 'failed twice' in retro and 'Rule table' in retro and 'wish' in retro)
check('R5: findings template has the Rule table and the count of 2 after a fix', '# Rule table' in findings and '2 when it came back after a\nfix' in findings)
check('R9: notes template has the Smoke section', '## Smoke' in notes)
# ---- R3, R11 -----------------------------------------------------------------------------------------
check('R3: first reply runs factory-status --models', 'factory-status --models' in orch)
check('R3/R11: setup text has the check, the Pro and Flash rule and the model table', 'Gemini Pro and Gemini Flash are different families' in ws(setup) and '| Job | Which model |' in setup and 'factory-status --models' in setup)
check('R3: debug agents format marked not verified', 'Not verified: the key names of the model object' in ws(setup))
fs = rd(f'{SRC}/src/factory-status')
fmod = rd(f'{SRC}/src/factory_models.py')
check('R3: the model check (factory_models.py, 3.7) runs opencode models and never runs debug agents', '["opencode", "models"]' in fmod and 'debug' not in fmod and 'factory_models.py' in fs)
check('R3: --models is allowed by the existing factory-status* rule', any(x['resource'] == 'factory-status*' and x['effect'] == 'allow' for x in perms('orchestrator')))

# ---- R7 ship -----------------------------------------------------------------------------------------
ship = rd(f'{SRC}/src/factory-ship')
check('R7: factory-ship keeps exit 5, forge detection, glab then push options, gh path', all(x in ship for x in ['exit 5', 'github.com) FORGE=github', 'glab mr create', 'merge_request.create', 'gh pr create --base', 'git push', '--push=false']))
code = '\n'.join(l for l in ship.split('\n') if not l.lstrip().startswith('#'))
check('R7: no force, no token, no no-verify in the code of factory-ship', not re.search(r'git[^\n]*(--force|--no-verify)|GITHUB_TOKEN|GITLAB_TOKEN|GH_TOKEN', code))

# ---- cross checks --------------------------------------------------------------------------------------
files = [f for f in glob.glob(f'{KIT}/opencode/**/*', recursive=True) + glob.glob(f'{KIT}/bin/*') + glob.glob(f'{KIT}/standards/*') + glob.glob(f'{KIT}/templates/*') if os.path.isfile(f)]
bad = [f for f in files if re.search('[\u2013\u2014]', rd(f))]
check('kit output (not the vendored skills): no em or en dash', not bad, str(bad))
src_files = [f'{SRC}/{x}' for x in ['template.md', 'gen.py']] + [x for x in glob.glob(f'{SRC}/parts/*.md') if '/skill_' not in x] + glob.glob(f'{SRC}/src/factory-*') + [f'{SRC}/src/factory.jsonc']
bad = [f for f in src_files if re.search('[\u2013\u2014]', rd(f))]
check('kit sources: no em or en dash', not bad, str(bad))
newtxt = '\n'.join(rd(f) for f in [f'{SRC}/src/factory-log', f'{SRC}/parts/cmd_repro.md', f'{SRC}/parts/partD.md'])
check('new text: no Anthropic or Claude Code as a dependency', not re.search(r'Anthropic|Claude Code|CLAUDE\.md', newtxt))
check('no old terminal tool name in the agent prompts and the setup file', OLDTOOL not in (orch + bld + ver + pln + setup).lower())
check('no git worktree add in kit scripts', not any('git worktree add' in rd(f) for f in glob.glob(f'{KIT}/bin/*')))
check('credit comments for pstack in the changed prompts', all('pstack' in rd(f'{SRC}/parts/{p}') for p in ['orchestrator.md', 'planner.md', 'builder.md', 'verifier.md']) and 'pstack' in rd(f'{SRC}/src/factory-log'))
check('no pstack license file needed: no skills/LICENSE-pstack.txt, no copied text', not os.path.exists(f'{KIT}/skills/LICENSE-pstack.txt'))
# no copied text: no 8-word run of the new factory prompts appears in the pstack sources
if os.path.isdir(PSTACK):
    def words(t): return re.findall(r"[a-z0-9']+", t.lower())
    ps = []
    for f in glob.glob(f'{PSTACK}/**/*.md', recursive=True): ps += words(rd(f)) + ['|']
    grams = set(tuple(ps[k:k + 8]) for k in range(len(ps) - 8))
    mine = {}
    for name in ['orchestrator.md', 'planner.md', 'builder.md', 'verifier.md', 'standards.md', 'cmd_retro.md', 'cmd_repro.md', 'findings.md', 'notes.md', 'cmd_rework.md', 'partD.md']:
        w = words(re.sub(r'<!--.*?-->', '', rd(f'{SRC}/parts/{name}'), flags=re.S))
        hits = [' '.join(w[k:k + 8]) for k in range(len(w) - 8) if tuple(w[k:k + 8]) in grams]
        mine[name] = hits
    # the builder rules and old prompts share phrases with older skills; only list hits (none expected)
    check('no 8-word run copied from the pstack sources', not any(mine.values()), str({k: v[:2] for k, v in mine.items() if v}))
else:
    print('skip pstack copy check (clone not on this box)')
print(f'\n{n - len(fails)}/{n} passed'); sys.exit(1 if fails else 0)
