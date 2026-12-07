import re,os
ROOT=os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
# Kit output folder. Default: .kitout in this repository. Set KIT_OUT to use another folder.
OUT=os.path.abspath(os.environ.get('KIT_OUT') or os.path.join(ROOT,'.kitout'))
t=open('template.md').read()
src=lambda n: open('src/'+n).read().rstrip('\n')
part=lambda n: open('parts/'+n).read().rstrip('\n')
P=lambda n:('markdown',part(n))
files=[
 ('standards/factory-rules.md',)+P('factory-rules.md'),
 ('standards/coding-standards.md',)+P('standards.md'),
 ('skills/factory-gate/SKILL.md',)+P('skill_factory.md'),
 ('skills/grill-me/SKILL.md',)+P('skill_grill-me.md'),
 ('skills/grilling/SKILL.md',)+P('skill_grilling.md'),
 ('skills/handoff/SKILL.md',)+P('skill_handoff.md'),
 ('skills/grill-with-docs/SKILL.md',)+P('skill_grill-with-docs.md'),
 ('skills/domain-modeling/SKILL.md',)+P('skill_domain-modeling.md'),
 ('skills/domain-modeling/ADR-FORMAT.md',)+P('skill_ADR-FORMAT.md'),
 ('skills/domain-modeling/GLOSSARY-FORMAT.md',)+P('skill_GLOSSARY-FORMAT.md'),
 ('skills/wayfinder/SKILL.md',)+P('skill_wayfinder.md'),
 ('skills/wayfinder/issue-tracker-local.md',)+P('skill_issue-tracker-local.md'),
 ('skills/to-questionnaire/SKILL.md',)+P('skill_to-questionnaire.md'),
 ('skills/code-review/SKILL.md',)+P('skill_code-review.md'),
 ('skills/diagnosing-bugs/SKILL.md',)+P('skill_diagnosing-bugs.md'),
 ('skills/resolving-merge-conflicts/SKILL.md',)+P('skill_resolving-merge-conflicts.md'),
 ('skills/LICENSE-mattpocock-skills.txt','text',part('mp/LICENSE')),
 ('templates/notes.md',)+P('notes.md'),
 ('templates/protected-paths.txt','text',part('protected-paths.txt')),
 ('templates/task-template.md',)+P('TEMPLATE.md'),
 ('templates/ledger.md',)+P('ledger.md'),
 ('templates/findings.md',)+P('findings.md'),
 ('templates/required-tools.txt','text',part('required-tools.txt')),
 ('templates/nextest.toml','toml',part('nextest.toml')),
 ('bin/factory-init','bash',src('factory-init')),
 ('bin/factory-gate','bash',src('factory-gate')),
 ('bin/factory-integrity','bash',src('factory-integrity')),
 ('bin/factory-status','bash',src('factory-status')),
 ('bin/factory-approve','bash',src('factory-approve')),
 ('bin/factory-run','bash',src('factory-run')),
 ('bin/factory-sync','bash',src('factory-sync')),
 ('bin/factory-ship','bash',src('factory-ship')),
 ('bin/factory-review','bash',src('factory-review')),
 ('bin/factory-log','bash',src('factory-log')),
 ('bin/factory-install','bash',src('factory-install')),
 ('bin/factory','bash',src('factory')),
 ('bin/factory-protected','bash',src('factory-protected')),
 ('hooks/dispatch','bash',src('dispatch')),
 ('bin/factory_models.py','python',src('factory_models.py')),
 ('bin/factory_setup.py','python',src('factory_setup.py')),
]
import gen
for pth,body in gen.agents()+gen.commands(): files.append((pth,'markdown',body))
pth,body=gen.repo_config(); files.append((pth,'jsonc',body,'Create this file LAST (rule B1.6).'))
import shutil
shutil.rmtree(OUT,ignore_errors=True)
out=[]
for i,f in enumerate(files,1):
    path,lang,body=f[0],f[1],f[2]; note=(f[3]+'\n\n') if len(f)>3 else ''
    os.makedirs(os.path.dirname(os.path.join(OUT,path)),exist_ok=True)
    open(os.path.join(OUT,path),'w').write(body+'\n')
    if path.startswith(('bin/','hooks/')): os.chmod(os.path.join(OUT,path),0o755)
    fence='````' if '```' in body else '```'
    out.append(f'#### B5.{i} `~/factory-kit/{path}`\n\n{note}{fence}{lang}\n{body}\n{fence}\n')
t=t.replace('{{FILES}}','\n'.join(out).rstrip('\n'))
ind=lambda b: '\n'.join(('   '+l if l.strip() else '') for l in b.split('\n'))
for _ in range(2):
    t=re.sub(r'\{\{IPART:([^}]+)\}\}',lambda m: ind(part(m.group(1))),t)
    t=re.sub(r'\{\{ISRC:([^}]+)\}\}',lambda m: ind(src(m.group(1))),t)
    t=re.sub(r'\{\{PART:([^}]+)\}\}',lambda m: part(m.group(1)),t)
    t=re.sub(r'\{\{SRC:([^}]+)\}\}',lambda m: src(m.group(1)),t)
open('factory-setup.md','w').write(t)
# install.md is a source file in this folder (not generated). Copy it into the kit.
# factory-setup.md stays the source of truth for the full procedure; install.md is the
# short walkthrough and links to it.
import shutil as _sh
_sh.copy2('install.md',os.path.join(OUT,'install.md'))
# Extract the bash scripts of the setup file to OUT/../<name>-ext (for a shell check).
bl=re.findall(r'```bash\n(.*?)\n```',t,re.S)
import shutil
EXT=OUT+'-ext'; shutil.rmtree(EXT,ignore_errors=True); os.makedirs(EXT)
n=0
for b in bl:
    if b.startswith('#!/bin/bash'):
        n+=1; open(os.path.join(EXT,f's{n}.sh'),'w').write(b+'\n')
print('bytes',len(t.encode()),'lines',t.count('\n'),'scripts',n)
