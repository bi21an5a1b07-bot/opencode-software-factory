#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
REPO="${1:-}"
if [ -z "$REPO" ]; then if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi; fi
ZIP="${FACTORY_TEST_ZIP:-${2:-$ROOT/out/software-factory-4.7.zip}}"
BASE_REPO="${FACTORY_BASE_REPO:-}"
PY="$REPO/bin/factory-python"

PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); echo "PASS: $1"; }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $1"; }

echo "=== Software Factory 4.7 Diff-Aware Smart Gate Test Suite ==="
echo "REPO: $REPO"
echo "ZIP:  $ZIP"

# 1. Unit tests for all 8 classes, renames, deletions, staged/unstaged/untracked, fail-closed triggers, and 4 defaults
"$PY" - "$REPO" <<'PYTEST'
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

repo = sys.argv[1]
sys.path.insert(0, os.path.join(repo, "bin"))
import factory_diff_classify as fdc

def run_git(cwd, *args):
    p = subprocess.run(["git"] + list(args), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"git {args} failed: {p.stderr}")
    return p.stdout.strip()

def make_repo(tmp):
    d = tempfile.mkdtemp(dir=tmp)
    run_git(d, "init", "-b", "main")
    run_git(d, "config", "user.name", "Test")
    run_git(d, "config", "user.email", "test@example.com")
    run_git(d, "config", "factory.defaultBranch", "main")
    os.makedirs(os.path.join(d, ".factory"), exist_ok=True)
    with open(os.path.join(d, ".factory", "BASE"), "w") as f:
        f.write("main\n")
    with open(os.path.join(d, ".gitignore"), "w") as f:
        f.write(".factory/\n")
    with open(os.path.join(d, "README.md"), "w") as f:
        f.write("# Demo\n")
    os.makedirs(os.path.join(d, "src"), exist_ok=True)
    with open(os.path.join(d, "src", "app.py"), "w") as f:
        f.write("def add(a, b):\n    return a + b\n")
    os.makedirs(os.path.join(d, "tests"), exist_ok=True)
    with open(os.path.join(d, "tests", "test_app.py"), "w") as f:
        f.write("def test_ok():\n    assert 1 == 1\n")
    run_git(d, "add", ".gitignore", "README.md", "src/app.py", "tests/test_app.py")
    run_git(d, "commit", "-m", "init")
    run_git(d, "checkout", "-b", "feat")
    return d

def write_and_commit(d, rel, content, msg="change", executable=False):
    full = os.path.join(d, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(full, mode) as f:
        f.write(content)
    if executable:
        os.chmod(full, 0o755)
    run_git(d, "add", rel)
    run_git(d, "commit", "-m", msg)

passed = 0
def check(cond, name):
    global passed
    if not cond:
        raise AssertionError(f"Check failed: {name}")
    passed += 1
    print(f"PASS: {name}")

with tempfile.TemporaryDirectory() as tmp:
    # Class 1: docs-only
    r = make_repo(tmp)
    write_and_commit(r, "docs/guide.md", "# Guide\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["docs-only"], "class docs-only")
    check("integrity" in p["steps_run"] and "tests.python" in p["steps_skipped"] and "static.python" in p["steps_skipped"], "docs-only skips static/tests, keeps integrity")

    # Class 2: static-assets (png)
    r = make_repo(tmp)
    write_and_commit(r, "assets/logo.png", b"\x89PNG\r\n\x1a\n\x00\x00")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["static-assets"], "class static-assets (png)")
    check("tests.python" in p["steps_skipped"], "static-assets skips tests")

    # Asset in tests/fixtures -> full-fallback
    r = make_repo(tmp)
    write_and_commit(r, "tests/fixtures/logo.png", b"\x89PNG\r\n\x1a\n\x00\x00")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["change_classes"] == ["full-fallback"], "fixture asset forces full-fallback")

    # .svg with web-ui package -> single-stack-code:js-ts
    r = make_repo(tmp)
    write_and_commit(r, "package.json", '{"dependencies":{"react":"19.0.0"}}\n')
    base2 = run_git(r, "rev-parse", "HEAD")
    write_and_commit(r, "assets/icon.svg", "<svg></svg>\n")
    p = fdc.classify_diff(r, explicit_base=base2)
    check(p["smart_mode"] is True and p["change_classes"] == ["single-stack-code:js-ts"], "svg with web-ui promotes to js-ts")

    # Class 3: tests-only:python (Decision 2: skips static.complexity)
    r = make_repo(tmp)
    write_and_commit(r, "tests/test_more.py", "def test_more():\n    assert True\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["tests-only:python"], "class tests-only:python")
    check("tests.python" in p["steps_run"] and "static.python" in p["steps_run"] and "properties" in p["steps_run"], "tests-only:python runs python static/tests/properties")
    check("static.complexity" in p["steps_skipped"] and "tests.js-ts" in p["steps_skipped"], "Decision 2: tests-only skips static.complexity and other stacks")

    # Class 4: single-stack-code:python (Decision 3: skips js-ts, go, rust, java)
    r = make_repo(tmp)
    write_and_commit(r, "src/app.py", "def add(a, b):\n    return a + b + 0\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["single-stack-code:python"], "class single-stack-code:python")
    check("static.python" in p["steps_run"] and "tests.python" in p["steps_run"] and "static.complexity" in p["steps_run"], "single-stack-code:python runs python + complexity")
    check("static.js-ts" in p["steps_skipped"] and "tests.js-ts" in p["steps_skipped"] and "static.go" in p["steps_skipped"], "Decision 3: single-stack-code:python skips unrelated stacks")

    # Class 5: container-only (runs static.docker + static.trivy, skips tests)
    r = make_repo(tmp)
    write_and_commit(r, "Dockerfile", "FROM python:3.14-slim\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["container-only"], "class container-only")
    check("static.docker" in p["steps_run"] and "static.trivy" in p["steps_run"] and "tests.python" in p["steps_skipped"], "container-only runs docker+trivy, skips tests")

    # Class 6: helm-k8s-only (runs static.helm + static.k8s + static.trivy, skips tests)
    r = make_repo(tmp)
    write_and_commit(r, "charts/app/Chart.yaml", "apiVersion: v2\nname: app\nversion: 0.1.0\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["helm-k8s-only"], "class helm-k8s-only (Helm)")
    check("static.helm" in p["steps_run"] and "static.k8s" in p["steps_run"] and "static.trivy" in p["steps_run"] and "tests.python" in p["steps_skipped"], "helm-k8s-only runs helm+k8s+trivy, skips tests")

    r = make_repo(tmp)
    write_and_commit(r, "k8s/deploy.yaml", "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: demo\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["helm-k8s-only"], "class helm-k8s-only (K8s manifest)")

    # Class 7: deps-lockfile
    r = make_repo(tmp)
    write_and_commit(r, "uv.lock", "version = 1\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is True and p["change_classes"] == ["deps-lockfile"], "class deps-lockfile (uv.lock)")
    check("static.python" in p["steps_run"] and "tests.python" in p["steps_run"] and "static.js-ts" in p["steps_skipped"], "deps-lockfile runs affected stack static+tests")

    # Root manifest (pyproject.toml) -> full-fallback
    r = make_repo(tmp)
    write_and_commit(r, "pyproject.toml", "[project]\nname='demo'\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["fallback_reason"] == "root-manifest-config", "root manifest pyproject.toml forces full-fallback")

    # Renames (-M -z): docs/a.md -> src/a.py
    r = make_repo(tmp)
    write_and_commit(r, "docs/a.md", "hello\n")
    base_rn = run_git(r, "rev-parse", "HEAD")
    run_git(r, "mv", "docs/a.md", "src/a.py")
    run_git(r, "commit", "-m", "rename doc to py")
    p = fdc.classify_diff(r, explicit_base=base_rn)
    check("single-stack-code:python" in p["change_classes"] and "tests.python" in p["steps_run"], "rename docs/a.md -> src/a.py classifies both paths")

    # Deletion: delete src/app.py
    r = make_repo(tmp)
    run_git(r, "rm", "src/app.py")
    run_git(r, "commit", "-m", "del py")
    p = fdc.classify_diff(r)
    check(p["change_classes"] == ["single-stack-code:python"] and "tests.python" in p["steps_run"], "delete src/app.py runs python tests")

    # Staged, unstaged, and untracked non-ignored files
    r = make_repo(tmp)
    write_and_commit(r, "docs/note.md", "doc\n")
    with open(os.path.join(r, "src", "untracked.py"), "w") as f:
        f.write("x = 1\n")
    p = fdc.classify_diff(r)
    check("single-stack-code:python" in p["change_classes"] and "tests.python" in p["steps_run"], "untracked .py alongside docs commit triggers python tests")

    # Mixed diffs: docs + Makefile -> full-fallback
    r = make_repo(tmp)
    write_and_commit(r, "docs/note.md", "doc\n")
    write_and_commit(r, "Makefile", "all:\n\techo hi\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["change_classes"] == ["full-fallback"], "mixed docs + Makefile forces full-fallback")

    # Fail-closed triggers
    fc_cases = [
        ("unknown.foo", "x\n", "unknown-path"),
        ("scripts/run.sh", "#!/bin/sh\necho hi\n", "unknown-path"),
        (".gitlab-ci.yml", "stages: [test]\n", "build-ci-tool-config"),
        ("conftest.py", "import pytest\n", "build-ci-tool-config"),
        ("ruff.toml", "line-length = 100\n", "build-ci-tool-config"),
        ("openapi/spec.yaml", "openapi: 3.1.0\n", "shared-contract-schema"),
        ("proto/api.proto", "syntax = \"proto3\";\n", "shared-contract-schema"),
        ("sql/001.sql", "SELECT 1;\n", "shared-contract-schema"),
        ("business-rules/RULES.md", "# Rules\n", "business-rules"),
        (".factory/required-tools.txt", "ruff\n", "factory-input"),
        ("src/prompts/system.md", "prompt\n", "unknown-path"),
        ("data/blob.bin", b"\x00\x01\x02\x03", "binary-file"),
    ]
    for path, content, expected_reason in fc_cases:
        r = make_repo(tmp)
        if path.startswith(".factory/"):
            with open(os.path.join(r, ".gitignore"), "w") as f:
                f.write(".factory/gate/\n")
            run_git(r, "add", ".gitignore")
            run_git(r, "commit", "-m", "unignore .factory inputs")
            base_fc = run_git(r, "rev-parse", "HEAD")
            write_and_commit(r, path, content)
            p = fdc.classify_diff(r, explicit_base=base_fc)
        else:
            write_and_commit(r, path, content)
            p = fdc.classify_diff(r)
        check(p["smart_mode"] is False and p["change_classes"] == ["full-fallback"] and p["fallback_reason"] == expected_reason, f"fail-closed: {path} -> {expected_reason}")

    # Fail-closed: symlink (120000)
    r = make_repo(tmp)
    os.symlink("README.md", os.path.join(r, "docs_link.md"))
    run_git(r, "add", "docs_link.md")
    run_git(r, "commit", "-m", "symlink")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["fallback_reason"] == "symlink-or-submodule", "fail-closed: symlink (120000)")

    # Fail-closed: executable mode change (100644 -> 100755)
    r = make_repo(tmp)
    os.chmod(os.path.join(r, "README.md"), 0o755)
    run_git(r, "add", "README.md")
    run_git(r, "commit", "-m", "chmod +x")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["fallback_reason"] == "mode-change", "fail-closed: mode change 100644->100755")

    # Fail-closed: empty diff
    r = make_repo(tmp)
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["fallback_reason"] == "empty-diff", "fail-closed: empty diff")

    # Fail-closed: MERGE_HEAD
    r = make_repo(tmp)
    write_and_commit(r, "docs/a.md", "a\n")
    head = run_git(r, "rev-parse", "HEAD")
    with open(os.path.join(r, ".git", "MERGE_HEAD"), "w") as f:
        f.write(head + "\n")
    p = fdc.classify_diff(r)
    check(p["smart_mode"] is False and p["fallback_reason"] == "merge-in-progress", "fail-closed: merge in progress")

    # Fail-closed: invalid --base and option injection
    r = make_repo(tmp)
    write_and_commit(r, "docs/a.md", "a\n")
    p1 = fdc.classify_diff(r, explicit_base="nonexistent-ref-xyz")
    p2 = fdc.classify_diff(r, explicit_base="--all")
    check(p1["smart_mode"] is False and p1["fallback_reason"] == "invalid-base-ref", "fail-closed: invalid base ref")
    check(p2["smart_mode"] is False and p2["fallback_reason"] == "invalid-base-ref", "fail-closed: option injection --all")

    # Doctest / Rust include_str! / doc-build config
    r = make_repo(tmp)
    write_and_commit(r, "pyproject.toml", "[tool.pytest.ini_options]\naddopts = '--doctest-glob=*.md'\n")
    b_dt = run_git(r, "rev-parse", "HEAD")
    write_and_commit(r, "README.md", "# Updated\n")
    p = fdc.classify_diff(r, explicit_base=b_dt)
    check(p["change_classes"] == ["single-stack-code:python"], "doctest config promotes .md to python")

    r = make_repo(tmp)
    write_and_commit(r, "Cargo.toml", "[package]\nname='x'\nversion='0.1.0'\n")
    write_and_commit(r, "src/lib.rs", '#[doc = include_str!("../README.md")]\npub fn f() {}\n')
    b_rs = run_git(r, "rev-parse", "HEAD")
    write_and_commit(r, "README.md", "# Rust doc\n")
    p = fdc.classify_diff(r, explicit_base=b_rs)
    check(p["change_classes"] == ["single-stack-code:rust"], "Rust include_str! promotes .md to rust")

    r = make_repo(tmp)
    write_and_commit(r, "mkdocs.yml", "site_name: Demo\n")
    b_mk = run_git(r, "rev-parse", "HEAD")
    write_and_commit(r, "docs/index.md", "# Home\n")
    p = fdc.classify_diff(r, explicit_base=b_mk)
    check(p["smart_mode"] is False and p["fallback_reason"] == "doc-build-config", "mkdocs.yml promotes docs to full-fallback")

    # Decision 1 Option A: final task forces --all on code, allows smart on docs-only / static-assets
    r = make_repo(tmp)
    write_and_commit(r, "src/app.py", "def add(a, b):\n    return a + b + 1\n")
    p_fin_code = fdc.classify_diff(r, final_task=True)
    check(p_fin_code["smart_mode"] is False and p_fin_code["fallback_reason"] == "final-task-force-all", "Decision 1: final task forces --all on code diff")

    r = make_repo(tmp)
    write_and_commit(r, "docs/only.md", "# Docs\n")
    p_fin_doc = fdc.classify_diff(r, final_task=True)
    check(p_fin_doc["smart_mode"] is True and p_fin_doc["change_classes"] == ["docs-only"], "Decision 1: final task keeps smart mode on docs-only")

print(f"UNIT_PASSED={passed}")
PYTEST
ok "Unit tests for classifier (8 classes, fail-closed, renames/deletions, 4 defaults)"

# 2. End-to-end integration tests: bin/factory-gate + bin/factory-state proof + overrides + --report ac + symlink safety
TMP_E2E=$(mktemp -d "${TMPDIR:-/tmp}/test-smart-gate-e2e.XXXXXX")
trap 'rm -rf "$TMP_E2E"' EXIT

setup_e2e_repo() {
  local d="$1"
  mkdir -p "$d/.factory/gate" "$d/src" "$d/tests" "$d/docs"
  git -C "$d" init -b main >/dev/null 2>&1
  git -C "$d" config user.name "Test"
  git -C "$d" config user.email "test@example.com"
  git -C "$d" config factory.defaultBranch main
  printf 'main\n' > "$d/.factory/BASE"
  printf '.factory/\n' > "$d/.gitignore"
  printf '# Demo\n' > "$d/README.md"
  printf '[project]\nname = "demo"\nversion = "0.1.0"\n' > "$d/pyproject.toml"
  printf 'def add(a: int, b: int) -> int:\n    return a + b\n' > "$d/src/app.py"
  printf 'def test_add():\n    assert 1 + 1 == 2\n' > "$d/tests/test_app.py"
  git -C "$d" add .gitignore README.md pyproject.toml src/app.py tests/test_app.py
  git -C "$d" commit -m "init" >/dev/null 2>&1
  git -C "$d" checkout -b feat >/dev/null 2>&1
}

R1="$TMP_E2E/repo1"
setup_e2e_repo "$R1"
printf '# Updated guide\n' > "$R1/docs/guide.md"
git -C "$R1" add docs/guide.md
git -C "$R1" commit -m "docs change" >/dev/null 2>&1

# Seed a stale junit-pytest.xml to verify smart mode removes it on docs-only
printf '<testsuite tests="1"><testcase name="ac_1_stale"/></testsuite>\n' > "$R1/.factory/gate/junit-pytest.xml"

# 2a. Nonexistent skip flags rejected with exit 2
if (cd "$R1" && "$REPO/bin/factory-gate" full --skip-tests >/dev/null 2>&1); then
  fail "factory-gate full --skip-tests should exit 2"
else
  rc=$?
  [ "$rc" = 2 ] && ok "factory-gate full --skip-tests rejected (exit 2)" || fail "expected exit 2, got $rc"
fi
if (cd "$R1" && "$REPO/bin/factory-gate" full --class docs-only >/dev/null 2>&1); then
  fail "factory-gate full --class docs-only should exit 2"
else
  rc=$?
  [ "$rc" = 2 ] && ok "factory-gate full --class docs-only rejected (exit 2)" || fail "expected exit 2, got $rc"
fi

# 2b. --explain prints plan without writing factory-state
EX_OUT=$(cd "$R1" && "$REPO/bin/factory-gate" full --explain)
if printf '%s\n' "$EX_OUT" | grep -q 'classes: docs-only' && [ ! -d "$R1/.factory/verify" ]; then
  ok "factory-gate full --explain prints plan without writing factory-state"
else
  fail "factory-gate full --explain unexpected output or wrote state"
fi

# 2c. Smart docs-only run: skips static and tests, removes stale junit, writes tests-skipped-smart, --report ac exits 0
G_DOC=$(cd "$R1" && FACTORY_GATE_FULL_BY_USER=1 FACTORY_COMPLEXITY=0 "$REPO/bin/factory-gate" full 2>&1)
if printf '%s\n' "$G_DOC" | grep -q 'smart-gate:.*classes=docs-only' \
   && printf '%s\n' "$G_DOC" | grep -q 'SKIP static (reason: docs-only)' \
   && printf '%s\n' "$G_DOC" | grep -q 'SKIP tests (reason: docs-only)' \
   && [ ! -f "$R1/.factory/gate/junit-pytest.xml" ] \
   && [ -f "$R1/.factory/gate/tests-skipped-smart" ]; then
  ok "E2E docs-only smart run skips static+tests, removes stale junit, writes tests-skipped-smart"
else
  echo "$G_DOC"
  fail "E2E docs-only smart run failed"
fi

REP_OK=$(cd "$R1" && "$REPO/bin/factory-gate" --report ac 2>&1)
if printf '%s\n' "$REP_OK" | grep -q 'report: acceptance tests skipped by smart gate (reason: docs-only)'; then
  ok "factory-gate --report ac exits 0 with smart-skip reason on matching HEAD"
else
  echo "$REP_OK"
  fail "factory-gate --report ac failed on matching HEAD"
fi

# Verify factory-state recorded smart=1 params and proof accepts it (after recording checks.all)
TSV="$R1/.factory/verify/local.tsv"
if grep -q 'smart=1 base=' "$TSV" && [ -f "$R1/.factory/gate/smart-plan.json" ]; then
  ok "factory-state recorded HMAC-signed smart=1 params and saved smart-plan.json"
else
  fail "missing smart=1 params in $TSV or smart-plan.json"
fi

# Record a valid checks.all PASS on same clean HEAD so cmd_proof can test gate.full verification
(
  cd "$R1"
  SF=$(mktemp "$TMP_E2E/sf.XXXXXX")
  PF=$(mktemp "$TMP_E2E/pf.XXXXXX")
  "$PY" "$REPO/bin/factory-state" save "$SF" >/dev/null
  printf 'checks.all\thist\t-\tPASS\t-\t-\n' > "$PF"
  "$PY" "$REPO/bin/factory-state" commit "$SF" "$PF" >/dev/null
  "$PY" "$REPO/bin/factory-state" proof HEAD >/dev/null
  "$PY" "$REPO/bin/factory-state" proof --final HEAD >/dev/null
) && ok "factory-state proof HEAD and proof --final HEAD accept legitimate docs-only smart=1 record" \
  || fail "factory-state proof rejected legitimate docs-only smart=1 record"

# 2d. Anti-spoofing: commit a spoofed smart=1 record with wrong files hash -> proof MUST reject!
R_SPOOF="$TMP_E2E/repo_spoof"
setup_e2e_repo "$R_SPOOF"
printf '# doc\n' > "$R_SPOOF/docs/a.md"
git -C "$R_SPOOF" add docs/a.md && git -C "$R_SPOOF" commit -m "doc" >/dev/null 2>&1
(
  cd "$R_SPOOF"
  SF=$(mktemp "$TMP_E2E/sf_sp.XXXXXX")
  PF=$(mktemp "$TMP_E2E/pf_sp.XXXXXX")
  "$PY" "$REPO/bin/factory-state" save "$SF" >/dev/null
  BASE12=$(git merge-base main HEAD | cut -c1-12)
  printf 'checks.all\thist\t-\tPASS\t-\t-\n' > "$PF"
  printf 'gate.full\thist\tsmart=1 base=%s files=000000000000 classes=docs-only skipped=20\tPASS\t-\t-\n' "$BASE12" >> "$PF"
  "$PY" "$REPO/bin/factory-state" commit "$SF" "$PF" >/dev/null
  if "$PY" "$REPO/bin/factory-state" proof HEAD >/dev/null 2>&1; then
    exit 1
  fi
  exit 0
) && ok "anti-spoofing: factory-state proof rejects spoofed files= hash in smart=1 record" \
  || fail "anti-spoofing: factory-state proof accepted spoofed files= hash"

# 2e. Anti-spoofing: proof --final rejects smart=1 with non-doc class (single-stack-code:python)
R_FINSP="$TMP_E2E/repo_finsp"
setup_e2e_repo "$R_FINSP"
printf 'def add(a: int, b: int) -> int:\n    return a + b + 0\n' > "$R_FINSP/src/app.py"
git -C "$R_FINSP" add src/app.py && git -C "$R_FINSP" commit -m "py" >/dev/null 2>&1
(
  cd "$R_FINSP"
  SF=$(mktemp "$TMP_E2E/sf_fs.XXXXXX")
  PF=$(mktemp "$TMP_E2E/pf_fs.XXXXXX")
  "$PY" "$REPO/bin/factory-state" save "$SF" >/dev/null
  BASE_FULL=$(git merge-base main HEAD)
  BASE12=$(printf '%s' "$BASE_FULL" | cut -c1-12)
  FH12=$("$PY" -c "import sys; sys.path.insert(0, '$REPO/bin'); import factory_diff_classify as f; print(f.compute_changed_files_hash('$R_FINSP', '$BASE_FULL', 'HEAD')[:12])")
  printf 'checks.all\thist\t-\tPASS\t-\t-\n' > "$PF"
  printf 'gate.full\thist\tsmart=1 base=%s files=%s classes=single-stack-code:python skipped=10\tPASS\t-\t-\n' "$BASE12" "$FH12" >> "$PF"
  "$PY" "$REPO/bin/factory-state" commit "$SF" "$PF" >/dev/null
  "$PY" "$REPO/bin/factory-state" proof HEAD >/dev/null
  if "$PY" "$REPO/bin/factory-state" proof --final HEAD >/dev/null 2>&1; then
    exit 1
  fi
  exit 0
) && ok "Decision 1: proof --final rejects smart=1 on code diff while intermediate proof accepts it" \
  || fail "Decision 1: proof --final enforcement failed"

# 2f. Stale tests-skipped-smart marker after new commit -> --report ac exits 1
printf 'more docs\n' >> "$R1/docs/guide.md"
git -C "$R1" add docs/guide.md && git -C "$R1" commit -m "second doc" >/dev/null 2>&1
if (cd "$R1" && "$REPO/bin/factory-gate" --report ac >/dev/null 2>&1); then
  fail "factory-gate --report ac should exit 1 on stale tests-skipped-smart HEAD"
else
  ok "factory-gate --report ac rejects stale tests-skipped-smart after new commit"
fi

# 2g. Widen-only overrides (--all, --no-smart, FACTORY_GATE_SMART=0, FACTORY_GATE_ALL=1, .factory/config gate_smart=false)
R_OV="$TMP_E2E/repo_ov"
setup_e2e_repo "$R_OV"
printf '# ov\n' > "$R_OV/docs/ov.md"
git -C "$R_OV" add docs/ov.md && git -C "$R_OV" commit -m "ov doc" >/dev/null 2>&1
(cd "$R_OV" && FACTORY_COMPLEXITY=0 "$REPO/bin/factory-gate" full >/dev/null 2>&1)
FP_SMART=$(awk -F'\t' '$7=="gate.full" && $12 ~ /smart=1/ {print $9; exit}' "$R_OV/.factory/verify/local.tsv")
OUT_ALL=$(cd "$R_OV" && FACTORY_COMPLEXITY=0 "$REPO/bin/factory-gate" full --all 2>&1 || true)
FP_ALL=$(awk -F'\t' '$7=="gate.full" && $12 ~ /smart=0 reason=all-flag/ {print $9; exit}' "$R_OV/.factory/verify/local.tsv")
if [ -n "$FP_SMART" ] && [ -n "$FP_ALL" ] && [ "$FP_SMART" != "$FP_ALL" ] && ! printf '%s\n' "$OUT_ALL" | grep -q 'SKIP static (reason: docs-only)'; then
  ok "override --all disables smart skipping and produces distinct factory-state fingerprint"
else
  fail "override --all did not produce distinct fingerprint (smart=$FP_SMART all=$FP_ALL)"
fi

OUT_NS=$(cd "$R_OV" && FACTORY_COMPLEXITY=0 "$REPO/bin/factory-gate" full --no-smart 2>&1 || true)
grep -q 'smart=0 reason=no-smart-flag' "$R_OV/.factory/verify/local.tsv" && ok "override --no-smart recorded smart=0 reason=no-smart-flag" || fail "override --no-smart missing"

OUT_ENV1=$(cd "$R_OV" && FACTORY_GATE_SMART=0 FACTORY_COMPLEXITY=0 "$REPO/bin/factory-gate" full 2>&1 || true)
grep -q 'smart=0 reason=env' "$R_OV/.factory/verify/local.tsv" && ok "override FACTORY_GATE_SMART=0 recorded smart=0 reason=env" || fail "override FACTORY_GATE_SMART=0 missing"

printf 'gate_smart=false\n' > "$R_OV/.factory/config"
OUT_CFG=$(cd "$R_OV" && FACTORY_COMPLEXITY=0 "$REPO/bin/factory-gate" full 2>&1 || true)
grep -q 'smart=0 reason=config' "$R_OV/.factory/verify/local.tsv" && ok "override .factory/config gate_smart=false recorded smart=0 reason=config" || fail "override .factory/config missing"

# 2h. Symlink fail-closed tests on .factory, .factory/gate, and tests-skipped-smart
R_SYM="$TMP_E2E/repo_sym"
setup_e2e_repo "$R_SYM"
printf '# sym\n' > "$R_SYM/docs/sym.md"
git -C "$R_SYM" add docs/sym.md && git -C "$R_SYM" commit -m "sym" >/dev/null 2>&1
rm -rf "$R_SYM/.factory/gate"
mkdir -p "$TMP_E2E/outside_gate"
ln -s "$TMP_E2E/outside_gate" "$R_SYM/.factory/gate"
if (cd "$R_SYM" && "$REPO/bin/factory-gate" full >/dev/null 2>&1); then
  fail "factory-gate full must fail closed when .factory/gate is a symlink"
else
  ok "symlink safety: factory-gate full fails closed on symlinked .factory/gate"
fi
if (cd "$R_SYM" && "$REPO/bin/factory-gate" --report ac >/dev/null 2>&1); then
  fail "factory-gate --report ac must fail closed when .factory/gate is a symlink"
else
  ok "symlink safety: factory-gate --report ac fails closed on symlinked .factory/gate"
fi
rm -f "$R_SYM/.factory/gate"
mkdir -p "$R_SYM/.factory/gate"
ln -s "$TMP_E2E/outside_gate/evil" "$R_SYM/.factory/gate/tests-skipped-smart"
if (cd "$R_SYM" && "$REPO/bin/factory-gate" --report ac >/dev/null 2>&1); then
  fail "factory-gate --report ac must fail closed on symlinked tests-skipped-smart"
else
  ok "symlink safety: factory-gate --report ac fails closed on symlinked leaf tests-skipped-smart"
fi

# 2i. FF=1 and FF=0 trivy alignment (Decision 4)
if grep -q 'Version 4.7: aligned with FF=0 (SF46-H6) so static.trivy runs on container-only, helm-k8s-only, and full-fallback.' "$REPO/bin/factory-gate" \
   && ! grep -q 'FACTORY_SCAN:-0.*= 1' "$REPO/bin/factory-gate"; then
  ok "Decision 4: FF=1 and FF=0 static.trivy aligned (no FACTORY_SCAN=1 gate in FF=1)"
else
  fail "Decision 4: FF=1 trivy alignment missing"
fi

# 3. Permissions, file modes, MANIFEST read-only check, hygiene
"$PY" - "$REPO" <<'PYHYG'
import hashlib, json, os, re, sys

repo = sys.argv[1]

# 3a. Verify 0755 on ALL repo/bin/* files
bad_modes = []
for fn in sorted(os.listdir(os.path.join(repo, "bin"))):
    full = os.path.join(repo, "bin", fn)
    if os.path.isfile(full):
        mode = os.stat(full).st_mode & 0o777
        if mode != 0o755:
            bad_modes.append((fn, oct(mode)))
assert not bad_modes, f"Non-0755 bin scripts: {bad_modes}"
print("PASS: all repo/bin/ scripts have mode 0755")

# 3b. Read-only MANIFEST.sha256 check
mf = os.path.join(repo, "MANIFEST.sha256")
lines = [l for l in open(mf, encoding="utf-8").read().splitlines() if l.strip()]
for l in lines:
    want, rel = l.split("  ", 1)
    got = hashlib.sha256(open(os.path.join(repo, rel), "rb").read()).hexdigest()
    assert got == want, f"MANIFEST mismatch for {rel}"
print(f"PASS: MANIFEST.sha256 verified read-only ({len(lines)} files)")

# 3c. OpenCode & Pi verifier/builder permissions
vf = open(os.path.join(repo, "opencode/agents-src/factory-verifier.md"), encoding="utf-8").read()
assert len(vf.encode("utf-8")) < 65536, f"factory-verifier.md too large: {len(vf.encode('utf-8'))}"
assert "factory-standalone exec factory-gate full --all" in vf
assert "factory-standalone exec factory-gate full --no-smart" in vf
bl = open(os.path.join(repo, "opencode/agents-src/factory-builder.md"), encoding="utf-8").read()
assert "factory-standalone exec factory-gate full" not in bl
pi = json.loads(open(os.path.join(repo, "pi/policy-template.json"), encoding="utf-8").read())
v_res = [r.get("resource", "") for r in pi["agents"]["factory-verifier"]["permissions"]]
b_res = [r.get("resource", "") for r in pi["agents"]["factory-builder"]["permissions"]]
assert "factory-standalone exec factory-gate full --all" in v_res
assert "factory-standalone exec factory-gate full --no-smart" in v_res
assert "factory-standalone exec factory-gate full --all" not in b_res
print("PASS: OpenCode and Pi permissions parity verified")

# 3d. Zero __pycache__ / .pyc and zero privacy/billing/em-dash/en-dash in modified/added files
checked = [
    "bin/factory_diff_classify.py",
    "bin/factory-gate",
    "bin/factory-state",
    "bin/factory-standalone",
    "bin/factory-run",
    "standards/factory-rules.md",
    "opencode/agents-src/factory-verifier.md",
]
for rel in checked:
    txt = open(os.path.join(repo, rel), encoding="utf-8").read()
    for bad in ("b"+"rian", "e"+"hmann", "en"+"lighten", "corp-"+"gateway"):
        assert bad not in txt.lower(), f"Privacy hit {bad} in {rel}"
    assert "\u2014" not in txt and "\u2013" not in txt, f"Em/en dash in {rel}"
    if rel == "bin/factory_diff_classify.py":
        assert ("c"+"ost") not in txt.lower(), f"Billing hit in {rel}"

for dp, dns, fns in os.walk(repo):
    assert "__pycache__" not in dns, f"__pycache__ in {dp}"
    for fn in fns:
        assert not fn.endswith(".pyc"), f".pyc in {dp}/{fn}"
print("PASS: zero __pycache__/.pyc, zero privacy/em-dash/en-dash hits")
PYHYG
ok "Hygiene, mode 0755, MANIFEST read-only, and OpenCode/Pi parity checks"

echo "=== SUMMARY: PASS=$PASS FAIL=$FAIL ==="
[ "$FAIL" -eq 0 ]
