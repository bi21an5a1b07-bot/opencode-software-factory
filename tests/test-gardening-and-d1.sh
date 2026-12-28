#!/usr/bin/env bash
# Comprehensive regression suite for Software Factory 4.7 gardening (W-01..W-11) and defect D-1.
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
REPO="${1:-}"
if [ -z "$REPO" ]; then if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi; fi
ZIP="${FACTORY_TEST_ZIP:-${2:-$ROOT/out/software-factory-4.7.zip}}"
PY="$REPO/bin/factory-python"

PASS=0
FAIL=0
ok() { echo "PASS: $1"; PASS=$((PASS + 1)); }
fail() { echo "FAIL: $1" >&2; FAIL=$((FAIL + 1)); }
check_eq() {
  if [ "$2" = "$3" ]; then ok "$1"; else fail "$1 (got=$2 want=$3)"; fi
}

MF_BEFORE=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
TMP=$(mktemp -d -t sf47-garden-XXXXXX)
trap 'rm -rf "$TMP"' EXIT

echo "=== 1. bin/check-repo-hygiene.py Clean PASS ==="
if "$PY" "$REPO/bin/check-repo-hygiene.py" --repo "$REPO" --tests "$ROOT/tests" >/dev/null 2>&1; then
  ok "HYG-1: bin/check-repo-hygiene.py passes cleanly on repo/ and tests/"
else
  fail "HYG-1: bin/check-repo-hygiene.py failed on clean repo"
fi

echo "=== 2. Defect D-1: run_kubeconform_check does not leak set -e ==="
# 2a. Direct unit test of run_kubeconform_check preserving $- (both set +e and set -e)
d1_unit=$(bash -c '
  set +e
  REPO="$1"
  KIT_BIN="$REPO/bin"
  nrun=0; fail=0; warns=0
  warn() { warns=$((warns + 1)); }
  kubeconform() { echo "Summary: 1 resource found - Valid: 1, Invalid: 0, Errors: 0, Skipped: 0"; return 0; }
  eval "$(sed -n "/^run_kubeconform_check()/,/^}/p" "$REPO/bin/factory-gate")"
  set +e
  run_kubeconform_check "test" "-" >/dev/null
  case "$-" in *e*) echo "LEAKED_E" ;; *) echo "CLEAN_NO_E" ;; esac
  set -e
  run_kubeconform_check "test" "-" >/dev/null
  case "$-" in *e*) echo "PRESERVED_E" ;; *) echo "LOST_E" ;; esac
' _ "$REPO")
case "$d1_unit" in *CLEAN_NO_E*) ok "D-1a: run_kubeconform_check does not enable set -e when caller has set +e" ;; *) fail "D-1a: leaked set -e ($d1_unit)" ;; esac
case "$d1_unit" in *PRESERVED_E*) ok "D-1b: run_kubeconform_check preserves set -e when caller has set -e" ;; *) fail "D-1b: did not preserve set -e ($d1_unit)" ;; esac

# 2b. Full behavioral test: stubbed kubeconform + failing kube-linter + failing trivy inside factory-gate full
D1_REPO="$TMP/d1-repo"
D1_STUBS="$TMP/d1-stubs"
mkdir -p "$D1_REPO/k8s" "$D1_REPO/.factory" "$D1_STUBS"
cat > "$D1_STUBS/kubeconform" <<'EOF'
#!/usr/bin/env bash
echo "Summary: 1 resource found - Valid: 1, Invalid: 0, Errors: 0, Skipped: 0"
exit 0
EOF
cat > "$D1_STUBS/kube-linter" <<'EOF'
#!/usr/bin/env bash
echo "KUBE_LINTER_FINDING_REPORTED: missing readOnlyRootFilesystem"
exit 1
EOF
cat > "$D1_STUBS/trivy" <<'EOF'
#!/usr/bin/env bash
echo "TRIVY_CONFIG_FINDING_REPORTED: KSV014 root filesystem not read-only"
exit 1
EOF
chmod 0755 "$D1_STUBS/kubeconform" "$D1_STUBS/kube-linter" "$D1_STUBS/trivy"
git -C "$D1_REPO" init -q -b main
git -C "$D1_REPO" config user.name "Test"
git -C "$D1_REPO" config user.email "test@example.com"
printf "init\n" > "$D1_REPO/README.md"
git -C "$D1_REPO" add README.md && git -C "$D1_REPO" commit -q -m "init"
printf "main\n" > "$D1_REPO/.factory/BASE"
cat > "$D1_REPO/k8s/deploy.yaml" <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo
spec:
  selector:
    matchLabels:
      app: demo
  template:
    metadata:
      labels:
        app: demo
    spec:
      containers:
        - name: app
          image: nginx:1.27
EOF
git -C "$D1_REPO" add k8s/deploy.yaml && git -C "$D1_REPO" commit -q -m "add k8s manifest"
d1_out=$(cd "$D1_REPO" && PATH="$D1_STUBS:$PATH" FACTORY_FRESH=1 "$REPO/bin/factory-gate" full --no-fail-fast --all 2>&1); d1_rc=$?
if [ "$d1_rc" -ne 0 ]; then ok "D-1c: factory-gate full fails when kube-linter/trivy report findings"; else fail "D-1c: expected non-zero exit (got 0)"; fi
case "$d1_out" in *KUBE_LINTER_FINDING_REPORTED*|*kube-linter*) ok "D-1d: kube-linter ran and reported after kubeconform" ;; *) fail "D-1d: kube-linter did not run after kubeconform" ;; esac
case "$d1_out" in *TRIVY_CONFIG_FINDING_REPORTED*|*trivy*) ok "D-1e: trivy ran and reported after kubeconform" ;; *) fail "D-1e: trivy did not run after kubeconform" ;; esac

echo "=== 3. W-01 & W-02: factory_git.py and bash factory_git ==="
"$PY" - "$REPO" "$D1_REPO" <<'PY'
import os, sys
repo, d1 = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "bin"))
import factory_git
os.environ["GIT_EXTERNAL_DIFF"] = "/bin/false"
os.environ["GIT_DIFF_OPTS"] = "--exit-code"
os.environ["GIT_CONFIG_COUNT"] = "1"
os.environ["GIT_INDEX_FILE"] = "/tmp/fake-idx"
os.environ["GIT_DIR"] = "/nonexistent-git-dir"
c1 = factory_git.clean_git_env(keep_routing=False)
assert not any(k.startswith("GIT_") for k in c1), f"unstripped GIT_*: {c1}"
c2 = factory_git.clean_git_env(keep_routing=True)
assert c2.get("GIT_INDEX_FILE") == "/tmp/fake-idx" and "GIT_EXTERNAL_DIFF" not in c2 and "GIT_CONFIG_COUNT" not in c2
p = factory_git.run_git(["diff", "--name-only", "HEAD~1", "HEAD"], cwd=d1)
assert p.returncode == 0 and "k8s/deploy.yaml" in p.stdout, f"diff failed: {p.returncode} {p.stdout}"
try:
    factory_git.validate_ref("--upload-pack=id")
    raise AssertionError("leading dash ref accepted")
except ValueError:
    pass
assert factory_git.resolve_commit("--all", cwd=d1) is None
assert factory_git.merge_base("-bad", "HEAD", cwd=d1) is None
assert factory_git.resolve_commit("HEAD", cwd=d1) is not None
PY
check_eq "W-01/W-02: factory_git strips GIT_* and blocks leading-dash refs" "$?" "0"

sh_git_out=$(bash -c '
  set -eu
  . "$1/bin/factory-env.sh"
  export GIT_EXTERNAL_DIFF=/bin/false GIT_CONFIG_COUNT=1 GIT_DIR=/nonexistent
  factory_git -C "$2" rev-parse --show-toplevel
  if factory_git_validate_ref "-bad"; then exit 9; fi
' _ "$REPO" "$D1_REPO" 2>&1)
check_eq "W-01/W-02: bash factory_git strips hostile GIT_* and validates refs" "$?" "0"

echo "=== 4. W-03: factory_lock.safe_atomic_write / safe_open_write symlink defense ==="
"$PY" - "$REPO" "$TMP" <<'PY'
import os, sys
repo, tmp = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "bin"))
import factory_lock
wroot = os.path.join(tmp, "w03-root")
outside = os.path.join(tmp, "outside.txt")
os.makedirs(wroot, exist_ok=True)
open(outside, "w").write("ORIGINAL")
# Normal write succeeds
ok_path = os.path.join(wroot, "sub", "ok.txt")
factory_lock.safe_atomic_write(ok_path, "HELLO", mode=0o600, root=wroot)
assert open(ok_path).read() == "HELLO"
# Symlink target refused
sym_leaf = os.path.join(wroot, "leaf.txt")
os.symlink(outside, sym_leaf)
for fn in (lambda: factory_lock.safe_atomic_write(sym_leaf, "PWN", root=wroot), lambda: factory_lock.safe_open_write(sym_leaf, "w", root=wroot)):
    try:
        fn()
        raise AssertionError("symlink leaf write succeeded")
    except (PermissionError, OSError):
        pass
# Symlink ancestor directory refused
sym_dir = os.path.join(wroot, "esc")
os.symlink(tmp, sym_dir)
try:
    factory_lock.safe_atomic_write(os.path.join(sym_dir, "outside.txt"), "PWN", root=wroot)
    raise AssertionError("symlink ancestor write succeeded")
except (PermissionError, OSError):
    pass
assert open(outside).read() == "ORIGINAL"
PY
check_eq "W-03: safe_atomic_write and safe_open_write block symlink leaf and ancestor escapes" "$?" "0"

echo "=== 4b. G-1: Symlinked parents above root and symlinked ancestors inside root ==="
"$PY" - "$REPO" "$TMP" <<'PY'
import ast, importlib.machinery, importlib.util, os, sys
repo, tmp = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "bin"))
import factory_lock

base = os.path.join(tmp, "g1")
real = os.path.join(base, "private-tmp")
os.makedirs(os.path.join(real, "repo"))
alias = os.path.join(base, "tmp")
os.symlink(real, alias)

def opened(path, root=None):
    with factory_lock.safe_open_write(path, "w", root=root) as f:
        f.write("OPEN")

def refused(fn):
    try:
        result = fn()
    except PermissionError:
        return
    if hasattr(result, "close"):
        result.close()
    raise AssertionError("unsafe write succeeded")

# Standalone writes directly in a symlinked parent succeed.
factory_lock.safe_atomic_write(os.path.join(alias, "standalone.txt"), "ATOMIC")
opened(os.path.join(alias, "standalone-open.txt"))
factory_lock.atomic_write(os.path.join(alias, "legacy.txt"), "LEGACY")
assert open(os.path.join(real, "standalone.txt")).read() == "ATOMIC"
assert open(os.path.join(real, "standalone-open.txt")).read() == "OPEN"
assert open(os.path.join(real, "legacy.txt")).read() == "LEGACY"

# A symlink above the root is allowed, with either spelling of root and path.
aroot = os.path.join(alias, "repo")
rroot = os.path.join(real, "repo")
for i, (root, prefix) in enumerate(((aroot, aroot), (aroot, rroot), (rroot, aroot), (rroot, rroot))):
    a = os.path.join(prefix, ".factory", "gate", "a%d" % i)
    b = os.path.join(prefix, ".factory", "gate", "b%d" % i)
    factory_lock.safe_atomic_write(a, "A", root=root)
    opened(b, root=root)
    assert open(a).read() == "A" and open(b).read() == "OPEN"

# Standalone writes still refuse symlink and dangling symlink targets.
outside = os.path.join(base, "outside.txt")
with open(outside, "w") as f:
    f.write("ORIGINAL")
leaf = os.path.join(alias, "leaf")
dangling = os.path.join(alias, "dangling")
missing = os.path.join(base, "missing")
os.symlink(outside, leaf)
os.symlink(missing, dangling)
for target in (leaf, dangling):
    refused(lambda: factory_lock.safe_atomic_write(target, "BAD"))
    refused(lambda: opened(target))
assert open(outside).read() == "ORIGINAL" and not os.path.exists(missing)

# A symlinked grandparent inside root is refused.
evil = os.path.join(base, "evil")
os.makedirs(os.path.join(evil, "gate"))
badroot = os.path.join(base, "badrepo")
os.makedirs(badroot)
os.symlink(evil, os.path.join(badroot, ".factory"))
marker = os.path.join(badroot, ".factory", "gate", "marker.txt")
for root in (badroot, None):
    refused(lambda: factory_lock.safe_atomic_write(marker, "BAD", root=root))
    refused(lambda: factory_lock.atomic_write(marker, "BAD", root=root))
    refused(lambda: opened(marker, root=root))
    refused(lambda: factory_lock.create_new(marker, "BAD", root=root))

# Internal symlinks, parent symlinks, and paths outside root are also refused.
os.makedirs(os.path.join(rroot, "inside"))
os.symlink(os.path.join(rroot, "inside"), os.path.join(rroot, "internal"))
refused(lambda: factory_lock.safe_atomic_write(os.path.join(rroot, "internal", "x"), "BAD", root=rroot))
refused(lambda: opened(os.path.join(rroot, "internal", "x"), root=rroot))
refused(lambda: factory_lock.safe_atomic_write(os.path.join(base, "escape.txt"), "BAD", root=rroot))
refused(lambda: opened(os.path.join(rroot, "..", "escape.txt"), root=rroot))
assert not os.path.exists(os.path.join(base, "escape.txt"))

# Real callers refuse the same grandparent symlink.
loader = importlib.machinery.SourceFileLoader("g1_factory_security", os.path.join(repo, "bin", "factory-security"))
spec = importlib.util.spec_from_loader(loader.name, loader)
security = importlib.util.module_from_spec(spec)
loader.exec_module(security)
refused(lambda: security.log(badroot, "BAD"))
security.log(aroot, "GOOD")
assert "GOOD" in open(os.path.join(rroot, security.LOGFILE)).read()

import factory_wt
refused(lambda: factory_wt.write_atomic(marker, "BAD", root=badroot))
factory_wt.write_atomic(os.path.join(aroot, ".factory", "wt.txt"), "WT", root=aroot)
assert open(os.path.join(rroot, ".factory", "wt.txt")).read() == "WT"
assert os.listdir(evil) == ["gate"] and os.listdir(os.path.join(evil, "gate")) == []

# Every write helper call in bin/ and tools/ declares its root.
for sub in ("bin", "tools"):
    for fn in sorted(os.listdir(os.path.join(repo, sub))):
        p = os.path.join(repo, sub, fn)
        if not os.path.isfile(p) or (sub == "bin" and fn == "factory_lock.py"):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "factory_lock"
                    and node.func.attr in ("safe_atomic_write", "safe_open_write", "atomic_write", "create_new")):
                assert any(k.arg == "root" for k in node.keywords), f"{sub}/{fn}:{node.lineno} has no root"
PY
check_eq "G-1: writes allow symlinks above root and refuse symlinks inside root" "$?" "0"

echo "=== 4c. G-2: factory-python with an empty environment ==="
g2_out=$(env -i PATH="$PATH" "$REPO/bin/factory-python" -V 2>&1); g2_rc=$?
check_eq "G-2a: factory-python -V exits 0 when HOME is unset" "$g2_rc" "0"
if printf '%s\n' "$g2_out" | grep -Eq '^Python 3\.(1[4-9]|[2-9][0-9])(\.|$)'; then
  ok "G-2b: factory-python reports Python 3.14 or newer"
else
  fail "G-2b: unexpected Python output: $g2_out"
fi
env -i PATH="$PATH" bash -c 'set -eu; cd "$(dirname "$1")"; . ./factory-env.sh; factory_git --version' _ "$REPO/bin/factory-env.sh" >/dev/null 2>&1
check_eq "G-2c: factory-env.sh loads under set -eu with an empty environment" "$?" "0"

echo "=== 5. W-04: OpenCode factory-path.js strips all 5 STRIPPED_ENV_VARS ==="
node -e '
import(process.argv[1]).then(async (m) => {
  let hook = null;
  await m.default.setup({ shell: { hook: async (ev, fn) => { if (ev === "create.before") hook = fn; } } });
  if (!hook) process.exit(2);
  const env = { PATH: "/usr/bin", FACTORY_MODELS_CMD: "x", _FACTORY_PATH_APPLIED: "1", FACTORY_HOOK: "1", FACTORY_STATE_FILE: "/tmp/x", FACTORY_GATE_PENDING: "1" };
  hook({ cwd: "/tmp", env });
  for (const k of ["FACTORY_MODELS_CMD", "_FACTORY_PATH_APPLIED", "FACTORY_HOOK", "FACTORY_STATE_FILE", "FACTORY_GATE_PENDING"]) {
    if (k in env) { console.error("NOT STRIPPED:", k); process.exit(3); }
  }
}).catch((e) => { console.error(e); process.exit(1); });
' "$REPO/opencode/plugins/factory-path.js"
check_eq "W-04: OpenCode factory-path.js strips all 5 shared STRIPPED_ENV_VARS" "$?" "0"

echo "=== 6. W-06: bin/factory-protected lists all CI patterns ==="
fp_out=$(cd "$D1_REPO" && "$REPO/bin/factory-protected")
for pat in ".gitlab-ci.yml" ".github/workflows/" "Jenkinsfile" "azure-pipelines*.yml" ".circleci/" ".buildkite/" ".travis.yml" "bitbucket-pipelines.yml" ".drone.yml" ".woodpecker*" ".cirrus.yml"; do
  if printf "%s\n" "$fp_out" | grep -qxF -- "$pat"; then ok "W-06: factory-protected emits $pat"; else fail "W-06: factory-protected missing $pat"; fi
done

echo "=== 7. W-08: On-disk and inside-zip 0755/0644 modes ==="
"$PY" - "$REPO" "$ZIP" <<'PY'
import os, stat, sys, zipfile
repo, zpath = sys.argv[1], sys.argv[2]
assert stat.S_IMODE(os.lstat(os.path.join(repo, "tools/gen_pi.py")).st_mode) == 0o755
assert stat.S_IMODE(os.lstat(os.path.join(repo, "bin/check-repo-hygiene.py")).st_mode) == 0o755
with zipfile.ZipFile(zpath, "r") as zf:
    for zi in zf.infolist():
        rel = zi.filename.split("/", 1)[1]
        mode = (zi.external_attr >> 16) & 0o7777
        if rel in ("install", "hooks/dispatch", "tools/build-release-zip.py", "tools/gen_pi.py") or rel.startswith("bin/") or rel.startswith("hooks/") or open(os.path.join(repo, rel), "rb").read(2) == b"#!":
            assert mode == 0o755, f"zip {rel} mode {oct(mode)} != 0o755"
        else:
            assert mode == 0o644, f"zip {rel} mode {oct(mode)} != 0o644"
PY
check_eq "W-08: all executable scripts are 0755 on disk and inside zip (including tools/gen_pi.py)" "$?" "0"

echo "=== 8. Negative tests for bin/check-repo-hygiene.py and build-release-zip.py wiring ==="
NEG_ROOT="$TMP/neg"
mkdir -p "$NEG_ROOT/tests"
mkdir -p "$NEG_ROOT/repo" && (cd "$REPO" && tar --exclude=./.git --exclude=./tests -cf - .) | (tar -xf - -C "$NEG_ROOT/repo")
# 8a. W-08 mode drift blocks BOTH check-repo-hygiene.py and build-release-zip.py
chmod 0644 "$NEG_ROOT/repo/tools/gen_pi.py"
neg_hyg=$("$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_hyg" | grep -q "W-08:"; then ok "NEG W-08: check-repo-hygiene.py catches mode drift"; else fail "NEG W-08: missed mode drift"; fi
neg_zip=$("$PY" "$NEG_ROOT/repo/tools/build-release-zip.py" --repo "$NEG_ROOT/repo" --out "$TMP/bad.zip" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_zip" | grep -q "W-08:"; then ok "NEG W-08: build-release-zip.py refuses mode drift"; else fail "NEG W-08: build-release-zip.py did not refuse mode drift"; fi
chmod 0755 "$NEG_ROOT/repo/tools/gen_pi.py"

# 8b. W-01 raw git subprocess call rejected by check-repo-hygiene.py AND build-release-zip.py
cat > "$NEG_ROOT/repo/bin/tmp_bad_git.py" <<'EOF'
#!/usr/bin/env python3
import subprocess
subprocess.run(["git", "status"])
EOF
chmod 0755 "$NEG_ROOT/repo/bin/tmp_bad_git.py"
neg_w01=$("$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_w01" | grep -q "W-01:"; then ok "NEG W-01: check-repo-hygiene.py rejects raw git subprocess"; else fail "NEG W-01: missed raw git"; fi
neg_w01z=$("$PY" "$NEG_ROOT/repo/tools/build-release-zip.py" --repo "$NEG_ROOT/repo" --out "$TMP/bad2.zip" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_w01z" | grep -q "W-01:"; then ok "NEG W-01: build-release-zip.py wired hygiene gate blocks raw git"; else fail "NEG W-01: zip gate did not block raw git"; fi
rm -f "$NEG_ROOT/repo/bin/tmp_bad_git.py"

# 8c. W-03 raw write open() rejected
cat > "$NEG_ROOT/repo/bin/tmp_bad_write.py" <<'EOF'
#!/usr/bin/env python3
open("/tmp/x", "w").write("bad")
EOF
chmod 0755 "$NEG_ROOT/repo/bin/tmp_bad_write.py"
neg_w03=$("$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_w03" | grep -q "W-03:"; then ok "NEG W-03: check-repo-hygiene.py rejects raw write open()"; else fail "NEG W-03: missed raw write open"; fi
rm -f "$NEG_ROOT/repo/bin/tmp_bad_write.py"

# 8d. W-05 hardcoded build path in tests/ rejected
printf "#!/bin/bash\nX=/workspace/%s-old/repo\n" "factory-4.7" > "$NEG_ROOT/tests/bad-path.sh"
neg_w05=$("$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_w05" | grep -q "W-05:"; then ok "NEG W-05: check-repo-hygiene.py rejects hardcoded test path"; else fail "NEG W-05: missed hardcoded path"; fi
rm -f "$NEG_ROOT/tests/bad-path.sh"

# 8e. W-11 unused import rejected
cat > "$NEG_ROOT/repo/bin/tmp_unused.py" <<'EOF'
#!/usr/bin/env python3
import platform
print("hi")
EOF
chmod 0755 "$NEG_ROOT/repo/bin/tmp_unused.py"
neg_w11=$("$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" 2>&1); rc=$?
if [ "$rc" -ne 0 ] && printf "%s" "$neg_w11" | grep -q "W-11:"; then ok "NEG W-11: check-repo-hygiene.py rejects unused import"; else fail "NEG W-11: missed unused import"; fi
rm -f "$NEG_ROOT/repo/bin/tmp_unused.py"

# 8f. G-3 / W-11 unused private functions rejected in bin/ and tools/
for g3_dir in bin tools; do
  g3_file="$NEG_ROOT/repo/$g3_dir/tmp_dead_helper.py"
  cat > "$g3_file" <<'EOF'
#!/usr/bin/env python3
def _g3_planted_unused_helper():
    return 1
EOF
  chmod 0755 "$g3_file"
  g3_out=$("$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" 2>&1); rc=$?
  if [ "$rc" -ne 0 ] && printf '%s' "$g3_out" | grep -q "W-11: Unused private function _g3_planted_unused_helper"; then
    ok "G-3: check-repo-hygiene.py rejects an unused private function in $g3_dir/"
  else
    fail "G-3: missed unused private function in $g3_dir/ ($g3_out)"
  fi
  printf '\nprint(_g3_planted_unused_helper())\n' >> "$g3_file"
  if "$PY" "$NEG_ROOT/repo/bin/check-repo-hygiene.py" --repo "$NEG_ROOT/repo" --tests "$NEG_ROOT/tests" >/dev/null 2>&1; then
    ok "G-3: check-repo-hygiene.py accepts a referenced private function in $g3_dir/"
  else
    fail "G-3: rejected referenced private function in $g3_dir/"
  fi
  rm -f "$g3_file"
done

echo "=== 9. Read-only MANIFEST.sha256 and Repo Hygiene ==="
MF_AFTER=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
check_eq "HYG-2: MANIFEST.sha256 unchanged after test run (read-only)" "$MF_AFTER" "$MF_BEFORE"
pycaches=$(find "$REPO" -name "__pycache__" -o -name "*.pyc" | wc -l | tr -d " ")
check_eq "HYG-3: zero __pycache__ or .pyc files in repo/" "$pycaches" "0"

echo "=== SUMMARY: PASS=$PASS FAIL=$FAIL ==="
[ "$FAIL" -eq 0 ]
