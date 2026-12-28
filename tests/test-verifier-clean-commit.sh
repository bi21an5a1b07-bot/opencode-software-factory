#!/usr/bin/env bash
# Targeted regression tests for factory-verifier-commit (Software Factory 4.6).
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
HELPER="$REPO/bin/factory-verifier-commit"
PASS=0
FAIL=0

pass() { PASS=$((PASS + 1)); printf "PASS: %s\n" "$1"; }
fail() { FAIL=$((FAIL + 1)); printf "FAIL: %s\n" "$1" >&2; }

assert_eq() {
  local got="$1" want="$2" msg="$3"
  if [ "$got" = "$want" ]; then pass "$msg"; else fail "$msg (got=$got want=$want)"; fi
}

assert_contains() {
  local hay="$1" needle="$2" msg="$3"
  if printf "%s" "$hay" | grep -qF -- "$needle"; then pass "$msg"; else fail "$msg (missing: $needle)"; fi
}

TMP=$(mktemp -d "${TMPDIR:-/tmp}/f46-vcc-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

make_repo() {
  local dir="$1"
  mkdir -p "$dir"
  (
    cd "$dir"
    git init -q -b main
    git config user.name "Test Verifier"
    git config user.email "verifier@example.invalid"
    mkdir -p src
    printf "def ok():\n    return 1\n" > src/app.py
    git add src/app.py
    git commit -q -m "init"
  )
}

# 1. Helper exists and is executable
if [ -x "$HELPER" ]; then pass "bin/factory-verifier-commit exists and is executable"; else fail "helper missing/not executable"; fi

# 2. Multi-stack acceptance test staging & commit
R1="$TMP/r1"
make_repo "$R1"
(
  cd "$R1"
  mkdir -p tests/acceptance pkg src/acceptanceTest/java/com/acme \
    src/test/java/com/acme/acceptance src/test/kotlin/com/acme/acceptance web
  printf "def test_ac_1(): assert True\n" > tests/acceptance/test_ac_1_order.py
  printf "def test_ac_2(): assert True\n" > pkg/test_acceptance_auth.py
  printf "package pkg\n" > pkg/acceptance_test.go
  printf "package pkg\n" > pkg/billing_acceptance_test.go
  printf "class OrderTest {}\n" > src/acceptanceTest/java/com/acme/OrderTest.java
  printf "class UserTest {}\n" > src/test/java/com/acme/acceptance/UserTest.java
  printf "class UserKtTest {}\n" > src/test/kotlin/com/acme/acceptance/UserKtTest.kt
  printf "class OrderAcceptanceTest {}\n" > src/test/java/com/acme/OrderAcceptanceTest.java
  printf "class AuthAcceptanceTest {}\n" > src/test/kotlin/com/acme/AuthAcceptanceTest.kt
  printf "test(\"ac\", () => {})\n" > web/checkout.acceptance.test.ts
  printf "test(\"ac\", () => {})\n" > web/login.acceptance.spec.tsx
  printf "fn main() {}\n" > tests/acceptance/main.rs
  printf "fn main() {}\n" > tests/auth_acceptance.rs
)
out1=$(cd "$R1" && "$HELPER" T-1 2>&1) && rc1=0 || rc1=$?
assert_eq "$rc1" "0" "multi-stack acceptance tests commit exits 0"
assert_contains "$out1" "committed 13 acceptance test file(s)" "multi-stack committed all 13 files"
st1=$(cd "$R1" && git status --porcelain=v1 -uall)
assert_eq "$st1" "" "worktree clean after multi-stack commit"
msg1=$(cd "$R1" && git log -1 --format="%B")
assert_contains "$msg1" "T-1: acceptance tests" "commit subject matches T-1: acceptance tests"
assert_contains "$msg1" "Factory-Role: verifier" "commit has Factory-Role: verifier trailer"

# 3. --check passes on clean worktree and idempotent commit on clean worktree
out_chk=$(cd "$R1" && "$HELPER" --check 2>&1) && rc_chk=0 || rc_chk=$?
assert_eq "$rc_chk" "0" "--check exits 0 on clean worktree"
assert_contains "$out_chk" "clean at" "--check reports clean"

head_before=$(cd "$R1" && git rev-parse HEAD)
out_idem=$(cd "$R1" && "$HELPER" T-1 2>&1) && rc_idem=0 || rc_idem=$?
head_after=$(cd "$R1" && git rev-parse HEAD)
assert_eq "$rc_idem" "0" "idempotent run on clean worktree exits 0"
assert_contains "$out_idem" "clean (nothing to commit)" "idempotent run reports clean"
assert_eq "$head_after" "$head_before" "idempotent run creates no empty commit"

# 4. Step-3 fix-and-recommit flow (--fix)
printf "def test_ac_1(): assert 1 == 1\n" > "$R1/tests/acceptance/test_ac_1_order.py"
out_dirty=$(cd "$R1" && "$HELPER" --check 2>&1) && rc_dirty=0 || rc_dirty=$?
assert_eq "$rc_dirty" "1" "--check exits 1 when acceptance test modified"
assert_contains "$out_dirty" "dirty worktree" "--check reports dirty worktree"

out_fix=$(cd "$R1" && "$HELPER" T-1 --fix 2>&1) && rc_fix=0 || rc_fix=$?
assert_eq "$rc_fix" "0" "step-3 --fix commit exits 0"
assert_contains "$out_fix" "committed 1 acceptance test file(s)" "--fix reports committed 1 file"
st_fix=$(cd "$R1" && git status --porcelain=v1 -uall)
assert_eq "$st_fix" "" "worktree clean after --fix commit"
msg_fix=$(cd "$R1" && git log -1 --format="%B")
assert_contains "$msg_fix" "T-1: fix acceptance tests" "--fix subject matches"
assert_contains "$msg_fix" "Factory-Role: verifier" "--fix has Factory-Role: verifier trailer"

# 5. Fail-closed rejections: denied paths, product source, protected paths, junk, already-staged
check_reject() {
  local label="$1" relpath="$2" pre_stage="${3:-0}"
  local rdir
  rdir="$TMP/rej_$(printf "%s" "$label" | tr -c "A-Za-z0-9_" "_")"
  make_repo "$rdir"
  mkdir -p "$rdir/$(dirname "$relpath")" "$rdir/tests/acceptance"
  printf "x\n" > "$rdir/$relpath"
  printf "def test_ok(): assert True\n" > "$rdir/tests/acceptance/test_ac_1.py"
  if [ "$pre_stage" = "1" ]; then
    (cd "$rdir" && git add -- "$relpath")
  fi
  local hb ha rc out staged_after
  hb=$(cd "$rdir" && git rev-parse HEAD)
  out=$(cd "$rdir" && "$HELPER" T-2 2>&1) && rc=0 || rc=$?
  ha=$(cd "$rdir" && git rev-parse HEAD)
  if [ "$rc" -eq 1 ] && [ "$hb" = "$ha" ]; then
    pass "rejects $label (rc=$rc, HEAD unchanged)"
  else
    fail "should reject $label (rc=$rc, out=$out)"
  fi
  if [ "$pre_stage" = "0" ]; then
    staged_after=$(cd "$rdir" && git diff --cached --name-only)
    assert_eq "$staged_after" "" "reject $label stages nothing"
  fi
}

check_reject "dot-factory" ".factory/tasks/T-2.md"
check_reject "dot-factory-acceptance" ".factory/acceptance/sneak.py"
check_reject "dot-opencode" ".opencode/opencode.jsonc"
check_reject "dot-opencode-acceptance" ".opencode/acceptance/sneak.py"
check_reject "business-rules" "business-rules/BR-1.md"
check_reject "business-rules-acceptance" "business-rules/acceptance/sneak.py"
check_reject "gitlab-ci" ".gitlab-ci.yml"
check_reject "gitlab-dir" ".gitlab/ci.yml"
check_reject "github-workflow" ".github/workflows/ci.yml"
check_reject "product-source-py" "src/app.py"
check_reject "product-acceptance-py" "src/acceptance.py"
check_reject "product-acceptance-go" "pkg/acceptance.go"
check_reject "product-acceptance-java" "src/main/java/com/acme/AcceptanceService.java"
check_reject "untracked-junk" "tmp.txt"
check_reject "already-staged-product" "src/app.py" "1"

# 5b. VCC-1: case variants of denied names inside acceptance folders are rejected
check_reject "vcc1-gitlab-ci-upper" "tests/acceptance/.GITLAB-CI.YML"
check_reject "vcc1-env-upper" "tests/acceptance/.ENV"
check_reject "vcc1-factory-dir-mixed" "tests/acceptance/.Factory/evil.py"
check_reject "vcc1-business-rules-mixed" "tests/acceptance/Business-Rules/evil.md"
check_reject "vcc1-jenkinsfile-lower" "tests/acceptance/jenkinsfile"

# 5c. VCC-2: git control files under acceptance folders are rejected (any case)
check_reject "vcc2-gitattributes" "tests/acceptance/.gitattributes"
check_reject "vcc2-gitmodules" "tests/acceptance/.gitmodules"
check_reject "vcc2-gitattributes-upper" "tests/acceptance/.GITATTRIBUTES"
check_reject "vcc2-gitmodules-upper" "tests/acceptance/.GITMODULES"

# 5d. VCC-4: .gitignore (any case) under acceptance folders is rejected
check_reject "vcc4-gitignore" "tests/acceptance/.gitignore"
check_reject "vcc4-gitignore-upper" "tests/acceptance/.GITIGNORE"

# 5e. VCC-5: denied names with a trailing space, NBSP, or dot are rejected
check_reject "vcc5-trailing-space" "tests/acceptance/.gitlab-ci.yml "
check_reject "vcc5-trailing-nbsp" "tests/acceptance/.gitlab-ci.yml"$'\xc2\xa0'
check_reject "vcc5-trailing-dot" "tests/acceptance/.gitlab-ci.yml."
# 6. Protected path from .factory/protected-paths.txt inside tests/acceptance/
RPROT="$TMP/rprot"
make_repo "$RPROT"
mkdir -p "$RPROT/.factory" "$RPROT/tests/acceptance"
printf ".factory/\n" >> "$RPROT/.git/info/exclude"
printf "tests/acceptance/locked.py\n" > "$RPROT/.factory/protected-paths.txt"
printf "def test_locked(): assert True\n" > "$RPROT/tests/acceptance/locked.py"
out_prot=$(cd "$RPROT" && "$HELPER" T-3 2>&1) && rc_prot=0 || rc_prot=$?
if [ "$rc_prot" -ne 0 ]; then pass "rejects custom protected path inside tests/acceptance/"; else fail "failed to reject custom protected path ($out_prot)"; fi
assert_contains "$out_prot" "protected path" "protected path error message mentions protected path"

# 7. Symlink escapes (leaf symlink and parent directory symlink)
RSYM1="$TMP/rsym1"
make_repo "$RSYM1"
mkdir -p "$RSYM1/tests/acceptance"
ln -s /etc/hosts "$RSYM1/tests/acceptance/link.py"
out_s1=$(cd "$RSYM1" && "$HELPER" T-4 2>&1) && rc_s1=0 || rc_s1=$?
if [ "$rc_s1" -ne 0 ]; then pass "rejects symlink leaf in acceptance dir"; else fail "failed to reject symlink leaf ($out_s1)"; fi
assert_contains "$out_s1" "symlink" "symlink leaf error mentions symlink"

RSYM2="$TMP/rsym2"
make_repo "$RSYM2"
mkdir -p "$TMP/outside_dir" "$RSYM2/tests"
printf "def test_ext(): assert True\n" > "$TMP/outside_dir/test_ac_1.py"
ln -s "$TMP/outside_dir" "$RSYM2/tests/acceptance"
out_s2=$(cd "$RSYM2" && "$HELPER" T-4 2>&1) && rc_s2=0 || rc_s2=$?
if [ "$rc_s2" -ne 0 ]; then pass "rejects symlink parent dir"; else fail "failed to reject symlink parent dir ($out_s2)"; fi

# 8. Invalid task IDs rejected
for bad_id in "--bad" "T 1" "T;id" "../T1"; do
  rc_bad=0
  (cd "$R1" && "$HELPER" "$bad_id" >/dev/null 2>&1) || rc_bad=$?
  if [ "$rc_bad" -ne 0 ]; then pass "rejects invalid task id: $bad_id"; else fail "accepted invalid task id: $bad_id"; fi
done

# 9. GIT_* env stripping and core.fsmonitor=false safety
RENV="$TMP/renv"
make_repo "$RENV"
mkdir -p "$RENV/tests/acceptance"
printf "def test_env(): assert True\n" > "$RENV/tests/acceptance/test_ac_env.py"
out_env=$(
  cd "$RENV" && \
  GIT_DIR=/nonexistent/gitdir \
  GIT_WORK_TREE=/tmp \
  GIT_INDEX_FILE=/nonexistent/index \
  GIT_EXTERNAL_DIFF=false \
  GIT_CONFIG_PARAMETERS="'core.fsmonitor=/nonexistent/evil'" \
  "$HELPER" T-5 2>&1
) && rc_env=0 || rc_env=$?
assert_eq "$rc_env" "0" "succeeds with hostile GIT_* env vars stripped"
assert_contains "$out_env" "committed 1 acceptance test file(s)" "committed cleanly despite hostile GIT_* env"

# 10. End-to-end integration with factory-checks, factory-state, and factory-status
RE2E="$TMP/re2e"
make_repo "$RE2E"
mkdir -p "$RE2E/.factory/checks" "$RE2E/.factory/requests"
printf ".factory/\n.opencode/\n" >> "$RE2E/.git/info/exclude"
mkdir -p "$RE2E/tests/acceptance"
printf "def test_ac_1_ok():\n    assert 1 + 1 == 2\n" > "$RE2E/tests/acceptance/test_ac_1_ok.py"

(cd "$RE2E" && "$HELPER" T-1 >/dev/null)
e2e_sha=$(cd "$RE2E" && git rev-parse HEAD)
e2e_dirty=$(cd "$RE2E" && git status --porcelain=v1 -uall)
assert_eq "$e2e_dirty" "" "E2E: worktree clean after factory-verifier-commit"

(cd "$RE2E" && "$REPO/bin/factory-checks" >/dev/null 2>&1 || true)
if [ -f "$RE2E/.factory/checks/$e2e_sha.txt" ]; then
  pass "E2E: factory-checks wrote .factory/checks/<sha>.txt on clean commit"
else
  fail "E2E: factory-checks did not write .factory/checks/$e2e_sha.txt"
fi

st_json=$(cd "$RE2E" && "$REPO/bin/factory-python" -c '
import importlib.machinery, importlib.util
spec = importlib.util.spec_from_loader("fs", importlib.machinery.SourceFileLoader("fs", "'"$REPO"'/bin/factory-state"))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
s = mod.states()
print(s["head"], s["clean"])
')
assert_eq "$st_json" "$e2e_sha 1" "E2E: factory-state sees clean=1 on verifier commit SHA"

# 11. Installed agent size check via ./install --yes (< 65,536 B for all 9 non-orchestrator agents)
HOME_INST="$TMP/home_inst"
XDG_INST="$TMP/xdg_inst"
mkdir -p "$HOME_INST" "$XDG_INST"
HOME="$HOME_INST" XDG_CONFIG_HOME="$XDG_INST" "$REPO/install" --yes >/dev/null 2>&1
inst_ver="$XDG_INST/opencode/agents/factory-verifier.md"
if [ -f "$inst_ver" ] || [ -L "$inst_ver" ]; then
  vsz=$(wc -c < "$inst_ver")
  if [ "$vsz" -lt 65536 ]; then
    pass "installed factory-verifier.md is $vsz B (< 65,536 B)"
  else
    fail "installed factory-verifier.md is $vsz B (>= 65,536 B)"
  fi
else
  fail "installed factory-verifier.md not found at $inst_ver"
fi

for ag in factory-builder factory-builder-strong factory-planner factory-reviewer factory-review-bugs factory-review-history factory-review-rules factory-review-score; do
  ap="$XDG_INST/opencode/agents/$ag.md"
  asz=$(wc -c < "$ap")
  if [ "$asz" -lt 65536 ]; then
    pass "installed $ag.md is $asz B (< 65,536 B)"
  else
    fail "installed $ag.md is $asz B (>= 65,536 B)"
  fi
done

# TCG-5: on rejection, every pre-staged path is unstaged, not only the rejected path.
RT5="$TMP/rtcg5"
make_repo "$RT5"
(
  cd "$RT5" || exit 1
  mkdir -p tests/acceptance/.ruff_cache
  printf "x\n" > tests/acceptance/.ruff_cache/a
  printf "def test_b(): assert True\n" > tests/acceptance/test_b.py
  printf "y = 2\n" > src/other.py
  git add -f tests/acceptance/.ruff_cache/a tests/acceptance/test_b.py src/other.py
)
(cd "$RT5" && "$REPO/bin/factory-python" "$HELPER" T-5 >"$TMP/tcg5.log" 2>&1) || rc=$?
assert_eq "$rc" 1 "TCG-5: verifier-commit rejects a staged tool cache path"
assert_eq "$(git -C "$RT5" diff --cached --name-only)" "" "TCG-5: no pre-staged path remains staged after rejection"

printf "\nSUMMARY: %d passed, %d failed\n" "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
