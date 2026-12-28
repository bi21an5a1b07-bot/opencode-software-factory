#!/usr/bin/env bash
# Regression tests for deterministic factory-callers offset paging and verifier truncation handling.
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

with tempfile.TemporaryDirectory(prefix="sf47-verifier-blast-rule-", dir="/tmp") as td:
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


    # AC-1 and AC-2: deterministic pages.
    fixtures = {}
    for n in (0, 60, 85, 130, 135):
        p = init(tmp / ("callers-%d" % n))
        start = git(p, "rev-parse", "HEAD")
        names = ["symbol_%03d" % i for i in range(n)]
        (p / "defs.py").write_text("".join("def %s():\n    return 1\n" % s for s in names) or "# no symbols\n", encoding="utf-8")
        (p / "uses.py").write_text("".join("%s()\n" % s for s in names), encoding="utf-8")
        commit(p, "change symbols")
        fixtures[n] = (p, start, names)

    def callers(n, args, repo=REPO):
        p, start, _ = fixtures[n]
        return run([PY, repo / "bin/factory-callers", *args], p)

    def symbols(result):
        return re.findall(r"^- (symbol_\d+) \(in defs\.py\): 1 external hit\(s\)$", result.stdout, re.M)

    def warnings(result):
        return [l for l in (result.stdout + result.stderr).splitlines() if "WARNING" in l or "truncated" in l]

    for n in (0, 60):
        p, start, names = fixtures[n]
        default = callers(n, [start, "HEAD"])
        zero = callers(n, ["--offset", "0", start, "HEAD"])
        equals = callers(n, [start + "..HEAD", "--offset=0"])
        check("AC-1: %d symbols default and zero offset are identical" % n,
              default.returncode == 0 and default.stderr == "" and symbols(default) == names
              and not warnings(default)
              and (zero.returncode, zero.stdout, zero.stderr) == (default.returncode, default.stdout, default.stderr)
              and (equals.returncode, equals.stdout, equals.stderr) == (default.returncode, default.stdout, default.stderr),
              default.stdout + default.stderr + zero.stdout + zero.stderr)
        if BASE is not None and BASE.is_dir():
            old = callers(n, [start, "HEAD"], BASE)
            check("AC-1: %d symbols preserve previous output exactly" % n,
                  (old.returncode, old.stdout, old.stderr) == (default.returncode, default.stdout, default.stderr),
                  old.stdout + old.stderr + default.stdout + default.stderr)

    for n in (85, 130, 135):
        p, start, names = fixtures[n]
        combined = []
        default = callers(n, [start, "HEAD"])
        for offset in range(0, n, 60):
            page = callers(n, ["--offset", str(offset), start, "HEAD"])
            equals = callers(n, [start + "..HEAD", "--offset=%d" % offset])
            expected = names[offset:offset + 60]
            check("AC-2: %d symbols offset %d returns the expected page" % (n, offset),
                  page.returncode == 0 and page.stderr == "" and symbols(page) == expected
                  and ("Symbols checked: %d" % len(expected)) in page.stdout.splitlines(),
                  page.stdout + page.stderr)
            check("AC-2: %d symbols offset %d supports --offset=N deterministically" % (n, offset),
                  (equals.returncode, equals.stdout, equals.stderr) == (page.returncode, page.stdout, page.stderr),
                  equals.stdout + equals.stderr)
            if offset == 0:
                want = ["WARNING: truncated changed symbols (showing 60 of %d); caller list is incomplete. Run with --offset 60." % n]
                check("AC-2: %d symbols default output equals offset 0" % n,
                      (default.returncode, default.stdout, default.stderr) == (page.returncode, page.stdout, page.stderr),
                      default.stdout + default.stderr)
            elif offset + 60 < n:
                want = ["WARNING: truncated changed symbols (showing %d-%d of %d; run with --offset %d); caller list is incomplete."
                        % (offset + 1, offset + 60, n, offset + 60)]
            else:
                want = []
            check("AC-2: %d symbols offset %d prints the correct warning state" % (n, offset),
                  warnings(page) == want, warnings(page))
            combined.extend(symbols(page))
        check("AC-2: %d symbols pages are disjoint and cover every symbol" % n,
              combined == names and len(combined) == len(set(combined)), combined)

    # AC-3: offsets at or beyond the end.
    for n, offset in ((85, 85), (85, 86), (85, 1000), (130, 180), (0, 1), (60, 60)):
        p, start, _ = fixtures[n]
        for args in (["--offset", str(offset), start, "HEAD"], [start, "HEAD", "--offset=%d" % offset]):
            got = callers(n, args)
            check("AC-3: %d symbols with %s exits cleanly" % (n, " ".join(a for a in args if "offset" in a or a == str(offset))),
                  got.returncode == 0 and got.stderr == ""
                  and got.stdout == "no changed symbols at offset %d (total %d)\n" % (offset, n),
                  got.stdout + got.stderr)

    p, start, names = fixtures[85]
    huge = "9" * 5000
    got = callers(85, ["--offset", huge, start, "HEAD"])
    check("AC-3: very large offset exits cleanly",
          got.returncode == 0 and got.stderr == "" and got.stdout == "no changed symbols at offset %s (total 85)\n" % huge,
          (got.returncode, got.stdout[:200], got.stderr[:500]))
    got = callers(85, [start, "--offset", "060", "HEAD"])
    check("AC-3: leading zeros are base-10 and option can appear between revisions",
          got.returncode == 0 and symbols(got) == names[60:], got.stdout + got.stderr)

    # AC-4: strict argument validation.
    marker = tmp / "injected-output"
    def rejected(label, args, exact=True):
        got = callers(85, args)
        ok = got.returncode == 2 if exact else got.returncode != 0
        check(label, ok and bool(got.stderr.strip()) and "Traceback" not in got.stderr
              and not symbols(got) and not marker.exists(),
              (args, got.returncode, got.stdout, got.stderr))

    for value in ("-1", "-60", "abc", "1.5", "", "+10", "0x10", "true", "False", " 1", "1 ", "1\n",
                  "1_000", "1e2", "--", "--offset", "\u0661\u0662", "\u22121"):
        rejected("AC-4: --offset %r is rejected" % value, ["--offset", value, start, "HEAD"])
        rejected("AC-4: --offset=%r is rejected" % value, ["--offset=" + value, start, "HEAD"])
    rejected("AC-4: missing offset value is rejected", [start, "HEAD", "--offset"])
    rejected("AC-4: offset without any value is rejected", ["--offset"])
    rejected("AC-4: offset without revisions is rejected", ["--offset", "60"])
    rejected("AC-4: duplicate offset is rejected", ["--offset", "0", "--offset=60", start, "HEAD"])
    for flag in ("--off", "--o", "-o", "--offs", "--offse", "--OFFSET", "--offsets"):
        rejected("AC-4: unsupported flag %s is rejected" % flag, [flag, "60", start, "HEAD"])
        rejected("AC-4: unsupported flag %s=60 is rejected" % flag, [flag + "=60", start, "HEAD"])

    # AC-5: git option injection remains blocked.
    for bad in ("--output=" + str(marker), "-badref", "--exec=touch", "--git-dir=/tmp", "-C", "--"):
        for prefix in ([], ["--offset", "60"], ["--offset=0"]):
            rejected("AC-5: %s rejects start %s" % (" ".join(prefix) or "default", bad), prefix + [bad, "HEAD"])
            rejected("AC-5: %s rejects end %s" % (" ".join(prefix) or "default", bad), prefix + [start, bad])
            rejected("AC-5: %s rejects range %s" % (" ".join(prefix) or "default", bad), prefix + [bad + "..HEAD"])
    rejected("AC-5: unknown option after valid offset is rejected", [start, "HEAD", "--offset=0", "--unknown"])
    rejected("AC-5: offset combined with help does not bypass validation", ["--offset", "-1", "--help"])

    # AC-6: rendered prompts and sizes.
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
    renv = {"XDG_CONFIG_HOME": str(user / ".config"), "FACTORY_KIT": str(REPO)}
    rendered_run = run([PY, REPO / "bin/factory_render.py"], tmp, renv)
    check("AC-6: factory_render.py renders the kit", rendered_run.returncode == 0,
          rendered_run.stdout + rendered_run.stderr)
    rdir = cfg_dir / "rendered"

    def blast(text):
        return next((l for l in text.splitlines() if l.startswith("BLAST RADIUS AND ORIGIN.")), "")

    raw_path = REPO / "opencode/agents-src/factory-verifier.md"
    texts = {"raw": raw_path.read_text(encoding="utf-8")}
    for runtime in ("opencode", "pi"):
        path = rdir / runtime / "agents/factory-verifier.md"
        texts[runtime] = path.read_text(encoding="utf-8") if path.is_file() else ""
    for label, text in texts.items():
        line = blast(text)
        check("AC-6: %s factory-verifier contains the truncation rule" % label,
              all(s in line for s in (
                  "If factory-callers warns that changed symbols were truncated",
                  "factory-callers --offset 60 <base> <head>",
                  "60", "grep", "rg", "record any unchecked symbols in the verdict"))
              and line == blast(texts["raw"]), line)
        if label != "pi":
            check("AC-6: %s factory-verifier is under 65,536 bytes" % label,
                  0 < len(text.encode("utf-8")) < 65536, len(text.encode("utf-8")))

    oversized = []
    for path in sorted((REPO / "opencode/agents-src").glob("*.md")):
        if path.name == "factory-orchestrator.md":
            continue
        rp = rdir / "opencode/agents" / path.name
        if path.stat().st_size >= 65536 or not rp.is_file() or rp.stat().st_size >= 65536:
            oversized.append(path.name)
    check("AC-6: all non-orchestrator OpenCode agents are under 65,536 bytes", not oversized, oversized)

    # AC-7: effective permissions.
    os.chdir(REPO)
    sys.path.insert(0, str(REPO / "tools"))
    sys.path.insert(0, str(REPO / "bin"))
    import gen
    import gen_pi

    @functools.lru_cache(maxsize=None)
    def glob_rx(pattern):
        pattern = pattern.replace(chr(92), "/")
        optional = pattern.endswith(" .*")
        if optional:
            pattern = pattern[:-3]
        out = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern)
        if optional:
            out += "( .*)?"
        return re.compile("^" + out + "$", re.S)

    def gm(pattern, value):
        return glob_rx(pattern).match(value.replace("\\", "/")) is not None

    def effective(text, policies, command):
        parts = text.split("---\n", 2)
        perms = json.loads(next(l for l in parts[1].splitlines() if l.startswith("permissions:")).split(":", 1)[1])
        result = "ask"
        for r in perms:
            if gm(r["action"], "shell") and gm(r["resource"], command):
                result = r["effect"]
        last = None
        for pol in policies:
            if pol["action"] == "tool.use" and gm(pol["resource"], "shell:" + command):
                last = pol
        if last is not None and last["effect"] == "deny":
            result = "deny"
        return result

    def load_jsonc(path):
        return json.loads("\n".join(l for l in path.read_text(encoding="utf-8").splitlines()
                                    if not l.lstrip().startswith("//")))

    allowed = [
        "factory-callers --offset 60 %s HEAD" % start,
        "factory-callers --offset=60 %s HEAD" % start,
        "factory-callers --offset 120 %s..HEAD" % start,
    ]
    denied = [
        "factory-callers --offset 60 %s HEAD; id" % start,
        "factory-callers --offset 60 %s HEAD > /tmp/x" % start,
        "factory-callers --offset 60 %s HEAD --git-dir=/tmp" % start,
        "factory-callers --offset 60 %s HEAD -C /tmp" % start,
    ]
    for label, text, policy_path in (
        ("source", texts["raw"], REPO / "opencode/factory.jsonc"),
        ("repository template", texts["raw"], REPO / "opencode/factory-repo.jsonc.tmpl"),
        ("rendered", texts["opencode"], rdir / "opencode/factory-repo.jsonc"),
    ):
        policies = load_jsonc(policy_path)["policies"]
        check("AC-7: OpenCode %s allows verifier offset commands" % label,
              all(effective(text, policies, c) == "allow" for c in allowed),
              [(c, effective(text, policies, c)) for c in allowed])
        check("AC-7: OpenCode %s denies unsafe verifier offset commands" % label,
              all(effective(text, policies, c) == "deny" for c in denied),
              [(c, effective(text, policies, c)) for c in denied])

    pi_policy = json.loads((REPO / "pi/policy-template.json").read_text(encoding="utf-8"))
    check("AC-7: Pi policy template matches tools/gen_pi.py",
          pi_policy == gen_pi.build_policy_template(gen.cfg, gen.full_agent_frontmatter, gen.REN))
    node_code = r"""
import fs from "fs";
import {pathToFileURL} from "url";
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const {evaluateToolCall} = await import(pathToFileURL(input.module).href);
const out = [];
for (const file of input.policies) {
  const policy = JSON.parse(fs.readFileSync(file, "utf8"));
  for (const command of input.allowed.concat(input.denied)) {
    out.push(evaluateToolCall(policy, "factory-verifier", "bash", {command}, input.work).decision);
  }
  out.push(evaluateToolCall(policy, "factory-builder", "bash", {command: input.allowed[0]}, input.work).decision);
}
process.stdout.write(JSON.stringify(out));
"""
    node = shutil.which("node")
    actual_pi = None
    detail = "node is unavailable"
    if node:
        result = subprocess.run(
            [node, "--experimental-strip-types", "--input-type=module", "-e", node_code],
            input=json.dumps({
                "module": str(REPO / "pi/extensions/factory/policy.ts"),
                "policies": [str(REPO / "pi/policy-template.json"), str(rdir / "pi/policy.json")],
                "allowed": allowed, "denied": denied, "work": str(p),
            }),
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        detail = result.stdout + result.stderr
        if result.returncode == 0:
            actual_pi = json.loads(result.stdout)
    width = len(allowed) + len(denied) + 1
    for i, label in enumerate(("template", "rendered")):
        part = actual_pi[i * width:(i + 1) * width] if actual_pi is not None else []
        check("AC-7: Pi %s allows verifier offset commands" % label,
              part[:len(allowed)] == ["allow"] * len(allowed), detail)
        check("AC-7: Pi %s denies unsafe verifier offset commands" % label,
              part[len(allowed):len(allowed) + len(denied)] == ["deny"] * len(denied), detail)
        check("AC-7: Pi %s does not allow builder offset commands" % label,
              len(part) == width and part[-1] != "allow", detail)

# AC-8: manifest and zip integrity, read-only.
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
check("AC-8: manifest lists all 214 repository files", len(manifest) == 214 and not duplicates and actual == set(manifest),
      sorted(actual ^ set(manifest)))
bad = [rel for rel, digest in manifest.items() if not (REPO / rel).is_file() or sha((REPO / rel).read_bytes()) != digest]
check("AC-8: manifest hashes match repository files", not bad, bad)
check("AC-8: repository contains no Python cache files", not caches, caches)

if not ZIP.is_file():
    check("AC-8: release zip exists", False, str(ZIP))
else:
    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        top = "software-factory-4.7/"
        expected = {top + rel for rel in manifest} | {top + "MANIFEST.sha256"}
        check("AC-8: zip has exactly 215 expected entries",
              len(names) == 215 and len(set(names)) == len(names) and set(names) == expected)
        check("AC-8: zip CRC check passes", z.testzip() is None)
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
        check("AC-8: zip contents and modes match the repository", not mismatches, mismatches)

check("AC-8: manifest is unchanged after tests", (REPO / "MANIFEST.sha256").read_bytes() == manifest_before)
print("test-verifier-blast-rule.sh: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
PYEOF

