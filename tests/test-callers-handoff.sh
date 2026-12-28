#!/usr/bin/env bash
# Regression tests for caller truncation warnings and handoff freshness metadata.
# Read-only against the kit, repo/MANIFEST.sha256, and the release zip.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
for name in $(compgen -e); do
  case "$name" in GIT_*) unset "$name" ;; esac
done
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
KIT="$ROOT"
[ -x "$KIT/bin/factory-python" ] || KIT="$ROOT/repo"
exec "$KIT/bin/factory-python" - "$ROOT" <<'PYEOF'
import datetime
import hashlib
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
ROOT = pathlib.Path(sys.argv[1])
REPO = ROOT / "repo" if (ROOT / "repo").is_dir() else ROOT
BASE_ENV = os.environ.get("FACTORY_BASE_REPO", "")
BASE = pathlib.Path(BASE_ENV) if BASE_ENV else None
PY = str(REPO / "bin" / "factory-python")
ZIP = pathlib.Path(os.environ["FACTORY_TEST_ZIP"]) if os.environ.get("FACTORY_TEST_ZIP") else ROOT / "out" / "software-factory-4.7.zip"
PASS = 0
FAIL = 0

def check(label, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print("PASS: " + label)
    else:
        FAIL += 1
        print("FAIL: " + label + (("\n" + str(detail)) if detail else ""), file=sys.stderr)

def sha(data):
    return hashlib.sha256(data).hexdigest()

manifest_before = (REPO / "MANIFEST.sha256").read_bytes()

with tempfile.TemporaryDirectory(prefix="sf47-callers-handoff-", dir="/tmp") as td:
    tmp = pathlib.Path(td)
    user = tmp / "user"
    user.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1",
        "HOME": str(user),
        "XDG_CONFIG_HOME": str(user / ".config"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_AUTHOR_NAME": "Factory Test",
        "GIT_AUTHOR_EMAIL": "factory-test@example.invalid",
        "GIT_COMMITTER_NAME": "Factory Test",
        "GIT_COMMITTER_EMAIL": "factory-test@example.invalid",
    })

    def run(args, cwd=tmp, extra=None):
        e = dict(env)
        if extra:
            e.update(extra)
        return subprocess.run([str(a) for a in args], cwd=str(cwd), env=e,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, timeout=60)

    def git(cwd, *args):
        p = run(["git", "-c", "core.fsmonitor=false", "-c", "commit.gpgsign=false",
                 "-c", "core.hooksPath=" + os.devnull, "-c", "init.defaultBranch=main", *args], cwd)
        if p.returncode:
            raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr))
        return p.stdout.strip()

    def init(path, commit=True):
        path.mkdir(parents=True, exist_ok=True)
        git(path, "init", "-q")
        if commit:
            (path / "README.md").write_text(path.name + "\n", encoding="utf-8")
            git(path, "add", "README.md")
            git(path, "commit", "-q", "-m", "initial")
        return path

    def commit(path, message):
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", message)

    # AC-1: caller list remains unchanged through 60 symbols and warns above 60.
    for n in (0, 59, 60, 61, 75):
        p = init(tmp / ("callers-%d" % n))
        start = git(p, "rev-parse", "HEAD")
        names = ["symbol_%03d" % i for i in range(n)]
        (p / "defs.py").write_text("".join("def %s():\n    return 1\n" % s for s in names) or "# no symbols\n", encoding="utf-8")
        (p / "uses.py").write_text("".join("%s()\n" % s for s in names), encoding="utf-8")
        commit(p, "change symbols")
        got = run([PY, REPO / "bin/factory-callers", start + "..HEAD"], p)
        shown = min(n, 60)
        lines = got.stdout.splitlines()
        symbols = [l for l in lines if re.match(r"^- symbol_\d+ ", l)]
        expected_symbols = ["- %s (in defs.py): 1 external hit(s)" % s for s in names[:shown]]
        warnings = [l for l in (got.stdout + got.stderr).splitlines() if "WARNING" in l or "truncated" in l]
        check("AC-1: %d symbols exit 0 and print %d capped symbols" % (n, shown),
              got.returncode == 0 and symbols == expected_symbols and ("Symbols checked: %d" % shown) in lines
              and got.stderr == "", got.stdout + got.stderr)
        if n <= 60:
            check("AC-1: %d symbols emit no truncation warning" % n, not warnings, warnings)
        else:
            want = "WARNING: truncated changed symbols (showing 60 of %d); caller list is incomplete. Run with --offset 60." % n
            check("AC-1: %d symbols emit one exact truncation warning" % n, warnings == [want], warnings)
        if BASE is not None and (BASE / "bin/factory-callers").is_file():
            old = run([PY, BASE / "bin/factory-callers", start + "..HEAD"], p)
            without = "".join(l for l in got.stdout.splitlines(keepends=True)
                              if not l.startswith("WARNING: truncated changed symbols "))
            check("AC-1: %d symbols preserve all previous output" % n,
                  got.returncode == old.returncode and without == old.stdout and got.stderr == old.stderr
                  and (n > 60 or got.stdout == old.stdout), got.stdout + old.stdout)
        if n == 61:
            two = run([PY, REPO / "bin/factory-callers", start, "HEAD"], p)
            check("AC-1: two-argument range gives the same deterministic output",
                  two.returncode == 0 and two.stdout == got.stdout and two.stderr == got.stderr, two.stdout + two.stderr)
            bad = run([PY, REPO / "bin/factory-callers", "missing-ref", "HEAD"], p)
            check("AC-1: unknown revision still exits 1", bad.returncode == 1, bad.stderr)

    # AC-2: handoff freshness metadata.
    def fixture(path):
        (path / ".factory/requests").mkdir(parents=True, exist_ok=True)
        (path / ".factory/tasks").mkdir(parents=True, exist_ok=True)
        (path / ".factory/requests/req-1").write_text("LOAD needed\n", encoding="utf-8")
        (path / ".factory/tasks/T-1.md").write_text("Spec: .factory/specs/s1.md\nOWASP: none\n", encoding="utf-8")
        return path

    files = ("to-builder.md", "to-verifier.md")

    def handoff(path, cwd=tmp, extra=None, force=True):
        args = [PY, REPO / "bin/factory_offload.py", "handoff-skeleton", path, "req-1", "T-1", REPO / "bin"]
        if force:
            args.append("--force")
        return run(args, cwd, extra)

    def contents(path):
        result = {}
        for f in files:
            q = path / ".factory/handoff/T-1" / f
            result[f] = q.read_text(encoding="utf-8") if q.is_file() else ""
        return result

    meta_re = re.compile(r"^(Created \(UTC\)|HEAD|Freshness): .*\n", re.M)

    def generate(label, path, head, cwd=tmp, extra=None):
        for f in files:
            q = path / ".factory/handoff/T-1" / f
            if q.exists():
                q.unlink()
        before = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
        result = handoff(path, cwd=cwd, extra=extra)
        after = datetime.datetime.now(datetime.timezone.utc)
        data = contents(path)
        check("AC-2: %s exits 0 cleanly" % label,
              result.returncode == 0 and result.stderr == "", result.stdout + result.stderr)
        for f, text in data.items():
            stamps = re.findall(r"^Created \(UTC\): (.*)$", text, re.M)
            valid = len(stamps) == 1 and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", stamps[0]))
            if valid:
                try:
                    dt = datetime.datetime.strptime(stamps[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
                    valid = before <= dt <= after
                except ValueError:
                    valid = False
            check("AC-2: %s %s has a current UTC timestamp" % (label, f), valid, text)
            check("AC-2: %s %s records HEAD %s" % (label, f, head),
                  re.findall(r"^HEAD: (.*)$", text, re.M) == [head], text)
            notes = re.findall(r"^Freshness: (.*)$", text, re.M)
            check("AC-2: %s %s has one freshness note" % (label, f),
                  notes == ["If HEAD differs, verify the current repository state."], text)
            role = "builder" if f == "to-builder.md" else "verifier"
            expected = [
                "# Handoff to %s (req-1 / T-1)" % role,
                "Spec: .factory/specs/s1.md",
                "Task: .factory/tasks/T-1.md",
                "Understanding: .factory/UNDERSTANDING.md",
            ]
            if role == "builder":
                expected += ["Skills: factory-gate",
                             "Judge skills (add to Skills: above if applicable): concurrency-load (add if lane line said LOAD needed or task touches shared state of a rule)"]
            else:
                expected += ["Skills: factory-gate, rule-properties, diagnosing-bugs, code-review, test-behavior",
                             "Last task: yes", "Load: required"]
            expected_text = "\n".join(expected) + "\n\n## Live thread\n- (orchestrator adds decisions and user answers not in the task file)\n"
            check("AC-2: %s %s preserves existing structure" % (label, f),
                  meta_re.sub("", text) == expected_text and text.find("Freshness: ") < text.find("## Live thread"), text)
        return data

    target = fixture(init(tmp / "target"))
    other = fixture(init(tmp / "other"))
    (other / "extra.txt").write_text("different\n", encoding="utf-8")
    commit(other, "different commit")
    target_head = git(target, "rev-parse", "--short", "HEAD")
    check("AC-2: fixture repositories have different commits", target_head != git(other, "rev-parse", "--short", "HEAD"))

    first = generate("git repository", target, target_head, cwd=other)
    hostile = {
        "GIT_DIR": str(other / ".git"),
        "GIT_WORK_TREE": str(other),
        "GIT_COMMON_DIR": str(other / ".git"),
        "GIT_INDEX_FILE": str(other / ".git/index"),
        "GIT_OBJECT_DIRECTORY": str(other / ".git/objects"),
        "TZ": "Pacific/Honolulu",
    }
    generate("hostile Git environment", target, target_head, cwd=other, extra=hostile)

    edited = target / ".factory/handoff/T-1/to-builder.md"
    edited.write_text(first["to-builder.md"] + "- user decision\n", encoding="utf-8")
    kept = contents(target)
    (target / "next.txt").write_text("next\n", encoding="utf-8")
    commit(target, "next commit")
    result = handoff(target, force=False)
    check("AC-2: existing handoffs are kept without --force",
          result.returncode == 0 and contents(target) == kept and result.stdout.count("kept existing") == 2,
          result.stdout + result.stderr)
    current = git(target, "rev-parse", "--short", "HEAD")
    generate("forced refresh", target, current)

    # Build a linked checkout fixture that shares the target repository.
    linked = tmp / "request-worktree"
    linked.mkdir()
    admin = target / ".git" / "worktrees" / "request-worktree"
    admin.mkdir(parents=True)
    initial = git(target, "rev-parse", "HEAD~1")
    git(target, "branch", "factory/req-1", initial)
    (admin / "HEAD").write_text("ref: refs/heads/factory/req-1\n", encoding="utf-8")
    (admin / "commondir").write_text("../..\n", encoding="utf-8")
    (admin / "gitdir").write_text(str(linked / ".git") + "\n", encoding="utf-8")
    (linked / ".git").write_text("gitdir: " + str(admin) + "\n", encoding="utf-8")
    req = target / ".factory/requests/req-1"
    req.write_text("LOAD needed\nworktree=%s\n" % linked, encoding="utf-8")
    linked_head = git(linked, "rev-parse", "--short", "HEAD")
    check("AC-2: request worktree differs from home HEAD", linked_head != current)
    generate("request worktree", target, linked_head, cwd=other, extra=hostile)
    req.write_text("LOAD needed\nworktree=%s\n" % (tmp / "missing-worktree"), encoding="utf-8")
    generate("missing request worktree", target, "unknown")
    req.write_text("LOAD needed\nworktree=%s\n" % other, encoding="utf-8")
    generate("unrelated request worktree", target, "unknown")
    req.write_text("LOAD needed\n", encoding="utf-8")

    plain = tmp / "plain"
    plain.mkdir()
    fixture(plain)
    generate("outside git", plain, "unknown", cwd=other)
    generate("outside git with hostile environment", plain, "unknown", cwd=other, extra=hostile)

    unborn = fixture(init(tmp / "unborn", commit=False))
    generate("repository without commits", unborn, "unknown", cwd=other)

    real_git = shutil.which("git")
    fakebin = tmp / "fakebin"
    fakebin.mkdir()
    fake = fakebin / "git"
    python = shutil.which("python3.14") or sys.executable

    def make_fake(mode):
        fake.write_text(
            "#!" + python + "\n"
            "import os, sys, time\n"
            "args = sys.argv[1:]\n"
            "mode = " + repr(mode) + "\n"
            "if mode == 'all-fail':\n"
            "    sys.stderr.write('fatal: simulated failure\\n')\n"
            "    sys.exit(128)\n"
            "if args[-3:] == ['rev-parse', '--short', 'HEAD']:\n"
            "    if mode == 'fail':\n"
            "        print('abcdef0')\n"
            "        sys.exit(128)\n"
            "    if mode == 'invalid':\n"
            "        print('not-a-commit')\n"
            "        sys.exit(0)\n"
            "os.execv(" + repr(real_git) + ", [" + repr(real_git) + "] + args)\n",
            encoding="utf-8")
        fake.chmod(0o755)

    fake_env = {"PATH": str(fakebin) + os.pathsep + env.get("PATH", "")}
    for mode in ("fail", "invalid", "all-fail"):
        make_fake(mode)
        generate("git " + mode, target, "unknown", extra=fake_env)

    # Simulate a missing git executable inside the process without changing installed tools.
    wrapper = tmp / "missing_git.py"
    wrapper.write_text(
        "import runpy, subprocess, sys\n"
        "original = subprocess.Popen\n"
        "class MissingGit(original):\n"
        "    def __init__(self, args, *a, **kw):\n"
        "        if isinstance(args, (list, tuple)) and args:\n"
        "            if args[0] == 'git':\n"
        "                raise FileNotFoundError(2, 'No such file or directory', 'git')\n"
        "            if len(args) > 2 and str(args[1]).endswith('/factory-rules'):\n"
        "                code = " + repr(
                    "import runpy, subprocess, sys\n"
                    "o = subprocess.Popen\n"
                    "class P(o):\n"
                    " def __init__(self, args, *a, **kw):\n"
                    "  if isinstance(args, (list, tuple)) and args and args[0] == 'git':\n"
                    "   raise FileNotFoundError(2, 'No such file or directory', 'git')\n"
                    "  super().__init__(args, *a, **kw)\n"
                    "subprocess.Popen = P\n"
                    "sys.argv = sys.argv[1:]\n"
                    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
                ) + "\n"
                "                args = [args[0], '-c', code] + list(args[1:])\n"
        "        super().__init__(args, *a, **kw)\n"
        "subprocess.Popen = MissingGit\n"
        "sys.argv = sys.argv[1:]\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n",
        encoding="utf-8")
    for f in files:
        (target / ".factory/handoff/T-1" / f).unlink(missing_ok=True)
    missing = run([python, wrapper, REPO / "bin/factory_offload.py", "handoff-skeleton",
                   target, "req-1", "T-1", REPO / "bin", "--force"])
    md = contents(target)
    check("AC-2: missing git executable falls back to unknown",
          missing.returncode == 0 and missing.stderr == ""
          and all("HEAD: unknown\n" in t for t in md.values()), missing.stdout + missing.stderr + str(md))

    # Invalid task data in a normal repository must still fail.
    task = target / ".factory/tasks/T-1.md"
    original_task = task.read_text(encoding="utf-8")
    task.write_text("Spec: .factory/specs/s1.md\n", encoding="utf-8")
    invalid = handoff(target)
    check("AC-2: invalid task still fails in a git repository", invalid.returncode != 0 and "Traceback" not in invalid.stderr,
          invalid.stdout + invalid.stderr)
    task.write_text(original_task, encoding="utf-8")

# AC-3: OpenCode agents shrink while effective permissions remain unchanged.
import functools
import json

agents = sorted(p.name for p in (REPO / "opencode/agents-src").glob("*.md"))
base_agents = sorted(p.name for p in ((BASE or REPO) / "opencode/agents-src").glob("*.md"))
check("AC-3: OpenCode agent file list is unchanged", len(agents) == 10 and agents == base_agents, (agents, base_agents))

def load_jsonc(path):
    text = path.read_text(encoding="utf-8")
    return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("//")))

def split_agent(text):
    parts = text.split("---\n", 2)
    lines = [l for l in parts[1].splitlines() if l.startswith("permissions:")]
    if len(lines) != 1:
        raise RuntimeError("expected one permissions line")
    return json.loads(lines[0].split(":", 1)[1]), parts

@functools.lru_cache(maxsize=None)
def glob_rx(pattern):
    p = pattern.replace("\\", "/")
    out = ""
    for c in p:
        if c == "*":
            out += ".*"
        elif c == "?":
            out += "."
        else:
            out += re.escape(c)
    if p.endswith(" .*"):
        out = out[:-len(" .*")] + "( .*)?"
    return re.compile("^" + out + "$", re.S)

def gm(pattern, value):
    return glob_rx(pattern).match(value.replace("\\", "/")) is not None

def effective(perms, policies, action, value):
    result = "ask"
    for r in perms:
        if gm(r["action"], action) and gm(r["resource"], value):
            result = r["effect"]
    last = None
    for p in policies:
        if p["action"] == "tool.use" and gm(p["resource"], action + ":" + value):
            last = p
    if last is not None and last["effect"] == "deny":
        result = "deny"
    return result

base_cfg = load_jsonc((BASE or REPO) / "opencode/factory.jsonc")
new_cfg = load_jsonc(REPO / "opencode/factory.jsonc")
base_tmpl = load_jsonc((BASE or REPO) / "opencode/factory-repo.jsonc.tmpl")
new_tmpl = load_jsonc(REPO / "opencode/factory-repo.jsonc.tmpl")
check("AC-3: source and generated repository policies agree", new_cfg["policies"] == new_tmpl["policies"])
sec_pols = [
    {"action": "tool.use", "resource": "edit:.factory/security.txt", "effect": "deny"},
    {"action": "tool.use", "resource": "edit:*.factory/security.txt", "effect": "deny"},
    {"action": "tool.use", "resource": "shell:*security.txt*", "effect": "deny"},
]
filtered_pols = [r for r in new_cfg["policies"] if r not in sec_pols]
check("AC-3: existing repository policies and their order are retained (+ 3 approved .factory/security.txt denies)",
      (BASE is None or filtered_pols[:len(base_cfg["policies"])] == base_cfg["policies"])
      and all(r in new_cfg["policies"] for r in sec_pols)
      and base_tmpl["policies"] == base_cfg["policies"])

sys.path.insert(0, str(REPO / "bin"))
import factory_render

layouts = [
    ("default-home", os.path.expanduser("~/factory-kit")),
    ("nested-home", os.path.expanduser("~/tools/sf-4.6")),
    ("system-opt", "/opt/software-factory-4.6"),
]

def relocate(text, kit):
    return factory_render.relocate_body(text, kit)

# Approved verifier acceptance-test exemption: require the exact additional prompt text.
scope_prompt_changes_sec = {
    "factory-verifier.md": [(
        '5a. Smoke and workflows (only when to-verifier.md says "Last task: yes"). Run factory-workflows run --base <start> once on HEAD (if .factory/workflows.json is absent or 0 match, it exits 0 and skips; any FAIL blocks PASS).',
        '5a. Smoke and workflows (only when to-verifier.md says "Last task: yes"). Run factory-workflows run --base <base> once on HEAD (use <request_base> from .factory/REQUEST on a continued branch; if .factory/workflows.json is absent or 0 match, it exits 0 and skips; any FAIL blocks PASS). Run factory-security --final once on HEAD and resolve any pending rows in .factory/checks/threat-lite.md before the verdict.',
    ), (
        'run factory-issue origin <file> <line>',
        'run factory-issue origin <file:line>',
    )],
    "factory-builder.md": [(
        'run factory-issue origin <file> <line>',
        'run factory-issue origin <file:line>',
    )],
    "factory-builder-strong.md": [(
        'run factory-issue origin <file> <line>',
        'run factory-issue origin <file:line>',
    )],
    "factory-orchestrator.md": [(
        'that they must approve), dependency findings (osv-scanner, grype), and PRE findings (not from',
        'that they must approve), lower-severity or PRE dependency findings (osv-scanner, grype; NEW HIGH or CRITICAL dependency findings FAIL), and PRE findings (not from',
    )],
}
scope_prompt_changes = {'factory-verifier.md': [('4. Load code-review. Inputs: fixed point <start> (git diff <start>..HEAD; git diff <base>...HEAD for regression context; skip issue tracker), spec (.factory/tasks/<T>.md and .factory/specs/), standards (~/factory-kit/standards/coding-standards.md plus repo files named by skill). Run both axes as factory-reviewer subagents (only subagent you may start). Brief format: line 1 "code-review axis: Standards" or "...: Spec", line 2 "Worktree: <pwd>", line 3 "Task diff: <start>..HEAD", line 4 "Checks: .factory/checks/last.txt" (reviewers only read and skip checked items). Copy ## Standards and ## Spec into Findings. Missing/wrong AC in Spec is CHANGES; standards smells are low unless breaking a documented rule.\n', '4. Load code-review. Inputs: fixed point <start> (git diff <start>..HEAD; git diff <base>...HEAD for regression context; skip issue tracker), spec (.factory/tasks/<T>.md and .factory/specs/), standards (~/factory-kit/standards/coding-standards.md plus repo files named by skill). Run both axes as factory-reviewer subagents (only subagent you may start). Brief format: line 1 "code-review axis: Standards" or "...: Spec", line 2 "Worktree: <pwd>", line 3 "Task diff: <start>..HEAD", line 4 "Checks: .factory/checks/last.txt" (reviewers only read and skip checked items). Copy ## Standards and ## Spec into Findings. Missing/wrong AC in Spec is CHANGES; standards smells are low unless breaking a documented rule. Validated commits with the trailer Factory-Role: verifier (the verifier\'s own acceptance and OWASP abuse-case tests, which change only allowed acceptance test files) are part of verification and must not be flagged as builder scope creep, Spec mismatches, or "Surgical changes" violations. Include this rule in each review brief.\n'), ('5a. Smoke and workflows (only when to-verifier.md says "Last task: yes"). Run factory-workflows run --base <start> once on HEAD (if .factory/workflows.json is absent or 0 match, it exits 0 and skips; any FAIL blocks PASS). If .factory/notes.md "## Smoke" has an allowed command, run once on HEAD; else write "Not verified: no run of the real artifact (<reason>)". Report out-of-scope code in <start>..HEAD as a finding (earlier tasks are not out of scope).\n', '5a. Smoke and workflows (only when to-verifier.md says "Last task: yes"). Run factory-workflows run --base <start> once on HEAD (if .factory/workflows.json is absent or 0 match, it exits 0 and skips; any FAIL blocks PASS). If .factory/notes.md "## Smoke" has an allowed command, run once on HEAD; else write "Not verified: no run of the real artifact (<reason>)". Report out-of-scope code in <start>..HEAD as a finding (earlier tasks are not out of scope). Validated commits with the trailer Factory-Role: verifier (the verifier\'s own acceptance and OWASP abuse-case tests, which change only allowed acceptance test files) are part of verification and must not be flagged as builder scope creep, Spec mismatches, or "Surgical changes" violations.\n')], 'factory-reviewer.md': [('Report only what a linter cannot catch. Read .factory/checks/last.txt: report nothing\n', 'Validated commits with the trailer Factory-Role: verifier (the verifier\'s own acceptance and OWASP abuse-case tests, which change only allowed acceptance test files) are part of verification and must not be flagged as builder scope creep, Spec mismatches, or "Surgical changes" violations.\nFind these commits with: git log --format=\'%h %(trailers:key=Factory-Role,valueonly=true)\' <start>..HEAD.\nA mention in the commit body is not a trailer. A commit that changes any non-test file is not exempt.\nReport only what a linter cannot catch. Read .factory/checks/last.txt: report nothing\n')], 'factory-review-rules.md': [('- Business rules (version 4.0): the brief can list rules of business-rules/RULES.md. Report\n', '- Validated commits with the trailer Factory-Role: verifier (the verifier\'s own acceptance and OWASP abuse-case tests, which change only allowed acceptance test files) are part of verification and must not be flagged as builder scope creep, Spec mismatches, or "Surgical changes" violations. Use the validated verifier commits listed in the brief.\n- Business rules (version 4.0): the brief can list rules of business-rules/RULES.md. Report\n')]}

all_removed = set()
for name in agents:
    old_text = ((BASE or REPO) / "opencode/agents-src" / name).read_text(encoding="utf-8")
    new_text = (REPO / "opencode/agents-src" / name).read_text(encoding="utf-8")
    old_perms, old_parts = split_agent(old_text)
    new_perms, new_parts = split_agent(new_text)
    old_other = [l for l in old_parts[1].splitlines() if not l.startswith("permissions:")]
    new_other = [l for l in new_parts[1].splitlines() if not l.startswith("permissions:")]
    key = lambda r: (r["action"], r["resource"], r["effect"])
    new_keys = {key(r) for r in new_perms}
    removed = [r for r in old_perms if key(r) not in new_keys]
    all_removed.update((r["action"], r["resource"]) for r in removed)

    expected_prompt = old_parts[2]
    if BASE is not None:
        if name == "factory-verifier.md":
            expected_prompt = expected_prompt.replace('c) factory-gate full stops on first FAIL stage and prints "SKIP <stage>: fail fast after FAIL in <stage>". Copy each SKIP line under "Not verified".', 'c) factory-gate full stops on first FAIL stage and prints "SKIP <stage>: fail fast after FAIL in <stage>", and smart mode prints "SKIP <step> (reason: ...)" for provably unchanged stacks or non-code diffs (final task runs --all unless the full request diff is strictly docs-only or static-assets). Copy each SKIP line under "Not verified".', 1)
            expected_prompt = expected_prompt.replace('For Blast: yes tasks, run factory-callers <base> <head> to list callers of changed public functions.', 'For Blast: yes tasks, run factory-callers <base> <head> to list callers of changed public functions. If factory-callers warns that changed symbols were truncated, run factory-callers --offset 60 <base> <head> and increase the offset by 60 until you check all changed public symbols, or search the remaining public symbols with grep or rg, and record any unchecked symbols in the verdict.', 1)
        for before_text, after_text in scope_prompt_changes.get(name, []) + scope_prompt_changes_sec.get(name, []):
            assert expected_prompt.count(before_text) == 1
            expected_prompt = expected_prompt.replace(before_text, after_text, 1)
    check("AC-3: %s preserves prompt, metadata, and remaining permission order" % name,
          expected_prompt == new_parts[2] and old_other == new_other
          and (BASE is None or [r for r in old_perms if key(r) in new_keys] == [r for r in new_perms if not ((name == "factory-verifier.md" and r["action"] == "shell" and r["effect"] == "allow" and r["resource"] in ("factory-security --final", "factory-security --threat-lite", "factory-standalone exec factory-gate full --all", "factory-standalone exec factory-gate full --no-smart", "~/factory-kit/bin/factory-standalone exec factory-gate full --all", "~/factory-kit/bin/factory-standalone exec factory-gate full --no-smart")) or (name in ("factory-orchestrator.md", "factory-planner.md") and r["action"] == "shell" and r["resource"].startswith("factory-continue ")))])
          and stat.S_IMODE(((BASE or REPO) / "opencode/agents-src" / name).stat().st_mode)
          == stat.S_IMODE((REPO / "opencode/agents-src" / name).stat().st_mode))

    line = [l for l in new_parts[1].splitlines() if l.startswith("permissions:")][0]
    check("AC-3: %s has canonical permissions and no leading-wildcard shell allow" % name,
          line == "permissions: " + json.dumps(new_perms, separators=(",", ":"))
          and not any(r["action"] == "shell" and r["effect"] == "allow" and r["resource"].startswith("*")
                      for r in new_perms))

    uncovered = []
    for r in removed:
        covered = False
        for policies in (new_cfg["policies"], new_tmpl["policies"]):
            last = None
            # An exact deny at the end of matching policies is sufficient only if no later policy overrides it.
            resource = r["action"] + ":" + r["resource"]
            exact = [i for i, p in enumerate(policies)
                     if p["action"] == "tool.use" and p["resource"] == resource and p["effect"] == "deny"]
            if not exact or any(p["action"] == "tool.use" and p["effect"] != "deny" for p in policies[exact[-1] + 1:]):
                covered = False
                break
            covered = True
        if r["effect"] != "deny" or not covered:
            uncovered.append(r)
    check("AC-3: %s removes only deny rules enforced by repository policies" % name,
          (BASE is None or bool(removed)) and not uncovered, uncovered)

    if name != "factory-orchestrator.md":
        sizes_ok = True
        details = []
        for layout, kit in layouts:
            for kind, before, after in (
                ("raw", old_text, new_text),
                ("rendered", relocate(old_text, kit), relocate(new_text, kit)),
            ):
                b, a = len(before.encode("utf-8")), len(after.encode("utf-8"))
                details.append((layout, kind, b, a))
                if not ((BASE is None or a <= b - 8192) and a < 57344):
                    sizes_ok = False
        check("AC-3: %s saves at least 8192 bytes and stays below 57344 bytes" % name, sizes_ok, details)

    mismatches = []
    comparisons = 0
    for layout, kit in layouts:
        op, _ = split_agent(relocate(old_text, kit))
        np, _ = split_agent(relocate(new_text, kit))
        bp = json.loads(relocate(json.dumps(base_tmpl["policies"], ensure_ascii=False), kit))
        npol = json.loads(relocate(json.dumps(new_tmpl["policies"], ensure_ascii=False), kit))
        cases = set()
        for r in old_perms + np:
            pat = r["resource"]
            for fill in ("", "x"):
                cases.add((r["action"], pat.replace("*", fill).replace("?", "x")))
        for action in ("shell", "edit", "read"):
            old_a = [r for r in op if gm(r["action"], action)]
            new_a = [r for r in np if gm(r["action"], action)]
            bp_a = [p for p in bp if p["resource"].startswith(action + ":") or p["resource"].startswith("*")]
            np_a = [p for p in npol if p["resource"].startswith(action + ":") or p["resource"].startswith("*")]
            for a, value in sorted(cases):
                if a != action:
                    continue
                before = effective(old_a, bp_a, action, value)
                after = effective(new_a, np_a, action, value)
                comparisons += 1
                if before != after:
                    if not ((name == "factory-verifier.md" and action == "shell" and (value in ("factory-security --final", "factory-security --threat-lite", "factory-standalone exec factory-gate full --all", "factory-standalone exec factory-gate full --no-smart", "~/factory-kit/bin/factory-standalone exec factory-gate full --all", "~/factory-kit/bin/factory-standalone exec factory-gate full --no-smart") or value.endswith("factory-standalone exec factory-gate full --all") or value.endswith("factory-standalone exec factory-gate full --no-smart")) and before == "ask" and after == "allow") or (name in ("factory-orchestrator.md", "factory-planner.md") and action == "shell" and value.startswith("factory-continue "))):
                        mismatches.append((layout, action, value, before, after))
    check("AC-3: %s preserves effective allow, ask, and deny decisions in 3 layouts (%d cases)" % (name, comparisons),
          comparisons > 0 and not mismatches, mismatches[:10])

    # Custom permissions must remain at the same boundary as before the move.
    merge_data = json.loads((REPO / "opencode/permission-merge.json").read_text(encoding="utf-8"))
    old_merge = json.loads(((BASE or REPO) / "opencode/permission-merge.json").read_text(encoding="utf-8"))
    extra = {name: [{"action": "shell", "resource": "echo custom-policy-check", "effect": "allow"}]}
    old_tail = int(old_merge["tail"])
    new_tail = int(merge_data.get("opencode_agent_tails", {}).get(name, merge_data["tail"]))
    old_merged, _ = split_agent(factory_render.merge_extra_permissions("opencode/agents/" + name, old_text, extra, old_tail))
    new_merged, _ = split_agent(factory_render.merge_extra_permissions("opencode/agents/" + name, new_text, extra, new_tail))
    check("AC-3: %s preserves the custom permission insertion boundary" % name,
          BASE is None or [r for r in old_merged if key(r) in new_keys or r["resource"] == "echo custom-policy-check"] == [r for r in new_merged if not ((name == "factory-verifier.md" and r["action"] == "shell" and r["effect"] == "allow" and r["resource"] in ("factory-security --final", "factory-security --threat-lite", "factory-standalone exec factory-gate full --all", "factory-standalone exec factory-gate full --no-smart", "~/factory-kit/bin/factory-standalone exec factory-gate full --all", "~/factory-kit/bin/factory-standalone exec factory-gate full --no-smart")) or (name in ("factory-orchestrator.md", "factory-planner.md") and r["action"] == "shell" and r["resource"].startswith("factory-continue ")))])

# Check the renderer itself selects the per-agent merge boundary.
with tempfile.TemporaryDirectory(prefix="sf47-policy-render-", dir="/tmp") as td:
    extra = {name: [{"action": "shell", "resource": "echo custom-policy-check", "effect": "allow"}] for name in agents}
    (pathlib.Path(td) / "extra-permissions.json").write_text(json.dumps(extra), encoding="utf-8")
    rendered = factory_render.compute_rendered_files(str(REPO), td, {"agents": {}})
    merge_data = json.loads((REPO / "opencode/permission-merge.json").read_text(encoding="utf-8"))
    boundary_ok = True
    for name in agents:
        perms, _ = split_agent(rendered["opencode/agents/" + name])
        positions = [i for i, r in enumerate(perms) if r["resource"] == "echo custom-policy-check"]
        want = int(merge_data.get("opencode_agent_tails", {}).get(name, -1))
        if len(positions) != 1 or len(perms) - positions[0] - 1 != want:
            boundary_ok = False
    check("AC-3: renderer uses the preserved merge boundary for every agent", boundary_ok)

# The global plugin preserves moved deny rules when no repository policy is loaded.
node_test = r"""
import fs from "fs";
import {pathToFileURL} from "url";
const input=JSON.parse(fs.readFileSync(0,"utf8"));
const plugin=(await import(pathToFileURL(input.plugin).href)).default;
let hook;
let sessionAgent;
await plugin.setup({
 shell:{hook:async()=>{}},
 permission:{hook:async(name,fn)=>{if(name==="evaluate")hook=fn;}},
 session:{get:async()=>({agent:sessionAgent})}
});
if(!hook) throw new Error("permission hook missing");
const out=[];
for(const c of input.cases){
 sessionAgent=c.agent;
 const e={sessionID:"s",action:c.action,resources:[c.resource],effect:c.effect};
 if(!c.implicit)e.agent=c.agent;
 await hook(e);
 out.push(e.effect);
}
process.stdout.write(JSON.stringify(out));
"""
with tempfile.TemporaryDirectory(prefix="sf47-global-plugin-", dir="/tmp") as td:
    link = pathlib.Path(td) / "factory-path.js"
    link.symlink_to(REPO / "opencode/plugins/factory-path.js")
    moved = json.loads((REPO / "opencode/permission-merge.json").read_text())["moved_to_repo_policies"]
    plugin_cases = []
    expected = []
    for name in agents:
        agent = name[:-3]
        for action, resource, _ in moved:
            value = resource.replace("*", "x").replace("?", "x")
            for implicit in (False, True):
                plugin_cases.append({"agent": agent, "action": action, "resource": value,
                                     "effect": "allow", "implicit": implicit})
                expected.append("deny")
        for effect in ("allow", "ask", "deny"):
            plugin_cases.append({"agent": agent, "action": "shell", "resource": "echo hello", "effect": effect})
            expected.append(effect)
    for agent in ("plan", "build"):
        for effect in ("allow", "ask", "deny"):
            plugin_cases.append({"agent": agent, "action": "edit", "resource": "x.env", "effect": effect})
            expected.append(effect)
    node = shutil.which("node")
    result = None
    if node:
        result = subprocess.run([node, "--input-type=module", "-e", node_test],
                                input=json.dumps({"plugin": str(link), "cases": plugin_cases}),
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    actual_effects = json.loads(result.stdout) if result is not None and result.returncode == 0 else None
    check("AC-3: global plugin preserves moved deny rules without changing other decisions (%d cases)" % len(plugin_cases),
          actual_effects == expected,
          "node is unavailable" if result is None else result.stderr or [
              (c, x, y) for c, x, y in zip(plugin_cases, expected, actual_effects or []) if x != y][:10])

base_pi = json.loads(((BASE or REPO) / "pi/policy-template.json").read_text(encoding="utf-8"))
new_pi = json.loads((REPO / "pi/policy-template.json").read_text(encoding="utf-8"))
sec_pi_ok = (
    ".factory/security.txt" in new_pi.get("edit_protected_control_plane", [])
    and "*.factory/security.txt" in new_pi.get("edit_protected_control_plane", [])
    and "*security.txt*" in new_pi.get("hard_policies", {}).get("shell", [])
    and ".factory/security.txt" in new_pi.get("hard_policies", {}).get("edit", [])
    and any(r.get("resource") == "factory-security --final" and r.get("effect") == "allow"
            for r in new_pi.get("agents", {}).get("factory-verifier", {}).get("permissions", []))
)
check("AC-3: Pi policy retains all original agent rules and hard policies (+ approved security-tools rules)",
      sec_pi_ok and set(base_pi.get("agents", {})) == set(new_pi.get("agents", {})))

# AC-4: manifest and zip integrity, read-only.
def parse_manifest(data):
    entries = {}
    for line in data.decode("utf-8").splitlines():
        digest, rel = line.split("  ", 1)
        if rel in entries:
            raise RuntimeError("duplicate manifest entry: " + rel)
        entries[rel] = digest
    return entries

manifest = parse_manifest(manifest_before)
base_manifest = parse_manifest(((BASE or REPO) / "MANIFEST.sha256").read_bytes())
check("AC-4: manifest contains 214 files", len(manifest) == 214 and (BASE is None or set(manifest) >= set(base_manifest)), len(manifest))
bad = [rel for rel, digest in manifest.items()
       if not (REPO / rel).is_file() or sha((REPO / rel).read_bytes()) != digest]
check("AC-4: manifest hashes match repository files", not bad, bad)
changed = {rel for rel in manifest if manifest[rel] != base_manifest.get(rel)}
required_changes = {"bin/factory-callers", "bin/factory_offload.py", "tools/gen.py"} | {"opencode/agents-src/" + n for n in agents}
allowed_changes = required_changes | {
    "opencode/plugins/factory-path.js", "tools/gen_pi.py", "bin/factory_render.py", "bin/factory_setup.py",
    "opencode/factory.jsonc", "opencode/factory-repo.jsonc.tmpl",
    "opencode/permission-merge.json", "pi/policy-template.json",
}
# The verifier prompt now includes the approved truncation rule.
allowed_changes.add("opencode/agents-src/factory-verifier.md")
# Approved verifier scope fix.
allowed_changes.update({
    "bin/factory-review", "bin/factory-checks", "bin/factory-verifier-commit",
    "bin/factory-security", "bin/factory-integrity", "bin/factory_threat_lite.py",
    "standards/coding-standards.md",
    "opencode/agents-src/factory-reviewer.md", "opencode/agents-src/factory-review-rules.md",
    "opencode/agents-src/factory-orchestrator.md",
    "bin/factory-state", "bin/factory-run", "bin/factory-issue",
    "pi/extensions/factory/policy.ts",
    "bin/factory_diff_classify.py", "bin/factory-gate", "bin/factory-standalone", "standards/factory-rules.md",
})
check("AC-4: only the specified Python files and policy files changed",
      BASE is None or (required_changes <= changed and changed <= allowed_changes), sorted(changed))
actual = set()
caches = []
for dp, dns, fns in os.walk(REPO):
    dns[:] = [d for d in dns if d != ".git"]
    for d in dns:
        if d == "__pycache__":
            caches.append(str(pathlib.Path(dp) / d))
    for fn in fns:
        rel = str((pathlib.Path(dp) / fn).relative_to(REPO))
        if fn.endswith(".pyc"):
            caches.append(rel)
        if rel != "MANIFEST.sha256":
            actual.add(rel)
check("AC-4: manifest lists every repository file", actual == set(manifest), sorted(actual ^ set(manifest)))
check("AC-4: repository contains no Python cache files", not caches, caches)

if not ZIP.is_file():
    check("AC-4: release zip exists", False, str(ZIP))
else:
    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        top = "software-factory-4.7/"
        expected = {top + rel for rel in manifest} | {top + "MANIFEST.sha256"}
        check("AC-4: zip has exactly 215 expected entries",
              len(names) == 215 and len(set(names)) == len(names) and set(names) == expected)
        check("AC-4: zip CRC check passes", z.testzip() is None)
        mismatches = []
        for rel in list(manifest) + ["MANIFEST.sha256"]:
            name = top + rel
            if name not in names:
                mismatches.append(rel)
                continue
            info = z.getinfo(name)
            data = z.read(name)
            mode = (info.external_attr >> 16) & 0o777
            executable = rel in ("install", "hooks/dispatch", "tools/build-release-zip.py", "tools/gen_pi.py") or rel.startswith("bin/") or rel.startswith("hooks/") or (REPO / rel).read_bytes()[:2] == b"#!"
            if data != (REPO / rel).read_bytes() or mode != (0o755 if executable else 0o644):
                mismatches.append(rel)
        check("AC-4: zip contents and modes match the repository", not mismatches, mismatches)

check("AC-4: manifest is unchanged after tests", (REPO / "MANIFEST.sha256").read_bytes() == manifest_before)
print("test-callers-handoff.sh: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
PYEOF

