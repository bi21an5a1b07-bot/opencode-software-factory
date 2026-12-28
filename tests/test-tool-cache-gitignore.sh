#!/usr/bin/env bash
# Targeted regression tests for the tool cache gitignore and commit block (Software Factory 4.6).
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
PASS=0
FAIL=0
pass() { PASS=$((PASS + 1)); printf 'PASS: %s\n' "$1"; }
fail() { FAIL=$((FAIL + 1)); printf 'FAIL: %s\n' "$1" >&2; }
assert_eq() { if [ "$1" = "$2" ]; then pass "$3"; else fail "$3 (got=$1 want=$2)"; fi; }
assert_contains() { case "$1" in *"$2"*) pass "$3" ;; *) fail "$3 (missing: $2)" ;; esac; }

TMP=$(mktemp -d "${TMPDIR:-/tmp}/f46-tcg-XXXXXX")
trap 'rm -rf "$TMP"' EXIT
export HOME="$TMP/home" XDG_CONFIG_HOME="$TMP/home/.config"
mkdir -p "$HOME"
"$REPO/install" --yes >"$TMP/install.log" 2>&1 || { echo "install failed"; cat "$TMP/install.log"; exit 1; }
KIT="$REPO"
INIT="$KIT/bin/factory-init"
PY="$KIT/bin/factory-python"
TC="$KIT/bin/factory_tool_cache.py"
VC="$KIT/bin/factory-verifier-commit"

new_repo() {
  mkdir -p "$1"
  (
    cd "$1" || exit 1
    git init -q -b main
    git config user.name "Test User"
    git config user.email "test@example.invalid"
    git config commit.gpgsign false
    printf 'def ok():\n    return 1\n' > app.py
    git add app.py
    git commit -q -m init
  )
}

PATTERNS=$("$PY" "$TC" patterns)
NBSP=$(printf '\302\240')

# ---------- 1. factory-init writes the exclude patterns and never touches .gitignore ----------
R1="$TMP/r1"; new_repo "$R1"
printf 'my-own-line/\n' > "$R1/.gitignore"
git -C "$R1" add .gitignore; git -C "$R1" commit -q -m gi
GI_BEFORE=$(sha256sum "$R1/.gitignore")
(cd "$R1" && "$INIT" >"$TMP/init1.log" 2>&1); assert_eq "$?" 0 "factory-init succeeds"
EX="$R1/.git/info/exclude"
missing=0
while IFS= read -r p; do grep -qxF -- "$p" "$EX" || { missing=$((missing + 1)); echo "missing exclude: $p"; }; done <<< "$PATTERNS"
assert_eq "$missing" 0 "every canonical pattern is in info/exclude"
for p in .ruff_cache/ .mypy_cache/ .pytest_cache/ .pyright/ .pyright_cache/ .complexipy_cache/ .hypothesis/ .tox/ .nox/ .ty/ .ty_cache/ .mutmut-cache/ .coverage '.coverage.*' htmlcov/ __pycache__/ .venv/ venv/ node_modules/ .eslintcache .tsbuildinfo '*.tsbuildinfo' .next/ .nuxt/ .svelte-kit/ .turbo/ .vite/ .parcel-cache/ .cache/ .playwright/ playwright-report/ test-results/ .gradle/ .kotlin/ .semgrep/ .semgrep_cache/ .trivy/ .trivycache/ .stryker-tmp/ mutants.out/; do
  if grep -qxF -- "$p" "$EX"; then pass "exclude has $p"; else fail "exclude lacks $p"; fi
done
assert_eq "$(sha256sum "$R1/.gitignore")" "$GI_BEFORE" "tracked .gitignore unchanged"
assert_eq "$(git -C "$R1" status --porcelain)" "" "git status clean after factory-init"

R1B="$TMP/r1b"; new_repo "$R1B"
(cd "$R1B" && "$INIT" >/dev/null 2>&1)
if [ ! -e "$R1B/.gitignore" ]; then pass "factory-init does not create .gitignore"; else fail "factory-init created .gitignore"; fi

# ---------- 2. idempotent upgrade ----------
R2="$TMP/r2"; new_repo "$R2"
mkdir -p "$R2/.git/info"
printf '# user comment\n/.factory/\n/.opencode/opencode.jsonc\n/.opencode/opencode.json\nmy-custom/\n' > "$R2/.git/info/exclude"
(cd "$R2" && "$INIT" --check >"$TMP/chk0.log" 2>&1); rc=$?
if [ "$rc" != 0 ]; then pass "factory-init --check fails on an old exclude (exit $rc)"; else fail "--check passed on old exclude"; fi
assert_contains "$(cat "$TMP/chk0.log")" "has no line node_modules/" "--check names a missing tool cache line"
(cd "$R2" && "$INIT" >"$TMP/init2.log" 2>&1); assert_eq "$?" 0 "upgrade factory-init succeeds"
EX2="$R2/.git/info/exclude"
assert_contains "$(cat "$EX2")" "my-custom/" "custom user line preserved"
assert_contains "$(cat "$EX2")" "# user comment" "user comment preserved"
(cd "$R2" && "$INIT" >/dev/null 2>&1); (cd "$R2" && "$INIT" >/dev/null 2>&1)
dups=$(sort "$EX2" | grep -v '^#' | grep -v '^$' | uniq -d | wc -l | tr -d ' ')
assert_eq "$dups" 0 "no duplicate exclude lines after 3 runs"
(cd "$R2" && "$INIT" --check >"$TMP/chk1.log" 2>&1); assert_eq "$?" 0 "factory-init --check passes after upgrade"
SUM1=$(sha256sum "$EX2"); (cd "$R2" && "$INIT" >/dev/null 2>&1)
assert_eq "$(sha256sum "$EX2")" "$SUM1" "re-run does not change exclude"

# ---------- 3. git status ignores tool caches, also in a linked worktree ----------
R3="$R1"
for d in .ruff_cache .pyright .complexipy_cache .pytest_cache .mypy_cache .hypothesis node_modules __pycache__ .gradle .semgrep_cache .trivy packages/web/node_modules sub/.ruff_cache .venv .stryker-tmp mutants.out .turbo; do
  mkdir -p "$R3/$d"; echo x > "$R3/$d/f"
done
echo x > "$R3/.coverage"; echo x > "$R3/.coverage.abc"; echo x > "$R3/a.tsbuildinfo"; echo x > "$R3/.eslintcache"; mkdir -p "$R3/pkg.egg-info"; echo x > "$R3/pkg.egg-info/PKG-INFO"
assert_eq "$(git -C "$R3" status --porcelain --untracked-files=all)" "" "git status ignores new tool cache files"
git -C "$R3" branch -q feat
git -C "$R3" worktree add -q "$TMP/r3-linked" feat 2>/dev/null
mkdir -p "$TMP/r3-linked/.ruff_cache" "$TMP/r3-linked/node_modules"; echo x > "$TMP/r3-linked/.ruff_cache/f"; echo x > "$TMP/r3-linked/node_modules/f"
assert_eq "$(git -C "$TMP/r3-linked" status --porcelain --untracked-files=all)" "" "linked worktree ignores tool caches (shared info/exclude)"
git -C "$R3" worktree remove --force "$TMP/r3-linked" 2>/dev/null

# ---------- 4. legitimate config is not ignored ----------
for f in .cargo/config.toml .github/workflows/ci.yml .gitlab-ci.yml .vscode/settings.json .mvn/wrapper/maven-wrapper.properties src/build.rs; do
  mkdir -p "$R3/$(dirname "$f")"; echo x > "$R3/$f"
  if git -C "$R3" check-ignore -q --no-index "$f"; then fail "legit config ignored: $f"; else pass "legit config not ignored: $f"; fi
done
for d in .cargo .github .gitlab .vscode .mvn; do
  if grep -qxF -- "$d/" "$EX" || grep -qxF -- "$d" "$EX"; then fail "exclude lists config dir $d"; else pass "exclude does not list config dir $d"; fi
done

# ---------- 5. factory-integrity and pre-commit block new cache files ----------
block_case() { # repo path label
  local r=$1 p=$2 label=$3 out rc
  mkdir -p "$r/$(dirname "$p")"; echo cache > "$r/$p"
  git -C "$r" add -f -- "$p"
  out=$(cd "$r" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
  if [ "$rc" != 0 ]; then pass "integrity blocks $label (exit $rc)"; else fail "integrity allowed $label"; fi
  assert_contains "$out" "$p" "integrity names $label"
  assert_contains "$out" "git restore --staged" "integrity shows remediation for $label"
  out=$(cd "$r" && git commit -q -m "add $label" 2>&1); rc=$?
  if [ "$rc" != 0 ]; then pass "pre-commit hook blocks $label"; else fail "pre-commit hook committed $label"; fi
  git -C "$r" restore --staged -- "$p" 2>/dev/null || git -C "$r" rm -q --cached -- "$p"
  rm -rf -- "${r:?}/${p:?}"
}

R5="$TMP/r5"; new_repo "$R5"; (cd "$R5" && "$INIT" >/dev/null 2>&1)
while IFS= read -r p; do
  block_case "$R5" "$p" "$p"
done <<'EOF'
.ruff_cache/CACHEDIR.TAG
packages/web/node_modules/pkg/index.js
sub/.ruff_cache/x
.RUFF_CACHE/x
Node_Modules/a.js
tests/acceptance/__PYCACHE__/x.pyc
.ruff_cache /.y
EOF
block_case "$R5" "node_modules$NBSP/a.js" "trailing NBSP dir"
block_case "$R5" "sub/.pytest_cache./x" "trailing dot dir"
block_case "$R5" "pkg/.coverage " "trailing space file"
block_case "$R5" "src/mod.pyc" "pyc file"
assert_eq "$(git -C "$R5" ls-files | grep -c cache)" 0 "r5 has no committed cache file"

# a normal new source file still commits
echo 'y = 2' > "$R5/b.py"; git -C "$R5" add b.py
(cd "$R5" && git commit -q -m normal >"$TMP/c.log" 2>&1); assert_eq "$?" 0 "normal commit still passes the hook"

# untracked (not ignored) cache in the work tree fails the gate-mode integrity
R5B="$TMP/r5b"; new_repo "$R5B"; (cd "$R5B" && "$INIT" >/dev/null 2>&1)
rm -f "$R5B/.git/info/exclude"
mkdir -p "$R5B/.mypy_cache"; echo x > "$R5B/.mypy_cache/x"
out=$(cd "$R5B" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" != 0 ]; then assert_contains "$out" ".mypy_cache/x" "integrity (work tree) blocks untracked cache when not ignored"; else fail "integrity allowed untracked cache"; fi

# ---------- 6. pre-existing tracked cache file: no false positive on a later commit ----------
R6="$TMP/r6"; new_repo "$R6"
mkdir -p "$R6/node_modules/old"; echo old > "$R6/node_modules/old/index.js"
git -C "$R6" add -f node_modules; git -C "$R6" commit -q -m "old tracked cache"
(cd "$R6" && "$INIT" >/dev/null 2>&1)
echo z > "$R6/c.py"; git -C "$R6" add c.py
out=$(cd "$R6" && FACTORY_HOOK=pre-commit "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" = 0 ]; then pass "pre-existing tracked cache: unrelated staged commit passes integrity"; else fail "false positive on pre-existing tracked cache (staged)"; echo "$out"; fi
(cd "$R6" && git commit -q -m unrelated >"$TMP/c6.log" 2>&1); assert_eq "$?" 0 "pre-existing tracked cache: unrelated commit passes hook"
echo old2 > "$R6/node_modules/old/index.js"; git -C "$R6" add -f node_modules
(cd "$R6" && git commit -q -m "modify tracked cache" >"$TMP/c6b.log" 2>&1); assert_eq "$?" 0 "modification of a pre-existing tracked cache file is not an addition"
out=$(cd "$R6" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" = 0 ]; then pass "gate-mode integrity passes after unrelated commits"; else fail "gate-mode false positive"; echo "$out"; fi
mkdir -p "$R6/.ruff_cache"; echo q > "$R6/.ruff_cache/q"; git -C "$R6" add -f .ruff_cache; git -C "$R6" commit -q --no-verify -m bypass
out=$(cd "$R6" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" = 0 ]; then pass "on the base branch a cache committed in HEAD is in the merge base (TCG-3 checks branches against the merge base)"; else fail "base branch false positive on HEAD cache"; echo "$out"; fi
echo w > "$R6/d.py"; git -C "$R6" add d.py; git -C "$R6" commit -q --no-verify -m later
out=$(cd "$R6" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" = 0 ]; then pass "on the base branch a cache committed earlier is in the merge base and is not an addition"; else fail "base branch false positive"; echo "$out"; fi

# ---------- 7. factory-verifier-commit ----------
R7="$TMP/r7"; new_repo "$R7"; (cd "$R7" && "$INIT" >/dev/null 2>&1)
vc_case() {
  local p=$1 label=$2 rc
  mkdir -p "$R7/tests/acceptance" "$R7/$(dirname "$p")"; echo c > "$R7/$p"
  echo 'def test_a(): assert True' > "$R7/tests/acceptance/test_a.py"
  git -C "$R7" add -f -- "$p"
  (cd "$R7" && "$PY" "$VC" T-1 >"$TMP/vc.log" 2>&1); rc=$?
  if [ "$rc" = 1 ]; then pass "verifier-commit rejects $label"; else fail "verifier-commit rc=$rc for $label"; cat "$TMP/vc.log"; fi
  assert_eq "$(git -C "$R7" diff --cached --name-only)" "" "nothing staged after reject of $label"
  git -C "$R7" rm -q --cached -- "$p" >/dev/null 2>&1 || true
  rm -rf -- "${R7:?}/${p:?}"
}
for p in 'tests/acceptance/__PYCACHE__/x.pyc' 'tests/acceptance/node_modules/a.js' 'tests/acceptance/.ruff_cache/a' 'tests/acceptance/.ruff_cache /.a' "tests/acceptance/Node_Modules$NBSP/a.js" 'tests/acceptance/.pytest_cache./a' 'tests/acceptance/.coverage' 'tests/acceptance/x.tsbuildinfo' 'tests/acceptance/.hypothesis/a'; do
  vc_case "$p" "$p"
done
rm -rf "$R7/tests"
mkdir -p "$R7/tests/acceptance"; echo 'def test_a(): assert True' > "$R7/tests/acceptance/test_a.py"
(cd "$R7" && "$PY" "$VC" T-1 >"$TMP/vc2.log" 2>&1); assert_eq "$?" 0 "verifier-commit still commits a clean acceptance test"
if git -C "$R7" ls-files --error-unmatch tests/acceptance/test_a.py >/dev/null 2>&1; then pass "acceptance test committed"; else fail "acceptance test not committed"; fi

# ---------- 8. shared list parity ----------
if grep -q 'factory_tool_cache.py' "$INIT"; then pass "factory-init reads factory_tool_cache.py"; else fail "factory-init does not use shared list"; fi
if grep -q 'factory_tool_cache.py' "$KIT/bin/factory-integrity"; then pass "factory-integrity reads factory_tool_cache.py"; else fail "factory-integrity does not use shared list"; fi
if grep -q 'import factory_tool_cache' "$VC"; then pass "factory-verifier-commit imports factory_tool_cache"; else fail "factory-verifier-commit does not import shared list"; fi
miss=0
while IFS= read -r line; do
  kind=${line%% *}
  name=${line#* }
  pat="$name"; probe="tests/acceptance/$name"
  case "$kind" in
    dir) pat="$name/"; probe="tests/acceptance/$name/f.txt" ;;
    dirsuffix) pat="*$name/"; probe="tests/acceptance/x$name/f.txt" ;;
    glob) probe="tests/acceptance/${name#\*}" ;;
  esac
  grep -qxF -- "$pat" "$R1/.git/info/exclude" || { miss=$((miss + 1)); echo "exclude lacks $pat"; }
  "$PY" "$TC" match "$probe" >/dev/null && { miss=$((miss + 1)); echo "matcher misses $probe"; }
done <<< "$("$PY" "$TC" list)"
assert_eq "$miss" 0 "exclude patterns and matcher agree with the canonical list"

# ======================= Anvil Round 1 regressions =======================
allow_case() { # repo path label
  local r=$1 p=$2 label=$3 rc
  mkdir -p "$r/$(dirname "$p")"; echo src > "$r/$p"
  git -C "$r" add -f -- "$p"
  (cd "$r" && FACTORY_HOOK=pre-commit "$KIT/bin/factory-integrity" >/dev/null 2>&1); rc=$?
  if [ "$rc" = 0 ]; then pass "TCG-1 integrity allows $label"; else fail "TCG-1 integrity blocks $label"; fi
  (cd "$r" && git commit -q -m "add $label" >/dev/null 2>&1); rc=$?
  if [ "$rc" = 0 ]; then pass "TCG-1 commit of $label succeeds"; else fail "TCG-1 commit of $label blocked"; git -C "$r" restore --staged -- "$p"; fi
  printf '%s\n' "$p" | "$PY" "$TC" match >/dev/null; rc=$?
  if [ "$rc" = 0 ]; then pass "TCG-1 matcher does not match $label"; else fail "TCG-1 matcher matches $label"; fi
}
RA="$TMP/ra"; new_repo "$RA"; (cd "$RA" && "$INIT" >/dev/null 2>&1)
for p in src/target/foo.py pkg/target/builder.go src/env/config.py pkg/env/load.go app/env/settings.ts vendor/github.com/pkg/errors.go src/vendor/adapter.py tests/acceptance/env/a.py tests/acceptance/target/a.py tests/acceptance/vendor/a.py bin/env bin/target docs/vendor .dmypy.json/x src/node_modules lib/__pycache__; do
  allow_case "$RA" "$p" "$p"
done
for p in target/ vendor/ env/ .dmypy.json/; do
  if grep -qxF -- "$p" "$RA/.git/info/exclude"; then fail "TCG-1 exclude lists $p"; else pass "TCG-1 exclude does not list $p"; fi
done
grep -qxF -- ".dmypy.json" "$RA/.git/info/exclude" && pass "TCG-1 exclude keeps the .dmypy.json file pattern" || fail "TCG-1 .dmypy.json file pattern missing"
printf '%s\n' 'pkg/.dmypy.json' | "$PY" "$TC" match >/dev/null && fail "TCG-1 .dmypy.json file not matched" || pass "TCG-1 .dmypy.json file still matched"
printf '%s\n' 'x/.ruff_cache/a' 'y/pkg.egg-info/PKG-INFO' | "$PY" "$TC" match >/dev/null && fail "TCG-1 dir components not matched" || pass "TCG-1 directory components still matched"

# ---------- TCG-2: GIT_INDEX_FILE ----------
RB2="$TMP/rb2"; new_repo "$RB2"; (cd "$RB2" && "$INIT" >/dev/null 2>&1)
(
  cd "$RB2" || exit 1
  mkdir -p .ruff_cache; echo c > .ruff_cache/x
  cp .git/index "$TMP/alt.index"
  GIT_INDEX_FILE="$TMP/alt.index" git add -f .ruff_cache/x
  GIT_INDEX_FILE="$TMP/alt.index" git commit -q -m "alt index cache" >/dev/null 2>&1
  echo "rc=$?"
) > "$TMP/alt.log"
if git -C "$RB2" ls-files | grep -q ruff_cache; then fail "TCG-2 alternate index commit with a cache file succeeded"; else pass "TCG-2 alternate index commit with a cache file is blocked"; fi
RC2="$TMP/rc2"; new_repo "$RC2"; (cd "$RC2" && "$INIT" >/dev/null 2>&1)
mkdir -p "$RC2/.ruff_cache"; echo c > "$RC2/.ruff_cache/x"; echo 'q = 1' > "$RC2/app2.py"
git -C "$RC2" add -f .ruff_cache/x app2.py
(cd "$RC2" && git commit -q --only app2.py -m "only app2" >"$TMP/only.log" 2>&1); rc=$?
if [ "$rc" = 0 ] && git -C "$RC2" ls-tree -r --name-only HEAD | grep -qx app2.py && ! git -C "$RC2" ls-tree -r --name-only HEAD | grep -q ruff_cache; then pass "TCG-2 git commit --only app.py succeeds while the index has a staged cache file"; else fail "TCG-2 git commit --only false failure (rc=$rc)"; cat "$TMP/only.log"; fi
git -C "$RC2" restore --staged .ruff_cache/x 2>/dev/null; rm -rf "$RC2/.ruff_cache"
# the routing allowlist strips hostile vars but keeps GIT_INDEX_FILE
envout=$(GIT_INDEX_FILE=/tmp/x GIT_EXTERNAL_DIFF=/bin/false GIT_CONFIG_COUNT=1 "$PY" -c "import sys; sys.path.insert(0, '$KIT/bin'); import factory_tool_cache as t; e=t.clean_env(); print('idx' if 'GIT_INDEX_FILE' in e else 'noidx', 'ext' if 'GIT_EXTERNAL_DIFF' in e else 'noext', 'cfg' if 'GIT_CONFIG_COUNT' in e else 'nocfg')")
assert_eq "$envout" "idx noext nocfg" "TCG-2 clean_env keeps GIT_INDEX_FILE and strips GIT_EXTERNAL_DIFF and GIT_CONFIG_COUNT"

# ---------- TCG-3: earlier commit on a multi-commit branch ----------
RD="$TMP/rd"; new_repo "$RD"; (cd "$RD" && "$INIT" >/dev/null 2>&1)
git -C "$RD" checkout -q -b feature
mkdir -p "$RD/.ruff_cache"; echo c > "$RD/.ruff_cache/x"; git -C "$RD" add -f .ruff_cache; git -C "$RD" commit -q --no-verify -m "cache bypass"
echo f1 > "$RD/f1.py"; git -C "$RD" add f1.py; git -C "$RD" commit -q --no-verify -m later
out=$(cd "$RD" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" != 0 ]; then assert_contains "$out" ".ruff_cache/x" "TCG-3 gate integrity finds a cache file added in an earlier branch commit"; else fail "TCG-3 gate missed cache from earlier branch commit"; fi
echo f2 > "$RD/f2.py"
out=$(cd "$RD" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" != 0 ]; then assert_contains "$out" ".ruff_cache/x" "TCG-3 gate integrity finds it with a dirty worktree"; else fail "TCG-3 gate missed cache from earlier branch commit (dirty worktree)"; fi
rm -f "$RD/f2.py"
git -C "$RD" rm -q -r --cached .ruff_cache; rm -rf "$RD/.ruff_cache"; git -C "$RD" commit -q --no-verify -m "remove cache"
out=$(cd "$RD" && "$KIT/bin/factory-integrity" 2>&1); rc=$?
if [ "$rc" = 0 ]; then pass "TCG-3 passes after the cache file is removed from the branch"; else fail "TCG-3 fails after cache removal"; echo "$out"; fi

# ---------- TCG-4: ref argument injection ----------
rm -f /tmp/pwned
for m in --snapshot --commit; do
  (cd "$RD" && "$PY" "$TC" added "$m" --output=/tmp/pwned >/dev/null 2>&1); rc=$?
  if [ "$rc" -ge 2 ]; then pass "TCG-4 added $m --output=/tmp/pwned fails closed (exit $rc)"; else fail "TCG-4 added $m --output=/tmp/pwned exit $rc"; fi
  [ ! -e /tmp/pwned ] && pass "TCG-4 $m did not create /tmp/pwned" || { fail "TCG-4 $m created /tmp/pwned"; rm -f /tmp/pwned; }
done
(cd "$RD" && "$PY" "$TC" added --commit HEAD --base --output=/tmp/pwned >/dev/null 2>&1); rc=$?
if [ "$rc" -ge 2 ] && [ ! -e /tmp/pwned ]; then pass "TCG-4 --base --output=/tmp/pwned fails closed"; else fail "TCG-4 --base injection exit $rc"; rm -f /tmp/pwned; fi
(cd "$RD" && "$PY" "$TC" added --commit does-not-exist >/dev/null 2>&1); rc=$?
[ "$rc" -ge 2 ] && pass "TCG-4 unknown ref fails closed" || fail "TCG-4 unknown ref exit $rc"
(cd "$RD" && "$PY" "$TC" added --commit HEAD >/dev/null 2>&1); rc=$?
[ "$rc" -le 1 ] && pass "TCG-4 valid ref still works (exit $rc)" || fail "TCG-4 valid ref exit $rc"

# ---------- TCG-5: rejection unstages every staged path ----------
RE5="$TMP/re5"; new_repo "$RE5"; (cd "$RE5" && "$INIT" >/dev/null 2>&1)
mkdir -p "$RE5/tests/acceptance/.ruff_cache"; echo c > "$RE5/tests/acceptance/.ruff_cache/a"
echo 'def test_b(): assert True' > "$RE5/tests/acceptance/test_b.py"
git -C "$RE5" add -f tests/acceptance/.ruff_cache/a tests/acceptance/test_b.py
(cd "$RE5" && "$PY" "$VC" T-5 >/dev/null 2>&1); rc=$?
assert_eq "$rc" 1 "TCG-5 verifier-commit rejects the cache path"
assert_eq "$(git -C "$RE5" diff --cached --name-only)" "" "TCG-5 nothing remains staged after rejection"

echo "RESULT: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" = 0 ]

