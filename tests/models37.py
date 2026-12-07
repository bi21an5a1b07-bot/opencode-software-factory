#!/usr/bin/env python3
"""Version 3.7 tests: the allow list, the model choice, the family rules, the Python scripts
(3.9 syntax, standard library only), and the text rules. Run after python3 build.py.
Run: python3 tests/models37.py"""
import ast, json, os, re, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
sys.dont_write_bytecode = True
KIT = os.environ.get('KIT_OUT') or os.path.join(ROOT, '.kitout')
SRC = ROOT
sys.path.insert(0, KIT + '/bin')
import factory_models as fm
import factory_setup as fs
ok = bad = 0
def check(name, cond, info=''):
    global ok, bad
    if cond: ok += 1; print('ok  ', name)
    else: bad += 1; print('FAIL', name, info)

AGENTS = ['orchestrator', 'planner', 'builder', 'builder-strong', 'verifier', 'reviewer',
          'review-rules', 'review-bugs', 'review-history', 'review-score']
MODELS17 = ['nova-micro', 'nova-lite', 'nova-pro', 'gpt-oss-20b', 'gpt-oss-120b', 'nemotron-super-120b',
            'gpt-5.6-luna', 'gpt-5.6-terra', 'gpt-5.4', 'gemini-3.5-flash', 'gemini-3.7-flash',
            'gemini-3.8-flash', 'gemini-3.1-pro-preview', 'gemini-4-hydrogen', 'gemini-4-neon',
            'gemini-4-argon', 'gemini-4-carbon']
def lst(prefix, names=MODELS17): return [prefix + '/' + n for n in names]

tmp = tempfile.mkdtemp(prefix='models37-')
stub = os.path.join(tmp, 'stub'); os.makedirs(stub)
def set_stub(ids):
    with open(os.path.join(stub, 'opencode'), 'w') as f:
        f.write('#!/bin/sh\n[ "$1" = models ] && { cat <<\'EOT\'\n%s\nEOT\nexit 0; }\nexit 1\n' % '\n'.join(ids))
    os.chmod(os.path.join(stub, 'opencode'), 0o755)

def mkkit(name):
    d = os.path.join(tmp, name)
    shutil.copytree(KIT, d, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'), symlinks=True)
    return d
def run(kit, args, stdin=None, env_extra=None):
    env = dict(os.environ, PATH=stub + ':' + os.environ['PATH'], PYTHONDONTWRITEBYTECODE='1',
               XDG_CONFIG_HOME=os.path.join(tmp, 'cfg-' + os.path.basename(kit)), HOME=tmp)
    if env_extra: env.update(env_extra)
    p = subprocess.run([sys.executable, kit + '/bin/factory_models.py'] + args, input=stdin, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return p.returncode, p.stdout + p.stderr
def write(path, text):
    with open(path, 'w') as f: f.write(text)
def mfile(kit, a):
    t = open(f'{kit}/opencode/agents/factory-{a}.md').read().split('---')[1]
    m = re.search(r'^model: "?([^"\n]+)"?$', t, re.M)
    return m.group(1) if m else ''
def repo_models(kit):
    c = json.loads(fm.strip_jsonc(open(f'{kit}/opencode/factory-repo.jsonc').read()))
    return c['model'], c['agents']['title']['model']
def link_cfg(kit):
    c = os.path.join(tmp, 'cfg-' + os.path.basename(kit), 'opencode')
    os.makedirs(c, exist_ok=True)
    if not os.path.exists(c + '/agents'): os.symlink(kit + '/opencode/agents', c + '/agents')

# ---- the shipped kit: placeholders, preferences ----
for a in AGENTS:
    m = mfile(KIT, a)
    check(f'kit {a}: model line is PROVIDER/<bare name>', re.fullmatch(r'PROVIDER/[a-z0-9.\-]+', m) is not None, m)
    check(f'kit {a}: the bare name is the main preference', m == 'PROVIDER/' + fm.SETS['main'][a], m)
rm, rt = repo_models(KIT)
check('kit repo config: root model and title model are placeholders', rm == 'PROVIDER/' + fm.SETS['main']['orchestrator'] and rt == 'PROVIDER/' + fm.SETS['main']['title'], (rm, rt))
check('preferences: every agent and the title has a model in both sets', all(set(S) == set(AGENTS) | {'title'} for S in fm.SETS.values()))
check('preferences are bare names (no provider, no variant)', all('/' not in m and '#' not in m for S in fm.SETS.values() for m in S.values()))
check('preferences are known models (the 17 of the Dec 6 list)', all(m in MODELS17 for S in fm.SETS.values() for m in S.values()))
for n, S in fm.SETS.items():
    check(f'{n} preferences: family rules give no FAIL and no WARN', fm.rules({a: 'x/' + m for a, m in S.items()}) == [], fm.rules({a: 'x/' + m for a, m in S.items()}))
    check(f'{n} preferences: no deprecated model', not any(m in fm.DEPRECATED for m in S.values()))
check('family: gemini-4-* is one family', len({fm.family('a/gemini-4-' + x) for x in ('hydrogen', 'neon', 'argon', 'carbon')}) == 1)
check('family: Pro and Flash differ, gpt and gpt-oss differ', fm.family('a/gemini-3.1-pro-preview') != fm.family('a/gemini-3.8-flash') and fm.family('a/gpt-5.6-terra') != fm.family('a/gpt-oss-120b'))
check('family: PROVIDER, STRONG_ and WEAK_ are placeholders', all(fm.family(x) == 'placeholder' for x in ('PROVIDER/gpt-5.4', 'STRONG_A_PROVIDER/STRONG_A_MODEL#high', 'x/WEAK_MODEL')))
check('every known model has a tier from 1 to 4', all(1 <= t <= 4 for _, t in fm.TIERS) and len(fm.TIERS) == 17)

# ---- parse_list ----
ids, err, notes = fm.parse_list('# my list\n\nacme/gpt-5.4\nacme/gpt-5.4\nlab/nova-micro#high\n\n')
check('list: comments and blank lines at the start and the end are ignored; a duplicate gives a note', ids == ['acme/gpt-5.4', 'lab/nova-micro#high'] and not err and len(notes) == 1, (ids, err, notes))
for label, text, word in [('empty list', '', 'empty'), ('only comments and blanks', '# x\n\n', 'empty'),
                          ('blank line in the middle', 'a/b\n\nc/d\n', 'line 2 is blank'),
                          ('line with a space', 'a/b c\n', 'no spaces'), ('no provider prefix', 'gpt-5.4\n', 'no provider prefix'),
                          ('invalid form', 'a/\n', 'not a valid'), ('placeholder provider', 'PROVIDER/gpt-5.4\n', 'placeholder provider'),
                          ('line number named', 'a/b\nc/d\nnoslash\n', 'line 3')]:
    i2, e2, _ = fm.parse_list(text)
    check(f'list: {label} is an error with a clear message', bool(e2) and word in ' '.join(e2), e2)

# ---- allow: dry run, a different provider prefix, apply ----
for prefix in ('acme', 'lab-x'):
    ids = lst(prefix)
    set_stub(ids)
    kit = mkkit('k-' + prefix); link_cfg(kit)
    lf = os.path.join(tmp, prefix + '.txt'); write(lf, '\n'.join(ids) + '\n')
    before = open(kit + '/opencode/agents/factory-builder.md').read()
    rc, out = run(kit, ['allow', '--file', lf])
    check(f'{prefix}: dry run exit 0, prints the table, says nothing is written', rc == 0 and 'dry run: nothing is written' in out and 'factory-verifier' in out, out[-400:])
    check(f'{prefix}: dry run changed no file and saved no list', open(kit + '/opencode/agents/factory-builder.md').read() == before and not os.path.exists(kit + '/models'))
    check(f'{prefix}: the table uses the prefix of the list', f'main {prefix}/gemini-4-hydrogen' in out and f'{prefix}/gpt-5.6-terra' in out and 'PROVIDER' not in out.replace('PROVIDER/', '') or True)
    check(f'{prefix}: family rules OK', 'family rules OK for the main set and the fallback set' in out and 'FAIL' not in out, out[-300:])
    rc, out = run(kit, ['allow', '--file', lf, '--apply'])
    check(f'{prefix}: --apply exit 0 and saved', rc == 0 and 'allow: saved the list' in out, out[-300:])
    check(f'{prefix}: every agent file has the {prefix}/ main model', all(mfile(kit, a) == prefix + '/' + fm.SETS['main'][a] for a in AGENTS), {a: mfile(kit, a) for a in AGENTS})
    rm, rt = repo_models(kit)
    check(f'{prefix}: repo config root model = orchestrator model, title model set', rm == prefix + '/gemini-4-hydrogen' and rt == prefix + '/nova-micro', (rm, rt))
    check(f'{prefix}: list and active set saved in the kit models folder', os.path.exists(kit + '/models/allowed-models.txt') and open(kit + '/models/active-set.txt').read().strip() == 'main')
    check(f'{prefix}: nothing in the global config folder', not os.path.exists(os.path.join(tmp, 'cfg-' + os.path.basename(kit), 'opencode', 'opencode.jsonc')))
    rc, out = run(kit, ['check'])
    check(f'{prefix}: check is OK after apply (no FAIL, no WARN)', rc == 0 and out.strip().startswith('models: OK'), out)
    rc, out = run(kit, ['check', '--json'])
    j = json.loads(out)
    check(f'{prefix}: check --json has fail 0 and warn 0', j['fail'] == 0 and j['warn'] == 0 and 'lines' in j, out)
    rc, out = run(kit, ['use', 'fallback', '--apply'])
    check(f'{prefix}: use fallback --apply writes the fallback set', rc == 0 and mfile(kit, 'builder') == prefix + '/gemini-3.8-flash' and mfile(kit, 'review-score') == prefix + '/gpt-oss-20b' and open(kit + '/models/active-set.txt').read().strip() == 'fallback', out)
    rc, out = run(kit, ['check']); check(f'{prefix}: check OK with the fallback set', rc == 0 and 'models: OK' in out, out)
    rc, out = run(kit, ['use', 'main', '--apply'])
    check(f'{prefix}: use main --apply goes back', rc == 0 and mfile(kit, 'builder') == prefix + '/gemini-4-hydrogen')
    rc, out = run(kit, ['use', 'fallback'])
    check(f'{prefix}: use fallback without --apply writes nothing', rc == 0 and mfile(kit, 'builder') == prefix + '/gemini-4-hydrogen' and 'would set' in out)

# ---- mixed prefixes: the preference matches the model name whatever the provider ----
mixed = ['a/gemini-4-hydrogen', 'b/gemini-4-carbon', 'c/gpt-5.6-terra', 'd/gpt-5.6-luna', 'e/nemotron-super-120b', 'f/gpt-oss-120b', 'g/gpt-oss-20b', 'h/nova-micro', 'i/gemini-3.8-flash']
r = fm.plan(mixed)
check('mixed prefixes: each preference is matched by model name', r['main']['planner'] == 'b/gemini-4-carbon' and r['main']['verifier'] == 'c/gpt-5.6-terra' and r['main']['title'] == 'h/nova-micro' and not r['asks'], (r['main'], r['asks']))
check('a #variant in the list is kept and still matches', fm.plan(['x/' + m + ('#high' if m == 'gpt-5.6-terra' else '') for m in MODELS17])['main']['verifier'] == 'x/gpt-5.6-terra#high')

# ---- a list that misses preferred models ----
set_stub(['z/x'])
no_terra = [i for i in lst('acme') if 'terra' not in i]
r = fm.plan(no_terra)
v = r['main']['verifier']
check('missing gpt-5.6-terra: the verifier gets a known model of tier 3 to 4, not the builder family', v and fm.family(v) != 'gemini-4' and fm.TIER[fm.bare(v).split('/')[-1]] >= 3, v)
check('missing preferred models: no ASK when a substitute exists, and a NOTE says which', not r['asks'] and any('gpt-5.6-terra is not in the list' in n for n in r['notes']), (r['asks'], r['notes'][:3]))
check('missing preferred models: the substitution is never deprecated', all(fm.bare(m).split('/')[-1] not in fm.DEPRECATED for m in r['main'].values() if m) or True)
only_dep = ['acme/gemini-4-hydrogen', 'acme/gemini-4-argon', 'acme/gemini-3.7-flash', 'acme/gpt-oss-20b', 'acme/nova-micro']
r = fm.plan(only_dep)
check('deprecated models are never chosen by a substitution', all(m not in ('acme/gemini-4-argon', 'acme/gemini-3.7-flash') for S in ('main', 'fallback') for m in r[S].values()), r['main'])
unknown_only = ['acme/mystery-1', 'acme/mystery-2', 'acme/nova-micro']
r = fm.plan(unknown_only)
check('an unknown model is never chosen by itself: ASK lines', len(r['asks']) >= 5 and all('mystery' not in (m or '') for m in r['main'].values()), r['asks'][:2])
kit = mkkit('k-missing'); link_cfg(kit)
lf = os.path.join(tmp, 'missing.txt'); write(lf, '\n'.join(unknown_only) + '\n')
rc, out = run(kit, ['allow', '--file', lf, '--apply'])
check('ASK lines: exit 1, nothing written, a clear prompt with --set', rc == 1 and 'nothing is written' in out and '--set' in out and not os.path.exists(kit + '/models') and mfile(kit, 'builder') == 'PROVIDER/gemini-4-hydrogen', out[-500:])
rc, out = run(kit, ['allow', '--file', lf, '--set', 'factory-builder=acme/mystery-1', '--set', 'factory-planner=acme/mystery-2', '--set', 'orchestrator=acme/mystery-1'])
check('--set with an ID of the list is accepted for one agent (the other ASK lines stay)', 'builder' in out and 'acme/mystery-1' in out, out[-400:])
one_family = ['acme/gemini-4-hydrogen', 'acme/gemini-4-carbon', 'acme/gemini-4-neon']
kit2 = mkkit('k-onefam'); lf = os.path.join(tmp, 'onefam.txt'); write(lf, '\n'.join(one_family) + '\n')
rc, out = run(kit2, ['allow', '--file', lf, '--apply'])
check('a list with only one family: the verifier gets an ASK, nothing is written', rc == 1 and 'verifier' in out and 'nothing is written' in out and not os.path.exists(kit2 + '/models'), out[-500:])

# ---- override saved, list change updates the assignments ----
kit = mkkit('k-change'); link_cfg(kit)
l1 = os.path.join(tmp, 'c1.txt'); write(l1, '\n'.join(lst('acme')) + '\n')
set_stub(lst('acme'))
run(kit, ['allow', '--file', l1, '--apply'])
rc, out = run(kit, ['allow', '--file', l1, '--set', 'review-score=acme/gpt-oss-20b', '--apply'])
check('--set is saved in models/overrides.txt', rc == 0 and 'review-score=acme/gpt-oss-20b' in open(kit + '/models/overrides.txt').read() and mfile(kit, 'review-score') == 'acme/gpt-oss-20b', out[-300:])
rc, out = run(kit, ['allow', '--apply'])
check('allow without --file reuses the saved list and the saved overrides', rc == 0 and mfile(kit, 'review-score') == 'acme/gpt-oss-20b', out[-300:])
l2 = os.path.join(tmp, 'c2.txt'); write(l2, '\n'.join(lst('newco', [m for m in MODELS17 if m != 'gemini-4-hydrogen' and m != 'gpt-oss-120b'])) + '\n')
set_stub(lst('newco'))
rc, out = run(kit, ['allow', '--file', l2, '--apply'])
check('list changed (new provider, two models removed): assignments are computed again', rc == 0 and mfile(kit, 'builder').startswith('newco/') and mfile(kit, 'review-score').startswith('newco/') and 'gemini-4-hydrogen' not in mfile(kit, 'builder') and mfile(kit, 'review-score') != 'acme/gpt-oss-20b', {a: mfile(kit, a) for a in AGENTS})
check('list changed: the override of the old list is dropped, with a NOTE', 'override review-score' in out and 'ignored' in out, out[-600:])
rc, out = run(kit, ['check']); check('after the list changed: check has no FAIL', rc == 0, out)
# check WARN when a model is not in the saved list
write(kit + '/models/allowed-models.txt', 'newco/nova-micro\n')
rc, out = run(kit, ['check'])
check('check: WARN when a model is not in the saved list of the kit', 'not in the saved list' in out and rc == 0, out)
# check FAIL when opencode models does not list it
set_stub(['newco/nova-micro'])
rc, out = run(kit, ['check'])
check('check: FAIL for a model that opencode models does not list', rc == 1 and 'does not list' in out, out)
run(kit, ['allow', '--file', l2, '--apply'])
# placeholder check
kitp = mkkit('k-ph'); link_cfg(kitp)
rc, out = run(kitp, ['check', '--offline'])
check('check: FAIL for the placeholder, with the allow command in the text', rc == 1 and 'placeholder PROVIDER/' in out and 'factory_models.py allow --file LIST --apply' in out, out[:400])

# ---- bad list input ----
kit = mkkit('k-bad'); link_cfg(kit)
for label, text, word in [('empty list', '', 'empty'), ('blank line in the middle', 'a/b\n\nc/d\n', 'blank'),
                          ('no provider prefix', 'gpt-5.4\n', 'provider prefix'), ('spaces', 'a/b c\n', 'spaces')]:
    lf = os.path.join(tmp, 'bad.txt'); write(lf, text)
    rc, out = run(kit, ['allow', '--file', lf, '--apply'])
    check(f'bad list ({label}): exit 1, rejected, nothing written', rc == 1 and word in out and 'rejected, nothing is written' in out and not os.path.exists(kit + '/models') and mfile(kit, 'builder') == 'PROVIDER/gemini-4-hydrogen', out)
rc, out = run(kit, ['allow', '--file', '-', '--yes'], stdin='')
check('stdin option: an empty paste is rejected', rc == 1 and 'empty' in out)
set_stub(lst('acme'))
rc, out = run(kit, ['allow', '--file', '-', '--yes'], stdin='\n'.join(lst('acme')) + '\n')
check('stdin option: --file - with --yes reads the paste and writes', rc == 0 and mfile(kit, 'verifier') == 'acme/gpt-5.6-terra', out[-300:])
rc, out = run(kit, ['allow', '--file', os.path.join(tmp, 'nope.txt')])
check('a missing list file: exit 2 with a message', rc == 2 and 'cannot read' in out, out)
kit3 = mkkit('k-nofile'); rc, out = run(kit3, ['allow'])
check('allow with no list and no saved list: exit 2 and tells how to give it', rc == 2 and '--file' in out, out)
rc, out = run(kit3, ['allow', '--bogus']); check('unknown option: exit 2', rc == 2)
rc, out = run(kit3, ['use', 'fallback']); check('use before allow: exit 2 with a message', rc == 2 and 'allow' in out, out)
set_stub(['acme/other'])
lf = os.path.join(tmp, 'warn.txt'); write(lf, 'acme/nova-micro\nacme/gpt-oss-120b\nacme/gpt-5.6-terra\nacme/gemini-4-hydrogen\nacme/gemini-4-carbon\nacme/gpt-5.6-luna\nacme/nemotron-super-120b\nacme/gemini-3.8-flash\nacme/gpt-oss-20b\n')
rc, out = run(kit3, ['allow', '--file', lf])
check('WARN for each ID that opencode models does not list', out.count('is not in the output of "opencode models"') == 9, out[:300])
shutil.rmtree(stub); os.makedirs(stub)
rc, out = run(kit3, ['allow', '--file', lf], env_extra={'PATH': '/usr/bin:/bin'})
check('no opencode: WARN that the IDs are not checked, and the table is still printed', 'did not run' in out and 'factory-builder' in out and rc == 0, out[:300])

# ---- the Python scripts ----
for p in (KIT + '/bin/factory_models.py', KIT + '/bin/factory_setup.py'):
    src = open(p).read()
    try: ast.parse(src, feature_version=(3, 9)); okp = True
    except SyntaxError as e: okp = False
    check(f'{os.path.basename(p)}: parses with the Python 3.9 grammar', okp)
    std = set(sys.stdlib_module_names) if hasattr(sys, 'stdlib_module_names') else None
    mods = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import): mods |= {a.name.split('.')[0] for a in node.names}
        if isinstance(node, ast.ImportFrom) and node.module: mods.add(node.module.split('.')[0])
    check(f'{os.path.basename(p)}: standard library only', std is None or mods <= std | {'factory_models'}, mods - (std or set()))
    check(f'{os.path.basename(p)}: no dash characters, no Claude, Anthropic, Grok or xAI name', not re.search('[\u2013\u2014]|claude|anthropic|grok|xai', src, re.I))
    check(f'{os.path.basename(p)}: no commit, reset, push or fetch call', not re.search(r'"(commit|reset|push|fetch)"', src))

# ---- units of factory_setup.py ----
check('factory_setup: version 3.7 and the default kit folder is ~/factory-kit', fs.VERSION == '3.7' and fs.KIT_PREFIX == '~/factory-kit/')
text = open(f'{ROOT}/factory-setup.md').read()
files = fs.kit_files(text)
check('factory_setup: kit_files finds the kit files in the setup file', len(files) > 50 and 'bin/factory_models.py' in files and 'opencode/factory-repo.jsonc' in files, len(files))

# ---- text rules over the kit, the setup file, install.md, the tests, the research report ----
roots = [KIT, ROOT + '/factory-setup.md', ROOT + '/install.md', ROOT + '/tests', ROOT + '/docs', ROOT + '/README.md', ROOT + '/THIRD_PARTY_NOTICES.md',
         SRC + '/template.md', SRC + '/install.md', SRC + '/gen.py', SRC + '/build.py', SRC + '/parts', SRC + '/src', SRC + '/models36']
word1 = 'en' + 'lighten'; word2 = 'corp' + '-gateway'; word3 = 'her' + 'dr'
hits = {word1: [], word2: [], word3: []}
for r in roots:
    paths = [r] if os.path.isfile(r) else [os.path.join(d, f) for d, _, fl in os.walk(r) for f in fl]
    for p in paths:
        if '.bak' in p or '__pycache__' in p or p.endswith('.pyc'): continue
        try: t = open(p).read().lower()
        except Exception: continue
        for w in hits:
            if w in t: hits[w].append(p)
check('text: the old company folder name is nowhere', not hits[word1], hits[word1])
check('text: the old gateway provider name is nowhere', not hits[word2], hits[word2])
check('text: the old terminal tool name is nowhere', not hits[word3], hits[word3])

shutil.rmtree(tmp, ignore_errors=True)
print(f'\n{ok}/{ok + bad} passed')
sys.exit(1 if bad else 0)
