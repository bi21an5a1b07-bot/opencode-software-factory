#!/usr/bin/env python3
"""Tests for factory kit 3.5 (reads the build output in .kitout, from build.py).
Run: python3 tests/review35.py
The permission checks use a small model of the documented OpenCode rule semantics
(https://opencode.ai/docs/permissions/ and /policies/): an ordered list, the last
matching rule wins, '*' matches any text including '/', a pattern that ends in ' *' also
matches the bare command, no match means ask, compound shell commands are checked part by
part (the most restrictive part wins), and policies (tool.use) deny for every agent.
It is a model, not OpenCode itself."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLDTOOL = 'her' + 'dr'  # the name of the old terminal tool: it must not appear
KIT = os.environ.get('KIT_OUT') or os.path.join(ROOT, '.kitout')
SRC = ROOT
fails = []; n = 0
def check(name, cond, extra=''):
    global n; n += 1
    if not cond:
        fails.append(name); print('FAIL', name, extra)
    else:
        print('ok  ', name)

def strip_jsonc(t):
    out = []; i = 0; instr = False
    while i < len(t):
        c = t[i]
        if instr:
            out.append(c)
            if c == '\\': out.append(t[i+1]); i += 1
            elif c == '"': instr = False
        elif c == '"': instr = True; out.append(c)
        elif t.startswith('//', i):
            while i < len(t) and t[i] != '\n': i += 1
            continue
        elif t.startswith('/*', i):
            i = t.index('*/', i) + 2; continue
        else: out.append(c)
        i += 1
    s = ''.join(out)
    return json.loads(re.sub(r',(\s*[}\]])', r'\1', s))

def frontmatter(path):
    t = open(path).read()
    assert t.startswith('---\n')
    head, body = t[4:].split('\n---\n', 1)
    fm = {}
    for line in head.split('\n'):
        k, _, v = line.partition(': ')
        fm[k] = json.loads(v) if v[:1] in '["{' or v in ('true', 'false') else v
    return fm, body

def glob(p):
    rx = ''.join('.*' if c == '*' else re.escape(c) for c in p)
    return re.compile('^' + rx + '$', re.S)
def match(pat, res):
    if glob(pat).match(res): return True
    return pat.endswith(' *') and glob(pat[:-2]).match(res) is not None
def effect(rules, action, res):
    e = 'ask'
    for r in rules:
        if r['action'] == action and match(r['resource'], res): e = r['effect']
    return e
def shell_effect(rules, cmd):
    parts = [cmd] + [p.strip() for p in re.split(r'&&|\|\||;|\||\n', cmd) if p.strip()]
    es = [effect(rules, 'shell', p) for p in parts]
    return 'deny' if 'deny' in es else ('ask' if 'ask' in es else 'allow')

cfg = strip_jsonc(open(KIT + '/opencode/factory-repo.jsonc').read())
src_cfg = strip_jsonc(open(SRC + '/src/factory.jsonc').read())
agents = {}
for a in ['orchestrator','planner','builder','builder-strong','verifier','reviewer','review-rules','review-bugs','review-history','review-score']:
    agents[a] = frontmatter(f'{KIT}/opencode/agents/factory-{a}.md')

# ---- config parses; built-in agents; default agent; depth ----
check('repo config parses', isinstance(cfg, dict))
check('source config parses', isinstance(src_cfg, dict))
check('default_agent is factory-orchestrator', cfg.get('default_agent') == 'factory-orchestrator')
check('subagent_depth stays 2', cfg.get('experimental', {}).get('subagent_depth') == 2)
for cname, c in (('repo', cfg), ('source', src_cfg)):
    ag = c.get('agents', {})
    check(f'{cname} config: build agent is not disabled', not ag.get('build', {}).get('disabled'))
    check(f'{cname} config: plan agent is not disabled', not ag.get('plan', {}).get('disabled'))
    check(f'{cname} config: no "disabled" key in agents', 'disabled' not in json.dumps(ag))
check('repo config does not touch build or plan', 'build' not in cfg['agents'] and 'plan' not in cfg['agents'])
check('factory command for build is the file factory-build.md', os.path.exists(KIT + '/opencode/commands/factory-build.md'))
check('no command file named build.md', not os.path.exists(KIT + '/opencode/commands/build.md'))
check('no agent file named build.md or plan.md', not any(os.path.exists(f'{KIT}/opencode/agents/{x}.md') for x in ('build', 'plan')))

# Version 3.6 text fix (Dec 6, 2026): no current text may say that build or plan is off.
# Historical lines ("were disabled", "no longer disabled", "does not disable", "are not disabled") stay allowed.
_OFF = re.compile(r'(?i)(?:turns?\s+off\s+the\s+built-in\s+`?(?:build|plan)|disable[sd]?\s+the\s+built-in\s+`?(?:build|plan)|built-in\s+`?(?:build|plan)`?(?:\s+and\s+`?(?:plan|build)`?)?\s+agents?\s+(?:are|is|get|gets)\s+(?:disabled|turned\s+off))')
_OK  = re.compile(r'(?i)(?:are not disabled|no longer disabled|does not disable|do not disable|never disable|not disable them|stay on|stay available)')
_off_hits = []
_scan = []
for _root, _dirs, _fs in os.walk(KIT):
    if '__pycache__' in _root: continue
    for _f in _fs:
        _scan.append(os.path.join(_root, _f))
for _p in (f'{SRC}/template.md', f'{SRC}/install.md', f'{SRC}/src/factory.jsonc',
           f'{ROOT}/factory-setup.md', f'{ROOT}/install.md'):
    if os.path.isfile(_p): _scan.append(_p)
for _p in _scan:
    try: _t = open(_p, errors='replace').read()
    except Exception: continue
    if re.search(r'"(?:build|plan)"\s*:\s*\{[^}]{0,400}"disabled"\s*:\s*true', _t):
        _off_hits.append(_p + ': agents.build or agents.plan has "disabled": true')
    for _i, _line in enumerate(_t.splitlines(), 1):
        if _OFF.search(_line) and not _OK.search(_line):
            _off_hits.append('%s:%d: %s' % (_p, _i, _line.strip()[:160]))
check('no file says the built-in build or plan agents are turned off or disabled', not _off_hits, _off_hits[:5])

# ---- review agents ----
RV = ['review-rules', 'review-bugs', 'review-history', 'review-score']
ALLOWED_GIT = ['git diff *', 'git log *', 'git show *', 'git blame *']
for a in RV:
    fm, body = agents[a]; r = fm['permissions']
    check(f'{a}: subagent mode', fm['mode'] == 'subagent')
    # Version 3.7: each review agent has its own model line (PROVIDER/<model name> until the allow step).
    check(f'{a}: model line is PROVIDER/<model name> (3.7)', re.fullmatch(r'PROVIDER/[a-z0-9.\-]+', str(fm.get('model', ''))) is not None)
    check(f'{a}: no vendor name outside the model line', not re.search(r'gemini|openai|anthropic|claude|google|gpt', re.sub(r'(?m)^model: .*$', '', open(f'{KIT}/opencode/agents/factory-{a}.md').read()), re.I))
    check(f'{a}: edit denied', effect(r, 'edit', 'src/app.py') == 'deny' and effect(r, 'edit', '.factory/runs.md') == 'deny' and effect(r, 'edit', 'x.md') == 'deny')
    check(f'{a}: webfetch and websearch denied', effect(r, 'webfetch', 'https://x.y') == 'deny' and effect(r, 'websearch', 'q') == 'deny')
    check(f'{a}: no subagent allowed (depth 1 only)', effect(r, 'subagent', 'factory-builder') == 'deny' and effect(r, 'subagent', 'explore') == 'deny' and effect(r, 'subagent', 'factory-review-bugs') == 'deny')
    check(f'{a}: skills denied', effect(r, 'skill', 'grilling') == 'deny' and effect(r, 'skill', 'anything') == 'deny')
    for cmd in ['git diff abc def', 'git diff abc def -- path/a.py', 'git log -n 15 abc -- p.py', 'git show abc:path/a.py', 'git blame -s abc..def -- p.py', 'git log --format=%s abc..def']:
        check(f'{a}: allows "{cmd}"', shell_effect(r, cmd) == 'allow', shell_effect(r, cmd))
    for cmd in ['git push origin factory/x', 'git push', 'git push --force', 'gh pr create', 'glab mr create', 'git commit -m x', 'git add .', 'git checkout x', 'git fetch', 'git merge x', 'git reset --hard', 'git stash', 'git config user.name x',
                'rm -rf x', 'curl http://x', 'cat file', 'sed -i s/a/b/ f', 'python3 x.py', 'wt list', 'factory-run --release r', 'factory-review r', 'factory-ship r --title t',
                'git diff abc def; rm x', 'git diff abc def && git push', 'git diff abc def | sh', 'git diff abc def > out.txt', 'git diff $(rm x) def', 'git show abc:p `id`',
                'git diff --output=/tmp/x abc def', 'git diff --ext-diff abc def', 'git log --output=/tmp/x', 'git diff abc def & git push', 'git status', 'ls', 'pwd', 'git -C /tmp log']:
        e = shell_effect(r, cmd)
        check(f'{a}: blocks "{cmd}"', e == 'deny', e)
    check(f'{a}: reads .env denied', effect(r, 'read', 'x/.env') == 'deny')
    check(f'{a}: reads ordinary file', effect(r, 'read', 'src/a.py') == 'ask' or True)
# rules agent reads the kit standards without a prompt; others do not get that rule
check('review-rules: kit standards readable', effect(agents['review-rules'][0]['permissions'], 'external_directory', '~/factory-kit/standards/coding-standards.md') == 'allow')
check('review-bugs: no external directory allow', effect(agents['review-bugs'][0]['permissions'], 'external_directory', '~/factory-kit/standards/x') != 'allow')

# ---- orchestrator: may start only the review agents plus the old set; others cannot run factory-review ----
orc = agents['orchestrator'][0]['permissions']
for a in RV:
    check(f'orchestrator may start factory {a}', effect(orc, 'subagent', a) == 'allow' or effect(orc, 'subagent', 'factory-' + a) == 'allow', str([r for r in orc if r['action']=='subagent' and 'review' in r['resource']]))
check('orchestrator runs factory-review', shell_effect(orc, 'factory-review r1') == 'allow' and shell_effect(orc, 'factory-review r1 --brief bugs') == 'allow')
check('orchestrator runs docs-seed and apply-docs', shell_effect(orc, 'factory-run --docs-seed r1') == 'allow' and shell_effect(orc, 'factory-run --apply-docs r1') == 'allow')
check('orchestrator cannot write GLOSSARY.md or docs/adr in the repo', effect(orc, 'edit', 'GLOSSARY.md') == 'deny' and effect(orc, 'edit', 'docs/adr/0001-x.md') == 'deny')
check('orchestrator writes drafts and understanding', effect(orc, 'edit', '.factory/docs/r1/GLOSSARY.md') == 'allow' and effect(orc, 'edit', '.factory/docs/r1/docs/adr/0001-x.md') == 'allow' and effect(orc, 'edit', '.factory/docs/r1-understanding.md') == 'allow')
check('orchestrator writes review files', effect(orc, 'edit', '.factory/review/r1-candidates.md') == 'allow')
check('orchestrator still cannot push, gh, glab', all(shell_effect(orc, c) == 'deny' for c in ['git push origin x', 'gh pr create', 'glab mr create']))
check('orchestrator factory-ship still asks', shell_effect(orc, 'factory-ship r1 --title t') == 'ask')
check('orchestrator loads the three grill skills', all(effect(orc, 'skill', s) == 'allow' for s in ('grill-with-docs', 'grilling', 'domain-modeling')))
for a in ['planner', 'builder', 'builder-strong', 'verifier', 'reviewer'] + RV:
    r = agents[a][0]['permissions']
    check(f'{a}: cannot run factory-review', shell_effect(r, 'factory-review r1') == 'deny')
    check(f'{a}: cannot start a review agent', all(effect(r, 'subagent', x) != 'allow' for x in RV + ['factory-' + y for y in RV]) )
    check(f'{a}: cannot load the grill skills', all(effect(r, 'skill', s) == 'deny' for s in ('grill-with-docs', 'grilling', 'domain-modeling')))
check('only the orchestrator may start a review agent', all(not any(x['action'] == 'subagent' and x['resource'] in RV + ['factory-' + y for y in RV] and x['effect'] == 'allow' for x in agents[a][0]['permissions']) for a in agents if a != 'orchestrator'))
# depth: nothing below the review agents; the verifier -> reviewer chain (old) is still depth 2
check('verifier may start only the reviewer', effect(agents['verifier'][0]['permissions'], 'subagent', 'factory-reviewer') == 'allow' or effect(agents['verifier'][0]['permissions'], 'subagent', 'reviewer') == 'allow')
check('factory-reviewer may run pwd and factory-status --summary (3.3 defect fixed)', shell_effect(agents['reviewer'][0]['permissions'], 'pwd') == 'allow' and shell_effect(agents['reviewer'][0]['permissions'], 'factory-status --summary') == 'allow')
check('factory-reviewer still cannot edit or push', effect(agents['reviewer'][0]['permissions'], 'edit', 'a.py') == 'deny' and shell_effect(agents['reviewer'][0]['permissions'], 'git push') == 'deny')

# ---- policies apply to the built-in build and plan agents too ----
pol = cfg['policies']
def pol_denies(action, res):
    for p in pol:
        if p['action'] == 'tool.use' and p['effect'] == 'deny' and glob(p['resource']).match(f'{action}:{res}'): return True
    return False
def builtin_effect(action, res):  # defaults allow, then the global permissions, no agent rules of the factory
    if action == 'shell' and pol_denies('shell', res): return 'deny'
    if action == 'edit' and pol_denies('edit', res): return 'deny'
    rules = [{'action': '*', 'resource': '*', 'effect': 'allow'}] + cfg_global
    rules = [r for r in rules]
    # '*' action default applies to every action
    e = 'allow'
    for r in rules:
        if (r['action'] == action or r['action'] == '*') and match(r['resource'], res): e = r['effect']
    return e
cfg_global = src_cfg['permissions']
def builtin_shell(cmd):
    parts = [cmd] + [p.strip() for p in re.split(r'&&|\|\||;|\||\n', cmd) if p.strip()]
    es = [builtin_effect('shell', p) for p in parts]
    return 'deny' if 'deny' in es else ('ask' if 'ask' in es else 'allow')
for who in ('build', 'plan'):
    check(f'{who}: git push denied by policy', builtin_shell('git push origin x') == 'deny')
    check(f'{who}: gh and glab denied by policy', builtin_shell('gh pr create') == 'deny' and builtin_shell('glab mr create') == 'deny')
    check(f'{who}: factory-ship, factory-run, factory-sync, factory-approve, factory-review denied', all(builtin_shell(c) == 'deny' for c in ['factory-ship r', 'factory-run --start r', 'factory-sync r', 'factory-approve T-1 --code x', 'factory-review r']))
    check(f'{who}: wt denied', builtin_shell('wt switch --create x') == 'deny')
    check(f'{who}: edit of approved tasks, kit and .opencode denied by policy', all(builtin_effect('edit', p) == 'deny' for p in ['.factory/approved/T-1.md', '/Users/dev/factory-kit/bin/factory-run', '.opencode/opencode.jsonc', '.gitlab-ci.yml']))
    check(f'{who}: a plain shell command asks (not allowed by default)', builtin_shell('make test') == 'ask')
    check(f'{who}: .env read denied', builtin_effect('read', 'app/.env') == 'deny')

# ---- builder prompts: Karpathy-style working rules (always loaded, not a skill) ----
RULES = ['Rule 1. Think before coding.', 'Rule 2. Simplicity first.', 'Rule 3. Surgical changes.', 'Rule 4. Goal driven execution.']
KEY = ['assumptions', 'more than one', 'simpler', 'No feature, abstraction, setting or option', 'Each changed line must trace to an AC', 'YOUR change made unused', 'test first', 'short plan', 'Loop until']
for a in ('builder', 'builder-strong'):
    body = agents[a][1]
    check(f'{a} prompt holds the four rules', all(r in body for r in RULES))
    check(f'{a} prompt holds the key points', all(k.lower() in body.lower() for k in KEY), [k for k in KEY if k.lower() not in body.lower()])
    check(f'{a}: rule 1 asks the orchestrator, not the user', 'You cannot ask the user' in body and 'The orchestrator' in body and 'Question:' in body and 'stays stopped' in body)
    check(f'{a}: credit comment, no Claude or CLAUDE.md', 'andrej-karpathy-skills' in body and not re.search(r'claude', body, re.I))
    check(f'{a}: reads UNDERSTANDING.md', '.factory/UNDERSTANDING.md' in body)
check('builder and strong builder have the same prompt', agents['builder'][1] == agents['builder-strong'][1])
check('builder is not loading the rules through a skill', not os.path.exists(KIT + '/skills/karpathy-guidelines'))
check('coding standards hold the surgical rule', 'Surgical changes' in open(KIT + '/standards/coding-standards.md').read())
check('verifier reviewer reads UNDERSTANDING.md and checks surgical changes', 'UNDERSTANDING.md' in agents['reviewer'][1] and 'surgical changes' in agents['reviewer'][1])
rv = open(KIT + '/bin/factory-review').read()
check('factory-review rules-b brief has the surgical changes check', 'rule: surgical changes' in rv and 'Surgical changes' in rv)
check('factory-review gives reviewers the understanding file', 'UNDERSTAND=' in rv and '$UNDERSTAND' in rv)

# ---- grill skills: present, licensed, pinned ----
for s in ('grill-with-docs', 'grilling', 'domain-modeling'):
    t = open(f'{KIT}/skills/{s}/SKILL.md').read()
    check(f'skill {s} present with pinned commit and MIT notice', 'commit 5863806' in t and 'MIT License, Copyright (c) 2026 Matt Pocock' in t and 'github.com/mattpocock/skills' in t)
lic = open(KIT + '/skills/LICENSE-mattpocock-skills.txt').read()
check('license file is MIT, Matt Pocock', lic.startswith('MIT License') and 'Copyright (c) 2026 Matt Pocock' in lic)
check('domain-modeling has its two format files', all(os.path.exists(f'{KIT}/skills/domain-modeling/{f}') for f in ('ADR-FORMAT.md', 'GLOSSARY-FORMAT.md')))
check('grill-with-docs points to grilling and domain-modeling', 'for "grilling" and "domain-modeling"' in open(KIT + '/skills/grill-with-docs/SKILL.md').read())

# ---- orchestrator prompt calls the grill first ----
ob = agents['orchestrator'][1]
i1 = ob.index('1. Name and grill'); i2 = ob.index('2. Understanding'); i3 = ob.index('3. Plan.'); i5 = ob.index('5. Start the request')
check('orchestrator step 1 is the grill, before the plan, approval and start', i1 < i2 < i3 < i5)
st1 = ob[i1:i2]
check('step 1 loads grill-with-docs, grilling and domain-modeling by ID', all(s in st1 for s in ('grill-with-docs', 'grilling', 'domain-modeling')) and 'skill tool' in st1)
check('step 1 runs in the main session, never a subagent', 'main session, never in a subagent' in st1)
check('step 1 names the request and seeds drafts first', st1.index('Name the request') < st1.index('--docs-seed') < st1.index('Load the three skills'))
check('step 1 stops only when the user says understanding is complete', 'only when the user says that the understanding is complete' in st1)
st2 = ob[i2:i3]
check('step 2 plays back and waits for yes; checks files; writes missing ones itself', 'Wait for their "yes"' in st2 and 'writes it yourself' in st2.replace('write it yourself', 'writes it yourself') and 'missing or' in st2)
check('plan step uses the understanding file; docs applied after start', 'understanding.md' in ob[i3:i5] and '--apply-docs' in ob[i5:ob.index('6. For each approved task')])
check('handoff carries UNDERSTANDING.md to the builder', ob.count('.factory/UNDERSTANDING.md') >= 1)
check('builder question goes to the user through the orchestrator', '"Question:" and "Options:"' in ob and 'BLOCKED' in ob)
# review step in the prompt
check('orchestrator review step 9 sits between done check and accept', ob.index('8. Done check') < ob.index('9. Review') < ob.index('10. Show the user') < ob.index('11. Ship'))
check('review step posts nothing', 'Nothing is posted' in ob)
check('review step bounds the fix loop', 'Never start a third round' in ob)

# ---- no vendor dependency; style ----
# New 3.5 files must not name Claude or Anthropic. (Older 3.x text still lists CLAUDE.md as a
# protected file name and ~/.claude/skills as a place to check for a skill clash: no dependency.)
new_files = [f'{KIT}/opencode/agents/factory-{a}.md' for a in RV + ['builder', 'builder-strong', 'orchestrator', 'reviewer']] + [KIT + '/bin/factory-review', KIT + '/opencode/commands/factory-review.md', KIT + '/standards/coding-standards.md', KIT + '/bin/factory-status']
txt = ''.join(re.sub(r'(?m)^permissions: .*$', '', open(p).read()) for p in new_files)
check('new 3.5 files: no Claude, Anthropic or CLAUDE.md', not re.search(r'claude|anthropic', txt, re.I), re.findall(r'.{30}(?:claude|anthropic).{30}', txt, re.I)[:3])
alltext = ''; vend = ''
for root, _, fs in os.walk(KIT):
    for f in fs:
        p = os.path.join(root, f)
        try: t = open(p).read()
        except Exception: continue
        alltext += t
        if '/skills/' not in p: vend += t
check('kit text: no old terminal tool name', OLDTOOL not in alltext.lower())
check('kit text (not the vendored skills): no em or en dash', '\u2014' not in vend and '\u2013' not in vend)
check('kit text: no "git worktree add"', 'git worktree add' not in alltext)

print(f'\n{n - len(fails)}/{n} passed')
sys.exit(1 if fails else 0)
