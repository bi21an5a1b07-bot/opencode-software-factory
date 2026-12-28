#!/usr/bin/env bash
# Regression tests for verifier acceptance-test exemptions in review and task-size checks.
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
import functools
import hashlib
import json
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

with tempfile.TemporaryDirectory(prefix="sf47-verifier-scope-fix-", dir="/tmp") as td:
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



    counter = 0
    VERIFIER = "T-1: acceptance tests\n\nFactory-Role: verifier\n"

    def write(p, rel, n, prefix="value"):
        f = p / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join("%s_%d = %d\n" % (prefix, i, i) for i in range(n)), encoding="utf-8")

    def save(p, message):
        git(p, "add", "-A")
        msg = tmp / "message.txt"
        msg.write_bytes(message.encode("utf-8"))
        git(p, "commit", "-q", "--cleanup=verbatim", "-F", str(msg))
        return git(p, "rev-parse", "HEAD")

    def fixture(builder=10):
        global counter
        counter += 1
        p = init(tmp / ("case-%d" % counter), commit=False)
        write(p, "src/app.py", 1)
        write(p, "src/old.py", 3)
        git(p, "add", "-A")
        git(p, "commit", "-q", "-m", "initial")
        start = git(p, "rev-parse", "HEAD")
        git(p, "checkout", "-q", "-b", "factory/req")
        git(p, "config", "user.name", "Factory Test")
        git(p, "config", "user.email", "factory-test@example.invalid")
        git(p, "config", "commit.gpgsign", "false")
        (p / ".git/info/exclude").write_text(".factory/\n", encoding="utf-8")
        (p / ".factory/requests").mkdir(parents=True)
        (p / ".factory/locks").mkdir(parents=True)
        (p / ".git/factory-homes").mkdir()
        (p / ".git/factory-homes/req").write_text(str(p) + "\n", encoding="utf-8")
        (p / ".factory/requests/req").write_text(
            "branch=factory/req\nupstream=main\nremote=origin\ntaskstart_T-1=%s\n" % start, encoding="utf-8")
        (p / ".factory/locks/req").write_text("T-1 build\n", encoding="utf-8")
        git(p, "config", "factory.main", str(p))
        git(p, "remote", "add", "origin", str(p))
        if builder:
            write(p, "src/builder.py", builder)
            save(p, "T-1: implement change\n")
        return p, start

    def size(p, label, status, count=None):
        r = run([PY, REPO / "bin/factory-checks", "--json"], p)
        try:
            data = json.loads(r.stdout)
            item = next(c for c in data["checks"] if c.get("layer") == "size")
        except Exception:
            check(label, False, r.stdout + r.stderr)
            return
        detail = item.get("detail", "")
        good = item.get("status") == status
        if count is not None:
            good = good and ("T-1 has %d changed lines" % count) in detail
        if status == "FAIL":
            good = good and r.returncode == 1
        check(label, good, r.stdout + r.stderr)

    def record(p, *shas):
        with open(p / ".factory/requests/req", "a", encoding="utf-8") as f:
            f.write("verifier_shas=" + ",".join(shas) + "\n")

    # AC-3: NF-12 committed changes.
    p, start = fixture(250)
    size(p, "AC-3: builder change of exactly 250 lines passes", "OK", 250)

    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 150)
    write(p, "tests/acceptance/test_abuse_a01.py", 150)
    v = run([PY, REPO / "bin/factory-verifier-commit", "T-1"], p)
    check("AC-3: factory-verifier-commit creates acceptance and OWASP test commit",
          v.returncode == 0 and git(p, "log", "-1", "--format=%(trailers:key=Factory-Role,valueonly=true)") == "verifier",
          v.stdout + v.stderr)
    size(p, "AC-3: validated verifier tests do not count toward NF-12", "OK", 10)
    write(p, "pkg/test_acceptance_fix.py", 20)
    v = run([PY, REPO / "bin/factory-verifier-commit", "T-1", "--fix"], p)
    check("AC-3: factory-verifier-commit creates a fix commit", v.returncode == 0, v.stdout + v.stderr)
    size(p, "AC-3: multiple validated verifier commits are excluded", "OK", 10)

    p, start = fixture(251)
    size(p, "AC-3: builder change above 250 lines fails without verifier commit", "FAIL", 251)
    write(p, "tests/acceptance/test_ac_1.py", 300)
    save(p, VERIFIER)
    size(p, "AC-3: builder change above 250 lines fails with verifier commit", "FAIL", 251)

    p, start = fixture(10)
    write(p, "src/app.py", 301)
    save(p, VERIFIER)
    size(p, "AC-3: forged verifier commit touching product code is counted", "FAIL", 310)

    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 300)
    write(p, "src/mixed.py", 1)
    mixed = save(p, VERIFIER)
    size(p, "AC-3: mixed verifier commit counts all its lines", "FAIL", 311)
    record(p, mixed)
    size(p, "AC-3: recorded mixed verifier commit is still counted", "FAIL", 311)

    forged_messages = [
        ("body mention", "T-1: tests\n\nFactory-Role: verifier\n\nThis is the final paragraph.\n"),
        ("inline mention", "T-1: tests\n\nThe message mentions Factory-Role: verifier here.\n"),
        ("subject only", "Factory-Role: verifier\n"),
        ("wrong value", "T-1: tests\n\nFactory-Role: Verifier\n"),
        ("conflicting trailers", "T-1: tests\n\nFactory-Role: verifier\nFactory-Role: builder\n"),
        ("no trailer", "T-1: tests\n"),
    ]
    for label, message in forged_messages:
        p, start = fixture(10)
        write(p, "tests/acceptance/test_ac_1.py", 300)
        save(p, message)
        size(p, "AC-3: %s does not exempt test changes" % label, "FAIL", 310)

    for label, rel in [
        ("ordinary unit test", "tests/test_unit.py"),
        ("protected factory file", ".factory/acceptance/test_ac_1.py"),
        ("denied git file", "tests/acceptance/.gitattributes"),
        ("configuration file", "tests/config.json"),
        ("tool cache file", "tests/acceptance/__pycache__/cached.txt"),
    ]:
        p, start = fixture(10)
        write(p, "tests/acceptance/test_ac_1.py", 300)
        write(p, rel, 1)
        git(p, "add", "-f", rel)
        save(p, VERIFIER)
        size(p, "AC-3: verifier commit touching %s is counted" % label, "FAIL", 310 if rel.startswith(".factory/") else 311)

    p, start = fixture(10)
    (p / ".factory/protected-paths.txt").write_text("tests/acceptance/protected.py\n", encoding="utf-8")
    write(p, "tests/acceptance/protected.py", 300)
    save(p, VERIFIER)
    size(p, "AC-3: user protected path prevents exemption", "FAIL", 310)

    p, start = fixture(10)
    (p / "tests/acceptance").mkdir(parents=True)
    git(p, "mv", "src/old.py", "tests/acceptance/moved.py")
    write(p, "tests/acceptance/test_ac_1.py", 300)
    save(p, VERIFIER)
    size(p, "AC-3: rename from product path prevents exemption", "FAIL", 310)

    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 300)
    os.symlink("../../src/app.py", p / "tests/acceptance/link.py")
    save(p, VERIFIER)
    size(p, "AC-3: symlink prevents exemption", "FAIL", 311)

    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 300)
    s = save(p, VERIFIER)
    record(p, s)
    size(p, "AC-3: recorded validated verifier commit is excluded", "OK", 10)
    git(p, "rm", "-q", "tests/acceptance/test_ac_1.py")
    save(p, "T-1: remove tests\n")
    size(p, "AC-3: builder deletion of verifier tests is counted", "FAIL", 310)

    p, start = fixture(10)
    write(p, "src/active.py", 300)
    save(p, "T-1: change during verification\n")
    (p / ".factory/locks/req").write_text("T-1 verify\n", encoding="utf-8")
    with open(p / ".factory/requests/req", "a", encoding="utf-8") as f:
        f.write("runstart=%s\n" % start)
    size(p, "AC-3: active verification does not exempt product changes", "FAIL", 310)

    # AC-4: uncommitted changes.
    for mode in ("staged", "unstaged", "untracked"):
        p, start = fixture(10)
        write(p, "tests/acceptance/test_ac_1.py", 300)
        save(p, VERIFIER)
        if mode == "untracked":
            write(p, "src/pending.py", 241)
        else:
            write(p, "tests/acceptance/test_ac_1.py", 300 + 241)
            if mode == "staged":
                git(p, "add", "tests/acceptance/test_ac_1.py")
        size(p, "AC-4: %s builder changes are counted after a verifier commit" % mode, "FAIL", 251)

    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 300)
    save(p, VERIFIER)
    write(p, "src/pending.py", 20)
    git(p, "add", "src/pending.py")
    size(p, "AC-4: small staged change is counted once", "OK", 30)
    write(p, "src/pending.py", 25)
    size(p, "AC-4: staged and later unstaged changes use the current working tree", "OK", 35)

    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 300)
    (p / ".factory/locks/req").write_text("T-1 verify\n", encoding="utf-8")
    with open(p / ".factory/requests/req", "a", encoding="utf-8") as f:
        f.write("runstart=%s\n" % git(p, "rev-parse", "HEAD"))
    size(p, "AC-4: pending acceptance tests during active verification are excluded", "OK", 10)
    write(p, "src/pending.py", 5)
    size(p, "AC-4: pending mixed changes during active verification are counted", "FAIL", 315)

    # AC-1: actual factory-review brief.
    p, start = fixture(10)
    write(p, "tests/acceptance/test_ac_1.py", 20)
    valid = save(p, VERIFIER)
    write(p, "src/forged.py", 5)
    forged = save(p, VERIFIER)
    write(p, "tests/acceptance/test_body.py", 5)
    body = save(p, "T-1: tests\n\nFactory-Role: verifier\n\nEnd of message.\n")
    head = git(p, "rev-parse", "HEAD")
    git(p, "notes", "--ref=factory", "add", "-m", "Verdict: APPROVE\nSHA: " + head, head)
    fakebin = tmp / "fakebin"
    fakebin.mkdir()
    wt = fakebin / "wt"
    wt.write_text("#!/usr/bin/env python3\nimport json, os\nprint(json.dumps({'items':[{'branch':'factory/req','worktree':{'path':os.environ['TEST_WT']}}]}))\n",
                  encoding="utf-8")
    wt.chmod(0o755)

    def brief(p):
        return run([REPO / "bin/factory-review", "req", "--brief", "rules-b"], p,
                   {"PATH": str(fakebin) + os.pathsep + env.get("PATH", ""), "TEST_WT": str(p), "FACTORY_PROOF": "0"})

    r = brief(p)
    text = r.stdout
    check("AC-1: factory-review emits the rules-b brief", r.returncode == 0 and "rule: surgical changes" in text,
          r.stdout + r.stderr)
    listing = next((l for l in text.splitlines() if l.startswith("Validated verifier commits:")), "")
    check("AC-1: rules-b lists only the validated verifier commit",
          valid in listing and forged not in listing and body not in listing, text)
    check("AC-1: rules-b exempts verifier acceptance and OWASP tests from scope findings",
          all(s in text for s in ("Factory-Role: verifier", "acceptance", "OWASP", "Surgical changes",
                                  "out-of-scope", "GLOSSARY.md", "GLOSSARY-MAP.md", "docs/adr/*.md")), text)
    check("AC-1: rules-b rejects forged verifier commits",
          "Only the listed commits are exempt" in text and "non-test" in text, text)
    command = "git log --format='%h %(trailers:key=Factory-Role,valueonly=true)' " + start + ".." + head
    check("AC-1: rules-b gives deterministic trailer command", command in text, text)
    if command in text:
        import shlex
        out = run(shlex.split(command), p)
        check("AC-1: trailer command runs and shows verifier trailers",
              out.returncode == 0 and valid[:7] in out.stdout and "verifier" in out.stdout, out.stdout + out.stderr)

    p2, _ = fixture(10)
    write(p2, "src/forged.py", 5)
    save(p2, VERIFIER)
    h2 = git(p2, "rev-parse", "HEAD")
    git(p2, "notes", "--ref=factory", "add", "-m", "Verdict: APPROVE\nSHA: " + h2, h2)
    r2 = brief(p2)
    check("AC-1: rules-b reports no exemption when only forged commits exist",
          r2.returncode == 0 and "Validated verifier commits: none" in r2.stdout, r2.stdout + r2.stderr)

    # AC-2: rendered prompts and sizes.
    cfg_dir = user / ".config" / "factory"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "models.json").write_text(json.dumps({"agents": {
        "orchestrator": "provider/gemini-4-hydrogen", "planner": "provider/gemini-4-neon",
        "builder": "provider/gemini-4-hydrogen", "builder-strong": "provider/gemini-4-hydrogen",
        "verifier": "provider/gpt-5.6-luna", "reviewer": "provider/gpt-5.6-luna",
        "review-rules": "provider/gpt-5.6-luna", "review-bugs": "provider/gpt-5.6-terra",
        "review-history": "provider/gpt-5.6-terra", "review-score": "provider/gpt-5.6-luna",
        "title": "provider/nova-micro", "compaction": "provider/gemini-4-hydrogen",
    }}), encoding="utf-8")
    rendered_run = run([PY, REPO / "bin/factory_render.py"], tmp,
                       {"XDG_CONFIG_HOME": str(user / ".config"), "FACTORY_KIT": str(REPO)})
    check("AC-2: factory_render.py renders the kit", rendered_run.returncode == 0,
          rendered_run.stdout + rendered_run.stderr)
    rdir = cfg_dir / "rendered"

    def has_rule(text):
        t = " ".join(text.split())
        return all(s in t for s in ("Factory-Role: verifier", "acceptance", "OWASP", "scope",
                                    "Spec", "Surgical changes", "test"))

    for runtime in ("raw", "opencode", "pi"):
        for agent in ("factory-verifier", "factory-reviewer", "factory-review-rules"):
            path = (REPO / "opencode/agents-src" / (agent + ".md") if runtime == "raw"
                    else rdir / runtime / "agents" / (agent + ".md"))
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            if agent == "factory-verifier":
                for step in ("4.", "5a."):
                    line = next((l for l in text.splitlines() if l.startswith(step + " ")), "")
                    check("AC-2: %s factory-verifier step %s exempts verifier tests" % (runtime, step),
                          has_rule(line) and "must not" in line.lower(), line)
            else:
                check("AC-2: %s %s exempts verifier tests" % (runtime, agent),
                      has_rule(text) and "must not" in text.lower(), text[-3000:])
            if runtime != "pi":
                check("AC-5: %s %s is under 65,536 bytes" % (runtime, agent),
                      0 < len(text.encode("utf-8")) < 65536, len(text.encode("utf-8")))

    oversized = []
    agents = [a for a in sorted((REPO / "opencode/agents-src").glob("*.md")) if a.name != "factory-orchestrator.md"]
    for path in agents:
        rp = rdir / "opencode/agents" / path.name
        if path.stat().st_size >= 65536 or not rp.is_file() or rp.stat().st_size >= 65536:
            oversized.append(path.name)
    check("AC-5: all 9 non-orchestrator OpenCode agents are under 65,536 bytes",
          len(agents) == 9 and not oversized, oversized)

    os.chdir(REPO)
    sys.path.insert(0, str(REPO / "tools"))
    sys.path.insert(0, str(REPO / "bin"))
    import gen
    import gen_pi
    pi_policy = json.loads((REPO / "pi/policy-template.json").read_text(encoding="utf-8"))
    check("AC-2: Pi policy template matches tools/gen_pi.py",
          pi_policy == gen_pi.build_policy_template(gen.cfg, gen.full_agent_frontmatter, gen.REN))

# AC-5: manifest and zip integrity, read-only.
manifest = {}
duplicates = []
for line in manifest_before.decode("utf-8").splitlines():
    digest, rel = line.split("  ", 1)
    if rel in manifest:
        duplicates.append(rel)
    manifest[rel] = digest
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
check("AC-5: manifest lists all 214 repository files", len(manifest) == 214 and not duplicates and actual == set(manifest),
      sorted(actual ^ set(manifest)))
bad = [rel for rel, digest in manifest.items() if not (REPO / rel).is_file() or sha((REPO / rel).read_bytes()) != digest]
check("AC-5: manifest hashes match repository files", not bad, bad)
check("AC-5: repository contains no Python cache files", not caches, caches)

if not ZIP.is_file():
    check("AC-5: release zip exists", False, str(ZIP))
else:
    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        top = "software-factory-4.7/"
        expected = {top + rel for rel in manifest} | {top + "MANIFEST.sha256"}
        check("AC-5: zip has exactly 215 expected entries",
              len(names) == 215 and len(set(names)) == len(names) and set(names) == expected)
        check("AC-5: zip CRC check passes", z.testzip() is None)
        mismatches = []
        for rel in list(manifest) + ["MANIFEST.sha256"]:
            name = top + rel
            if name not in names:
                mismatches.append(rel)
                continue
            info = z.getinfo(name)
            mode = (info.external_attr >> 16) & 0o777
            executable = rel in ("install", "hooks/dispatch", "tools/build-release-zip.py", "tools/gen_pi.py") or rel.startswith("bin/") or rel.startswith("hooks/") or (REPO / rel).read_bytes()[:2] == b"#!"
            if z.read(name) != (REPO / rel).read_bytes() or mode != (0o755 if executable else 0o644):
                mismatches.append(rel)
        check("AC-5: zip contents and modes match the repository", not mismatches, mismatches)

check("AC-5: manifest is unchanged after tests", (REPO / "MANIFEST.sha256").read_bytes() == manifest_before)
print("test-verifier-scope-fix.sh: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
PYEOF

