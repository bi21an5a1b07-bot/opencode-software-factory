#!/usr/bin/env python3
"""Every factory agent from factory.jsonc and from the built agent files appears
in the install.md model table. Run after build.py."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLDTOOL = 'her' + 'dr'  # the name of the old terminal tool: it must not appear
KIT = os.environ.get('KIT_OUT') or os.path.join(ROOT, '.kitout')
SRC = ROOT
fails = []; n = 0
def check(name, cond, extra=''):
    global n; n += 1
    if not cond: fails.append(name); print('FAIL', name, extra)
    else: print('ok  ', name)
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
        else: out.append(c)
        i += 1
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))
inst_paths = [f'{SRC}/install.md', f'{KIT}/install.md']
texts = [open(p).read() for p in inst_paths]
check('install.md is in the repository root, next to factory-setup.md, and in the kit', all(os.path.isfile(p) for p in inst_paths))
h = [__import__('hashlib').sha256(open(p,'rb').read()).hexdigest() for p in inst_paths]
check('the two install.md copies have the same SHA-256', len(set(h)) == 1, str(h))
inst = texts[0]
cfg = json.loads(strip_jsonc(open(f'{SRC}/src/factory.jsonc').read()))
# source keys plus the generated strong builder
src_keys = list(cfg['agents'].keys())
check('factory.jsonc has a title agent', 'title' in src_keys)
check('factory.jsonc has no builder-strong key (gen.py adds it)', 'builder-strong' not in src_keys)
# built agent files
agent_files = sorted(os.path.basename(p)[len('factory-'):-3]
                     for p in __import__('glob').glob(f'{KIT}/opencode/agents/factory-*.md'))
# every source agent except title becomes factory-<name>.md; title has no factory- file
for k in src_keys:
    if k == 'title':
        continue
    check(f'source agent {k} has a built file', k in agent_files)
check('builder-strong is in the built agent files', 'builder-strong' in agent_files)
# table must name each factory agent ID and title
needed = [f'factory-{k}' for k in src_keys if k != 'title'] + ['factory-builder-strong', 'title']
# also every built factory-* file
needed += [f'factory-{a}' for a in agent_files]
needed = sorted(set(needed))
missing = [k for k in needed if k not in inst]
check('every factory.jsonc agent and every built agent file appears in install.md', not missing, str(missing))
check('install.md names /factory-repro as a command, not an agent', '/factory-repro' in inst and 'is a command, not an agent' in inst)
check('install.md says plan and build stay and are not factory agents', 'plan' in inst and 'build' in inst and 'not factory agents' in inst)
check('install.md points at factory-setup.md as the source of truth', 'factory-setup.md` wins' in inst or 'factory-setup.md wins' in inst)
check('install.md has the family rules: Pro and Flash differ, strong builder is WARN', 'Gemini Pro and Gemini Flash are different families' in inst and 'strong builder family: WARN' in inst)
check('install.md tells how factory-install treats a global factory key', 'factory-install' in inst and 'name clash' in inst)
check('install.md has no em or en dash', not re.search(r'[\u2013\u2014]', inst))
check('install.md has no old terminal tool name and no sandbox advice', OLDTOOL not in inst.lower() and 'sandbox' not in inst.lower())
check('install.md does not name Claude or Anthropic as a dependency', not re.search(r'Claude|Anthropic|CLAUDE\.md', inst))
print(f'\n{n - len(fails)}/{n} passed')
sys.exit(1 if fails else 0)
