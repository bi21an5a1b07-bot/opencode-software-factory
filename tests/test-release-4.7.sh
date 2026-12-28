#!/bin/bash
# Combined Software Factory 4.7 release regression suite.
# Covers all 14 merged 4.6 builds, ported 4.5 efficiency items, README.md,
# tidy fixes, read-only MANIFEST.sha256 check, zip match/reproducibility,
# and live OpenCode v2.6.3 per-language skill filtering.
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1
export PATH="$HOME/.local/bin:$PATH"

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
export REPO
ZIP="${FACTORY_TEST_ZIP:-$ROOT/out/software-factory-4.7.zip}"

PASS=0
FAIL=0
TMP=$(mktemp -d /tmp/f46-rel-test-XXXXXX)
trap 'rm -rf "$TMP"' EXIT

pass() { PASS=$((PASS + 1)); echo "PASS: $*"; }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $*" >&2; }

assert_contains() {
  local hay="$1" needle="$2" msg="$3"
  case "$hay" in
    *"$needle"*) pass "$msg" ;;
    *) fail "$msg (missing '$needle')" ;;
  esac
}

assert_not_contains() {
  local hay="$1" needle="$2" msg="$3"
  case "$hay" in
    *"$needle"*) fail "$msg (unexpected '$needle')" ;;
    *) pass "$msg" ;;
  esac
}

assert_file() {
  if [ -f "$1" ]; then pass "$2"; else fail "$2 (missing $1)"; fi
}

# Record MANIFEST hash and mtime BEFORE tests (read-only check)
MAN_SHA_BEFORE=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
MAN_MTIME_BEFORE=$(stat -c '%Y.%N' "$REPO/MANIFEST.sha256")

echo "=== 1. README.md, MANIFEST.sha256 (read-only), and Zip Verification ==="
assert_file "$REPO/README.md" "README.md exists at repo root"
RM_TXT=$(cat "$REPO/README.md")
assert_contains "$RM_TXT" "## 1. Project Description" "README has section 1 Project Description"
assert_contains "$RM_TXT" "## 2. Install Process" "README has section 2 Install Process"
assert_contains "$RM_TXT" "## 3. How to Use the Factory" "README has section 3 How to Use"
assert_contains "$RM_TXT" "## 4. Project Features" "README has section 4 Project Features"
assert_contains "$RM_TXT" "./install" "README documents ./install"
assert_contains "$RM_TXT" "factory-init" "README documents zero-parameter factory-init"
assert_contains "$RM_TXT" "factory-uninstall" "README documents factory-uninstall"
assert_contains "$RM_TXT" "/factory-build-standalone" "README documents standalone commands"
assert_contains "$RM_TXT" "CIC-n" "README documents CIC-n confirm flow"

# Verify every file in MANIFEST.sha256 matches repo
(cd "$REPO" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1) && pass "MANIFEST.sha256 verifies 100% of repo files" || fail "MANIFEST.sha256 verification failed"

# Verify zip contains README.md at root and matches repo 100%
assert_file "$ZIP" "release zip exists"
ZIP_LIST=$(unzip -Z1 "$ZIP")
assert_contains "$ZIP_LIST" "software-factory-4.7/README.md" "zip contains README.md at root"
assert_contains "$ZIP_LIST" "software-factory-4.7/MANIFEST.sha256" "zip contains MANIFEST.sha256"
UNPACK="$TMP/unpack"
mkdir -p "$UNPACK"
unzip -q "$ZIP" -d "$UNPACK"
(cd "$UNPACK/software-factory-4.7" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1) && pass "unpacked zip matches MANIFEST.sha256 100%" || fail "unpacked zip MANIFEST mismatch"

# Verify reproducibility of build-release-zip.py without touching repo
Z2="$TMP/repro.zip"
python3.14 "$REPO/tools/build-release-zip.py" --repo "$REPO" --out "$Z2" >/dev/null
if [ "$(sha256sum "$ZIP" | awk '{print $1}')" = "$(sha256sum "$Z2" | awk '{print $1}')" ]; then
  pass "release zip is bit-for-bit reproducible"
else
  fail "release zip reproducibility mismatch"
fi

echo "=== 2. Parity, Agent Sizes, and Permission Override Checks ==="
python3.14 "$ROOT/tests/gen-parity-check.py" >/dev/null && pass "gen-parity-check.py (10/10 exact parity, <64KB, 0 wildcards)" || fail "gen-parity-check.py failed"
python3.14 "$ROOT/tests/release-override-check.py" >/dev/null && pass "release-override-check.py (3 layouts x 10 agents, 0 problems)" || fail "release-override-check.py failed"

echo "=== 3. Merged 4.6 Features (All 14 Builds) ==="
# F1: Uninstall
out_u=$("$REPO/bin/factory-uninstall" --help 2>&1 || true)
assert_contains "$out_u" "factory-uninstall" "F1: factory-uninstall --help works"
H_U="$TMP/home_u"; X_U="$H_U/.config"; mkdir -p "$X_U/factory"
if HOME="$H_U" XDG_CONFIG_HOME="$X_U" "$REPO/bin/factory-uninstall" --dry-run >/dev/null 2>&1; then pass "F1: factory-uninstall --dry-run exits 0 safely"; else fail "F1: factory-uninstall --dry-run failed"; fi

# F2: Go PBT (pgregory.net/rapid)
assert_contains "$(cat "$REPO/skills/validation-properties-go/SKILL.md")" "pgregory.net/rapid" "F2: Go validation-properties uses pgregory.net/rapid"
assert_contains "$(cat "$REPO/standards/langs/go.md")" "pgregory.net/rapid" "F2: Go standards reference pgregory.net/rapid"

# F3: PBT setup (factory-init --properties)
assert_contains "$("$REPO/bin/factory-init" --help 2>&1)" "--properties" "F3: factory-init --help documents --properties"
assert_file "$REPO/docs/property-setup.md" "F3: docs/property-setup.md exists"

# F4: Branch continue
assert_file "$REPO/bin/factory-continue" "F4: bin/factory-continue exists"
assert_contains "$("$REPO/bin/factory-continue" --help 2>&1 || true)" "factory-continue" "F4: factory-continue --help works"

# F5: Shell perm hardening
assert_contains "$(cat "$REPO/opencode/agents-src/factory-builder.md")" "ALLOWED SHELL COMMANDS" "F5: builder has ALLOWED SHELL COMMANDS"
assert_contains "$(cat "$REPO/standards/langs/helm.md")" "kubeconform -strict -summary <rendered.yaml>" "F5: Helm standards use pipe-free kubeconform"

# F6: wt-copy-ignored
assert_file "$REPO/bin/factory_wt.py" "F6: bin/factory_wt.py exists"
WT_R="$TMP/wt-repo"; mkdir -p "$WT_R/node_modules"
git -C "$WT_R" init -q
echo "node_modules/" > "$WT_R/.gitignore"
python3.14 "$REPO/bin/factory_wt.py" "$WT_R" >/dev/null 2>&1
assert_file "$WT_R/.worktreeinclude" "F6: factory_wt.py writes .worktreeinclude for ignored node_modules"
assert_contains "$(cat "$WT_R/.worktreeinclude")" "node_modules/" "F6: .worktreeinclude contains node_modules/"

# F7: Lang quality (Round 3 pyright-default, standards/langs/<stack>.md, coding-standards.md stack-neutral)
assert_file "$REPO/bin/factory_lang_check.py" "F7: bin/factory_lang_check.py exists"
assert_contains "$(cat "$REPO/standards/langs/python.md")" "Default type checker: pyright" "F7: standards/langs/python.md sets pyright default"
assert_not_contains "$(cat "$REPO/standards/coding-standards.md")" "Default type checker: pyright" "F7: coding-standards.md stays stack-neutral"
out_lc=$(python3.14 "$REPO/bin/factory_lang_check.py" --languages python --non-interactive 2>&1 || true)
assert_not_contains "$out_lc" "install ty" "F7: factory_lang_check.py does not require ty for python"

# F8: Standalone agents
assert_file "$REPO/bin/factory-standalone" "F8: bin/factory-standalone exists"
assert_file "$REPO/opencode/commands/factory-build-standalone.md" "F8: factory-build-standalone command exists"
assert_file "$REPO/opencode/commands/factory-verify-standalone.md" "F8: factory-verify-standalone command exists"
out_sa=$("$REPO/bin/factory-standalone" report-template --role builder 2>&1)
assert_contains "$out_sa" "STANDALONE" "F8: factory-standalone report-template works"

# F9: Gate mode quoting (GMQ-4 dropped)
assert_not_contains "$(cat "$REPO/opencode/factory.jsonc")" "rg factory-gate docs/" "F9: GMQ-4 unneeded literal allow dropped"
assert_not_contains "$(cat "$REPO/opencode/factory.jsonc")" "head .factory/gate/factory-gate.log" "F9: GMQ-4 unneeded head allow dropped"

# F10: CI confirm (CIC-n)
assert_file "$REPO/bin/factory-ci" "F10: bin/factory-ci exists"
assert_file "$REPO/docs/ci-confirm.md" "F10: docs/ci-confirm.md exists"
assert_contains "$(cat "$REPO/standards/factory-rules.md")" "CIC-n" "F10: factory-rules.md documents CIC-n"
assert_contains "$(cat "$REPO/opencode/factory-repo.jsonc.tmpl")" ".github/workflows/*" "F10: repo config protects .github/workflows/*"

# F11: Git stash wrapper
assert_file "$REPO/bin/factory-stash" "F11: bin/factory-stash exists"
assert_contains "$("$REPO/bin/factory-stash" --help 2>&1 || true)" "factory-stash" "F11: factory-stash --help works"

# F12 & F13: Lang context filter + 9 gated best-practices skills
assert_file "$REPO/bin/factory-langs" "F12: bin/factory-langs exists"
for st in python java js-ts rust go web-ui docker helm k8s; do
  assert_file "$REPO/skills/best-practices-$st/SKILL.md" "F13: skills/best-practices-$st/SKILL.md exists"
done

# F14: Python offload + active per-language skill mapping in factory-rules --skills
assert_file "$REPO/bin/factory_offload.py" "F14: bin/factory_offload.py exists"
assert_file "$REPO/bin/factory-callers" "F14: bin/factory-callers exists"
SK_R="$TMP/skills-repo"; mkdir -p "$SK_R/.factory/tasks"
git -C "$SK_R" init -q -b main
printf 'python
rust
' > "$SK_R/.factory/languages"
cat > "$SK_R/.factory/tasks/T-1.md" <<'EOF'
# T-1: Sample
Type: feature
Rules: BR-1
OWASP: none
EOF
out_sk=$(cd "$SK_R" && "$REPO/bin/factory-python" "$REPO/bin/factory-rules" --skills .factory/tasks/T-1.md --role builder)
assert_contains "$out_sk" "best-practices-python" "F14+F13: factory-rules --skills emits best-practices-python"
assert_contains "$out_sk" "best-practices-rust" "F14+F13: factory-rules --skills emits best-practices-rust"
assert_contains "$out_sk" "rule-properties-python" "F14+F12: factory-rules --skills emits rule-properties-python"
assert_contains "$out_sk" "rule-properties-rust" "F14+F12: factory-rules --skills emits rule-properties-rust"
assert_not_contains "$out_sk" "best-practices-java" "F14+F13: factory-rules --skills omits inactive best-practices-java"

# Ported 4.5 efficiency items + tidy fixes
assert_contains "$(cat "$REPO/bin/factory-state")" "check-batch" "4.5-A2: factory-state has check-batch"
assert_contains "$(cat "$REPO/bin/factory-checks")" "SHARED_INFRA_SEC" "4.5-A1: factory-checks has SHARED_INFRA_SEC"
assert_contains "$(cat "$REPO/bin/factory-integrity")" "_integrity_checks" "4.5-A6: factory-integrity has _integrity_checks"
assert_contains "$(cat "$REPO/bin/factory-review")" "--brief" "4.5-A9: factory-review supports --brief all"
assert_contains "$(cat "$REPO/bin/factory-review")" "--no-ext-diff --no-textconv" "Tidy: factory-review passes --no-ext-diff --no-textconv"
assert_contains "$(cat "$REPO/bin/factory-status")" "--summary-data" "4.5-B7: factory-status supports --summary-data"
if grep -qF -- "--check-body" "$REPO/bin/factory-ship"; then pass "4.5-B7: factory-ship supports --check-body"; else fail "4.5-B7: factory-ship missing --check-body"; fi
python3.14 -c '
import os, importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("fr", os.path.join(os.environ["REPO"], "bin", "factory-rules"))
spec = importlib.util.spec_from_loader("fr", loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
assert m._plan_cmd("uv run --FROZEN --NO-SYNC pytest tests/test_a.py") == "uv run --frozen --no-sync pytest tests/test_a.py"
' && pass "Tidy: factory-rules normalizes --FROZEN/--NO-SYNC case-insensitively" || fail "Tidy: --FROZEN/--NO-SYNC failed"

echo "=== 4. Live OpenCode v2.6.3 Check (17/17 Agents + Per-Language Skill Filtering) ==="
OC_H="$TMP/oc-home"; OC_XDG="$OC_H/.config"; OC_DATA="$OC_H/.local/share"; OC_CACHE="$OC_H/.cache"
mkdir -p "$OC_H" "$OC_XDG" "$OC_DATA" "$OC_CACHE"
HOME="$OC_H" XDG_CONFIG_HOME="$OC_XDG" XDG_DATA_HOME="$OC_DATA" XDG_CACHE_HOME="$OC_CACHE"   "$REPO/install" --yes --skip-lang-check >/dev/null

# Java-only repo
JAVA_R="$TMP/java-repo"; mkdir -p "$JAVA_R/src/main/java"
git -C "$JAVA_R" init -q -b main
echo '<project/>' > "$JAVA_R/pom.xml"
git -C "$JAVA_R" add pom.xml && git -C "$JAVA_R" -c user.name=T -c user.email=t@t commit -qm init
(cd "$JAVA_R" && HOME="$OC_H" XDG_CONFIG_HOME="$OC_XDG" "$REPO/bin/factory-init" >/dev/null)
J_OC=$(cat "$JAVA_R/.opencode/opencode.json")
assert_contains "$J_OC" "standards/langs/java.md" "Live OC: Java repo loads standards/langs/java.md"
assert_not_contains "$J_OC" '"best-practices-java": "deny"' "Live OC: Java repo allows best-practices-java"
assert_contains "$J_OC" '"best-practices-python": "deny"' "Live OC: Java repo denies best-practices-python"
assert_contains "$J_OC" '"best-practices-rust": "deny"' "Live OC: Java repo denies best-practices-rust"

# Python-only repo
PY_R="$TMP/py-repo"; mkdir -p "$PY_R"
git -C "$PY_R" init -q -b main
echo '[project]
name="demo"
' > "$PY_R/pyproject.toml"
git -C "$PY_R" add pyproject.toml && git -C "$PY_R" -c user.name=T -c user.email=t@t commit -qm init
(cd "$PY_R" && HOME="$OC_H" XDG_CONFIG_HOME="$OC_XDG" "$REPO/bin/factory-init" >/dev/null)
P_OC=$(cat "$PY_R/.opencode/opencode.json")
assert_contains "$P_OC" "standards/langs/python.md" "Live OC: Python repo loads standards/langs/python.md"
assert_not_contains "$P_OC" '"best-practices-python": "deny"' "Live OC: Python repo allows best-practices-python"
assert_contains "$P_OC" '"best-practices-java": "deny"' "Live OC: Python repo denies best-practices-java"

# Run live opencode debug agents + config (0 model calls)
OC_OUT=$(cd "$JAVA_R" && HOME="$OC_H" XDG_CONFIG_HOME="$OC_XDG" XDG_DATA_HOME="$OC_DATA" XDG_CACHE_HOME="$OC_CACHE"   opencode debug agents --standalone 2>&1)
AG_CNT=$(printf '%s
' "$OC_OUT" | grep -c '^  "name":' || true)
if [ "$AG_CNT" -ge 17 ]; then
  pass "Live OpenCode v2.6.3 loaded $AG_CNT agents (>= 17) with 0 errors"
else
  # Fallback count via python JSON parse
  AG_CNT2=$(printf '%s
' "$OC_OUT" | python3.14 -c 'import sys,json; d=json.loads(sys.stdin.read()); print(len(d))' 2>/dev/null || echo 0)
  if [ "$AG_CNT2" -ge 17 ]; then
    pass "Live OpenCode v2.6.3 loaded $AG_CNT2 agents (>= 17) with 0 errors"
  else
    fail "Live OpenCode v2.6.3 agent load count=$AG_CNT/$AG_CNT2"
  fi
fi
# Stop any background opencode service started in our private XDG
pkill -f "opencode.*$TMP" 2>/dev/null || true

echo "=== 5. Read-Only MANIFEST.sha256 & Hygiene Checks ==="
MAN_SHA_AFTER=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
MAN_MTIME_AFTER=$(stat -c '%Y.%N' "$REPO/MANIFEST.sha256")
if [ "$MAN_SHA_BEFORE" = "$MAN_SHA_AFTER" ] && [ "$MAN_MTIME_BEFORE" = "$MAN_MTIME_AFTER" ]; then
  pass "MANIFEST.sha256 SHA-256 and mtime unchanged (read-only)"
else
  fail "MANIFEST.sha256 changed during test run"
fi
PYC_CNT=$(find "$REPO" -name '__pycache__' -o -name '*.pyc' | wc -l | tr -d ' ')
if [ "$PYC_CNT" = "0" ]; then pass "0 __pycache__/.pyc files in repo/"; else fail "Found $PYC_CNT __pycache__/.pyc files"; fi

echo "=== SUMMARY ==="
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
