#!/bin/bash
# Comprehensive automated test suite for Software Factory 4.6 repo layout,
# single ./install script, zero-parameter factory-init, and release zip builder.
# Note: wt (Worktrunk) is not installed on this Linux test box, so git worktree add
# is used solely inside test fixtures to create bare+linked Git worktree layouts.
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
ZIP="${FACTORY_TEST_ZIP:-$ROOT/out/software-factory-4.7.zip}"
F45_ZIP="${FACTORY_F45_ZIP:-}"
F45_SHA_EXPECTED="fa32efa361afea9d6388fffeb5a20d9c3f8d83a44fed443dbf00dbd6e6b591de"

PASS=0
FAIL=0
TMP=$(mktemp -d /tmp/f46-repo-test-XXXXXX)
trap 'rm -rf "$TMP"' EXIT

pass() { PASS=$((PASS + 1)); echo "PASS: $*"; }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $*" >&2; }

assert_eq() {
  local got="$1" want="$2" msg="$3"
  if [ "$got" = "$want" ]; then pass "$msg"; else fail "$msg (got='$got', want='$want')"; fi
}

assert_contains() {
  local hay="$1" needle="$2" msg="$3"
  case "$hay" in *"$needle"*) pass "$msg" ;; *) fail "$msg (missing '$needle')" ;; esac
}

assert_file() {
  local p="$1" msg="$2"
  if [ -f "$p" ]; then pass "$msg"; else fail "$msg (missing file $p)"; fi
}

assert_link() {
  local p="$1" want="$2" msg="$3"
  local got
  got=$(readlink "$p" 2>/dev/null || true)
  if [ -L "$p" ] && [ "$got" = "$want" ]; then pass "$msg"; else fail "$msg (got='$got', want='$want')"; fi
}

write_mock_models_json() {
  local cfg_dir="$1"
  mkdir -p "$cfg_dir"
  cat > "$cfg_dir/models.json" <<'JSON'
{
  "agents": {
    "builder": "prov-a/model-regular",
    "builder-strong": "prov-a/model-strong",
    "compaction": "prov-a/model-regular",
    "orchestrator": "prov-a/model-regular",
    "planner": "prov-a/model-strong",
    "review-bugs": "prov-b/other-strong",
    "review-history": "prov-b/other-light",
    "review-rules": "prov-b/other-regular",
    "review-score": "prov-b/other-regular",
    "reviewer": "prov-b/other-regular",
    "title": "prov-b/other-light",
    "verifier": "prov-b/other-regular"
  },
  "providers": ["prov-a", "prov-b"],
  "selected_models": [
    "prov-a/model-regular",
    "prov-a/model-strong",
    "prov-b/other-light",
    "prov-b/other-regular",
    "prov-b/other-strong"
  ],
  "tiers": {
    "prov-a/model-regular": "regular",
    "prov-a/model-strong": "strong",
    "prov-b/other-light": "light",
    "prov-b/other-regular": "regular",
    "prov-b/other-strong": "strong"
  },
  "version": 1
}
JSON
}

echo "=== 1. Static, syntax, privacy, dash, and 4.5 immutability checks ==="
bash_ok=1
for f in "$REPO/install" "$REPO/hooks/dispatch" "$REPO"/bin/*; do
  [ -f "$f" ] || continue
  head -n 1 "$f" | grep -q '^#!/bin/bash' || continue
  bash -n "$f" || bash_ok=0
  shellcheck -S error "$f" >/dev/null || bash_ok=0
done
assert_eq "$bash_ok" "1" "bash -n and shellcheck -S error pass on all bash scripts"

sc_new_ok=1
for f in "$REPO/install" "$REPO/bin/factory-init" "$REPO/bin/factory-install" "$REPO/hooks/dispatch"; do
  shellcheck -S warning "$f" >/dev/null || sc_new_ok=0
done
assert_eq "$sc_new_ok" "1" "shellcheck -S warning passes with 0 warnings on new/modified 4.6 scripts"

py_ok=1
for f in "$REPO"/bin/*.py "$REPO"/bin/factory-* "$REPO"/tools/*.py; do
  [ -f "$f" ] || continue
  if head -n 1 "$f" | grep -q 'python' || [[ "$f" == *.py ]]; then
    python3.14 -m py_compile "$f" || py_ok=0
  fi
done
rm -rf "$REPO"/bin/__pycache__ "$REPO"/tools/__pycache__
assert_eq "$py_ok" "1" "python3.14 -m py_compile passes on all Python scripts"

leak_hits=$(grep -rnE '/Users/[A-Za-z0-9._-]+' "$REPO" --exclude-dir=.git --exclude="test-repo-install.sh" || true)
assert_eq "$leak_hits" "" "0 hardcoded local user path leaks in repo/"
if [ -n "${FACTORY_FORBIDDEN_TERMS_RE:-}" ]; then
  priv_hits=$(grep -rniE "$FACTORY_FORBIDDEN_TERMS_RE" "$REPO" --exclude-dir=.git || true)
  assert_eq "$priv_hits" "" "0 forbidden terms in repo/"
fi

dash_hits=$(python3.14 - "$REPO" <<'PY'
import os, sys
root = sys.argv[1]
hits = []
for dp, dns, fns in os.walk(root):
    for fn in fns:
        p = os.path.join(dp, fn)
        data = open(p, 'rb').read().decode('utf-8', errors='ignore')
        if "\u2014" in data or "\u2013" in data:
            hits.append(os.path.relpath(p, root))
print("\n".join(hits))
PY
)
assert_eq "$dash_hits" "" "0 em dashes or en dashes in repo/"

if [ -n "$F45_ZIP" ] && [ -f "$F45_ZIP" ]; then
  f45_sha=$(sha256sum "$F45_ZIP" | awk '{print $1}')
  assert_eq "$f45_sha" "$F45_SHA_EXPECTED" "released 4.5 zip SHA-256 unchanged"
else
  pass "released 4.5 zip check skipped (FACTORY_F45_ZIP not set)"
fi

echo "=== 2. Fresh ./install from real git clone ==="
ORIGIN="$TMP/origin.git"
CLONE="$TMP/sf-clone"
H1="$TMP/home1"
XDG1="$H1/.config"
mkdir -p "$H1" "$XDG1"

# Create bare origin from repo/
SEED="$TMP/seed"
mkdir -p "$SEED" && (cd "$REPO" && tar --exclude=./.git -cf - .) | (tar -xf - -C "$SEED")
git -C "$SEED" init -q -b main
git -C "$SEED" config user.name "Test User"
git -C "$SEED" config user.email "test@example.invalid"
git -C "$SEED" add .
git -C "$SEED" commit -q -m "Initial 4.6"
git clone -q --bare "$SEED" "$ORIGIN"
git clone -q "$ORIGIN" "$CLONE"

write_mock_models_json "$XDG1/factory"

out_dry=$(HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --dry-run)
assert_contains "$out_dry" "PLAN" "fresh --dry-run prints PLAN lines"
if [ ! -e "$XDG1/factory/kit-path" ]; then pass "--dry-run made no changes"; else fail "--dry-run wrote kit-path"; fi

out_inst=$(HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --yes)
assert_contains "$out_inst" "DONE" "fresh ./install completed actions"
assert_eq "$(git -C "$CLONE" status --porcelain)" "" "git status --porcelain empty in cloned repo after ./install"
assert_eq "$(cat "$XDG1/factory/kit-path")" "$(cd "$CLONE" && pwd -P)" "kit-path points to cloned repo"
assert_file "$XDG1/factory/path.sh" "path.sh created"
assert_file "$XDG1/factory/rendered/opencode/factory-repo.jsonc" "rendered factory-repo.jsonc created"
assert_file "$XDG1/factory/rendered/manifest.json" "rendered manifest.json created"
assert_file "$XDG1/factory/install-state.json" "install-state.json created"
assert_link "$XDG1/opencode/agents/factory-orchestrator.md" "$XDG1/factory/rendered/opencode/agents/factory-orchestrator.md" "agent symlink points to rendered dir"
assert_link "$XDG1/opencode/commands/factory-init.md" "$(cd "$CLONE" && pwd -P)/opencode/commands/factory-init.md" "command symlink points to cloned repo"
assert_link "$XDG1/opencode/skills/tdd" "$(cd "$CLONE" && pwd -P)/skills/tdd" "skill symlink points to cloned repo"
assert_link "$XDG1/opencode/plugins/factory-path.js" "$(cd "$CLONE" && pwd -P)/opencode/plugins/factory-path.js" "plugin symlink points to cloned repo"

out_chk=$(HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --check)
assert_contains "$out_chk" "all checks passed" "./install --check passes after fresh install"

echo "=== 3. Idempotent repeat ./install and git pull && ./install upgrade ==="
out_rep=$(HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --yes)
assert_contains "$out_rep" "0 actions" "repeat ./install reports 0 actions"
assert_eq "$(git -C "$CLONE" status --porcelain)" "" "git status --porcelain still empty after repeat ./install"

# Add extra-permissions.json and push an upstream change to origin
cat > "$XDG1/factory/extra-permissions.json" <<'JSON'
{"factory-verifier": [{"action": "shell", "resource": "echo custom-extra", "effect": "allow"}]}
JSON
echo "# extra doc line" >> "$SEED/docs/path.md"
python3.14 "$SEED/tools/build-release-zip.py" --repo "$SEED" --update-manifest >/dev/null
git -C "$SEED" add docs/path.md MANIFEST.sha256
git -C "$SEED" commit -q -m "Upstream doc update"
git -C "$SEED" push -q "$ORIGIN" main

git -C "$CLONE" pull -q --ff-only
out_upg=$(HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --yes)
assert_contains "$out_upg" "KEEP     models.json" "git pull && ./install preserves models.json"
assert_eq "$(git -C "$CLONE" status --porcelain)" "" "git status --porcelain empty after git pull && ./install"
assert_contains "$(cat "$XDG1/factory/rendered/opencode/agents/factory-verifier.md")" "echo custom-extra" "extra-permissions.json merged into rendered verifier agent"
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --check >/dev/null && pass "./install --check passes after git pull upgrade"

echo "=== 4. Hand-edit detection, interactive replace with backup, and clash refusal ==="
VFILE="$XDG1/factory/rendered/opencode/agents/factory-builder.md"
echo "# hand edit marker" >> "$VFILE"
out_hand=$(HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --yes)
assert_contains "$out_hand" "HAND" "non-interactive ./install detects hand edit and prints HAND"
assert_contains "$(cat "$VFILE")" "# hand edit marker" "hand edit preserved on non-interactive run"

# Interactive replace via Python pty (choose 'r')
python3.14 - "$CLONE" "$H1" "$XDG1" <<'PY'
import os, pty, select, subprocess, sys
clone, h1, xdg1 = sys.argv[1], sys.argv[2], sys.argv[3]
master, slave = pty.openpty()
env = dict(os.environ, HOME=h1, XDG_CONFIG_HOME=xdg1)
p = subprocess.Popen([os.path.join(clone, "install"), "--skip-lang-check"], stdin=slave, stdout=slave, stderr=slave, env=env)
os.close(slave)
buf = b""
sent = False
while True:
    r, _, _ = select.select([master], [], [], 10)
    if not r:
        break
    try:
        chunk = os.read(master, 4096)
    except OSError:
        break
    if not chunk:
        break
    buf += chunk
    if (not sent) and b"[k]: " in buf:
        os.write(master, b"r\n")
        sent = True
p.wait(timeout=15)
os.close(master)
assert p.returncode == 0, f"interactive install failed: {buf.decode(errors='ignore')}"
assert b"replaced after backup" in buf, f"expected backup replacement: {buf.decode(errors='ignore')}"
PY
pass "interactive hand-edit prompt backs up and replaces on 'r'"
if ls -d "$H1"/factory-backup-* >/dev/null 2>&1; then pass "backup folder created in HOME"; else fail "backup folder missing"; fi

# Clash refusal: replace a command symlink with a real user file
rm -f "$XDG1/opencode/commands/factory-init.md"
echo "user custom command" > "$XDG1/opencode/commands/factory-init.md"
if HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --yes >/dev/null 2>&1; then
  fail "./install --yes should refuse clashing user file"
else
  pass "./install --yes refuses clashing user file"
fi
assert_eq "$(cat "$XDG1/opencode/commands/factory-init.md")" "user custom command" "clashing user file untouched"
# Restore clean link for subsequent tests
rm -f "$XDG1/opencode/commands/factory-init.md"
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$CLONE/install" --yes >/dev/null

echo "=== 5. 4.5 migration (--from-45 and auto-detect) + pre-4.5 refusal (D4) ==="
OLD45="$TMP/old-45-kit"
mkdir -p "$OLD45/bin" "$OLD45/models" "$OLD45/state"
echo "4.5" > "$OLD45/VERSION"
touch "$OLD45/bin/factory-init"
write_mock_models_json "$OLD45/models"
echo "prov-a/model-regular" > "$OLD45/models/allowed-models.txt"
echo '{"factory-builder": [{"action": "shell", "resource": "echo from45", "effect": "allow"}]}' > "$OLD45/extra-permissions.json"
echo "2026-12-17 req-1" > "$OLD45/state/requests-2026-12-17.log"

H2="$TMP/home2"
XDG2="$H2/.config"
mkdir -p "$H2" "$XDG2"
out_mig=$(HOME="$H2" XDG_CONFIG_HOME="$XDG2" "$CLONE/install" --from-45 "$OLD45" --yes)
assert_contains "$out_mig" "migrated" "--from-45 migrates 4.5 state"
assert_file "$XDG2/factory/models.json" "4.5 models.json migrated"
assert_file "$XDG2/factory/extra-permissions.json" "4.5 extra-permissions.json migrated"
assert_file "$XDG2/factory/state/requests-2026-12-17.log" "4.5 state/ log migrated to ~/.config/factory/state/"
assert_contains "$out_mig" "rm -rf" "4.5 migration prints remove command and keeps old kit"
assert_file "$OLD45/VERSION" "old 4.5 kit folder not deleted"

# Auto-detect 4.5 kit via kit-path
H2B="$TMP/home2b"
XDG2B="$H2B/.config"
mkdir -p "$XDG2B/factory"
echo "$OLD45" > "$XDG2B/factory/kit-path"
out_auto=$(HOME="$H2B" XDG_CONFIG_HOME="$XDG2B" "$CLONE/install" --yes)
assert_contains "$out_auto" "detected 4.5 kit" "auto-detects 4.5 kit via kit-path"

# Pre-4.5 refusal (D4)
OLD44="$TMP/old-44-kit"
mkdir -p "$OLD44/bin"
echo "4.4" > "$OLD44/VERSION"
touch "$OLD44/bin/factory-init"
H2C="$TMP/home2c"
XDG2C="$H2C/.config"
mkdir -p "$H2C" "$XDG2C"
set +e
out_44=$(HOME="$H2C" XDG_CONFIG_HOME="$XDG2C" "$CLONE/install" --from-45 "$OLD44" --yes 2>&1)
rc_44=$?
set -e
assert_eq "$rc_44" "1" "pre-4.5 kit exits 1 (D4)"
assert_contains "$out_44" "upgrade to 4.5 first" "pre-4.5 error instructs upgrade to 4.5 first"

echo "=== 6. Zero-parameter factory-init: bare+linked main/master, standard clones, and subdirectories ==="
FI="$CLONE/bin/factory-init"
RENDERED_REPO_CFG="$XDG1/factory/rendered/opencode/factory-repo.jsonc"

# Helper to make a standard repo on a given branch
make_std_repo() {
  local d="$1" br="$2"
  mkdir -p "$d/src/app"
  git -C "$d" init -q -b "$br"
  git -C "$d" config user.name "Test User"
  git -C "$d" config user.email "test@example.invalid"
  echo "hello" > "$d/src/app/readme.txt"
  git -C "$d" add .
  git -C "$d" commit -q -m "init"
}

# 6a. Bare repo + linked main worktree
BARE_MAIN="$TMP/bare-main.git"
WT_MAIN="$TMP/bare-main-wt/main"
WT_FEAT="$TMP/bare-main-wt/main.factory-r1"
SEED_BM="$TMP/seed-bm"
make_std_repo "$SEED_BM" main
git clone -q --bare "$SEED_BM" "$BARE_MAIN"
git -C "$BARE_MAIN" worktree add -q "$WT_MAIN" main
git -C "$BARE_MAIN" worktree add -q -b factory/r1 "$WT_FEAT" main

(cd "$WT_MAIN" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" >/dev/null)
assert_link "$WT_MAIN/.opencode/opencode.jsonc" "$RENDERED_REPO_CFG" "bare+linked main: .opencode/opencode.jsonc linked"
assert_eq "$(git -C "$WT_MAIN" config --local --get factory.main)" "$(cd "$WT_MAIN" && pwd -P)" "bare+linked main: factory.main set"
assert_eq "$(git -C "$WT_MAIN" config --local --get factory.defaultBranch)" "main" "bare+linked main: factory.defaultBranch=main"
assert_eq "$(git -C "$WT_MAIN" config --local --get core.hooksPath)" "$(cd "$BARE_MAIN" && pwd -P)/factory-hooks" "bare+linked main: core.hooksPath in bare common dir"
assert_contains "$(cat "$BARE_MAIN/info/exclude")" "/.factory/" "bare+linked main: common info/exclude updated"
assert_eq "$(git -C "$WT_MAIN" status --porcelain)" "" "bare+linked main: git status clean"
(cd "$WT_MAIN" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" --check >/dev/null) && pass "bare+linked main: factory-init --check passes"
# Idempotent second run
(cd "$WT_MAIN" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" >/dev/null) && pass "bare+linked main: repeat factory-init idempotent"

# 6b. Bare repo + linked master worktree (invoked from subdirectory!)
BARE_MASTER="$TMP/bare-master.git"
WT_MASTER="$TMP/bare-master-wt/master"
SEED_BMA="$TMP/seed-bma"
make_std_repo "$SEED_BMA" master
git clone -q --bare "$SEED_BMA" "$BARE_MASTER"
git -C "$BARE_MASTER" worktree add -q "$WT_MASTER" master
(cd "$WT_MASTER/src/app" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" >/dev/null)
assert_link "$WT_MASTER/.opencode/opencode.jsonc" "$RENDERED_REPO_CFG" "bare+linked master (subdir): .opencode/opencode.jsonc linked"
assert_eq "$(git -C "$WT_MASTER" config --local --get factory.defaultBranch)" "master" "bare+linked master (subdir): factory.defaultBranch=master"
assert_eq "$(git -C "$WT_MASTER" status --porcelain)" "" "bare+linked master (subdir): git status clean"

# 6c. Standard non-bare clone on main (invoked from subdirectory)
STD_MAIN="$TMP/std-main"
make_std_repo "$STD_MAIN" main
(cd "$STD_MAIN/src/app" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" >/dev/null)
assert_link "$STD_MAIN/.opencode/opencode.jsonc" "$RENDERED_REPO_CFG" "standard clone main (subdir): .opencode/opencode.jsonc linked"
assert_eq "$(git -C "$STD_MAIN" status --porcelain)" "" "standard clone main (subdir): git status clean"
(cd "$STD_MAIN" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" --check >/dev/null) && pass "standard clone main: --check passes"

# 6d. Standard non-bare clone on master
STD_MASTER="$TMP/std-master"
make_std_repo "$STD_MASTER" master
(cd "$STD_MASTER" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" >/dev/null)
assert_eq "$(git -C "$STD_MASTER" config --local --get factory.defaultBranch)" "master" "standard clone master: factory.defaultBranch=master"
assert_eq "$(git -C "$STD_MASTER" status --porcelain)" "" "standard clone master: git status clean"

echo "=== 7. All refusal cases for zero-parameter factory-init ==="
expect_fail() {
  local dir="$1" needle="$2" label="$3"
  set +e
  local out
  out=$(cd "$dir" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" 2>&1)
  local rc=$?
  set -e
  if [ "$rc" -ne 0 ] && printf '%s' "$out" | grep -qF -- "$needle"; then
    pass "$label"
  else
    fail "$label (rc=$rc, out='$out')"
  fi
}

# E1: non-git dir
NONGIT="$TMP/nongit"
mkdir -p "$NONGIT"
expect_fail "$NONGIT" "not inside a Git repository" "E1: refuses non-Git dir"

# E2: bare repo dir itself
expect_fail "$BARE_MAIN" "bare Git repository" "E2: refuses bare repo dir itself"

# E3: detached HEAD
DET="$TMP/detached"
make_std_repo "$DET" main
git -C "$DET" checkout -q --detach HEAD
expect_fail "$DET" "HEAD is detached" "E3: refuses detached HEAD"

# E4 (D5): feature worktree when factory IS ALREADY ON
expect_fail "$WT_FEAT" "factory-init with no parameters runs only in the main worktree" "E4 (D5): refuses feature worktree when factory is on"

# E4: non-default branch dev
DEV_REPO="$TMP/dev-repo"
make_std_repo "$DEV_REPO" main
git -C "$DEV_REPO" checkout -q -b dev
expect_fail "$DEV_REPO" "on branch 'dev'" "E4: refuses non-default branch 'dev'"

# E4: folder named main but checked out on branch dev
NAMED_MAIN="$TMP/named-main/main"
make_std_repo "$NAMED_MAIN" main
git -C "$NAMED_MAIN" checkout -q -b dev
expect_fail "$NAMED_MAIN" "on branch 'dev'" "E4: refuses folder named 'main' on branch 'dev'"

# E5: both main and master exist with no origin/HEAD
BOTH="$TMP/both-branches"
make_std_repo "$BOTH" main
git -C "$BOTH" branch master
expect_fail "$BOTH" "cannot tell the default branch" "E5: refuses ambiguous main+master"

# E7: factory repo itself
expect_fail "$CLONE" "is the factory repository" "E7: refuses factory repository itself"

# E6: tracked .factory
TRK="$TMP/tracked-factory"
make_std_repo "$TRK" main
mkdir -p "$TRK/.factory"
echo "x" > "$TRK/.factory/notes.md"
git -C "$TRK" add -f .factory/notes.md
git -C "$TRK" commit -q -m "track factory"
expect_fail "$TRK" "Git tracks .factory" "E6: refuses tracked .factory"

# E6: real non-symlink file at .opencode/opencode.jsonc
REALCFG="$TMP/real-opencode-cfg"
make_std_repo "$REALCFG" main
mkdir -p "$REALCFG/.opencode"
echo "{}" > "$REALCFG/.opencode/opencode.jsonc"
expect_fail "$REALCFG" "exists and is not a link" "E6: refuses non-symlink .opencode/opencode.jsonc"

# extensions.worktreeConfig=true override
WTCFG_BARE="$TMP/wtcfg.git"
WTCFG_MAIN="$TMP/wtcfg-wt/main"
SEED_WTC="$TMP/seed-wtc"
make_std_repo "$SEED_WTC" main
git clone -q --bare "$SEED_WTC" "$WTCFG_BARE"
git -C "$WTCFG_BARE" worktree add -q "$WTCFG_MAIN" main
git -C "$WTCFG_MAIN" config --local extensions.worktreeConfig true
git -C "$WTCFG_MAIN" config --worktree core.bare false
git -C "$WTCFG_MAIN" config --worktree core.hooksPath /tmp/override-hooks
expect_fail "$WTCFG_MAIN" "has a worktree-specific value" "extensions.worktreeConfig=true override refused"

echo "=== 8. Preserved flags (--hook, DIR, --main, --remove) and D6 state/ ==="
# --hook on uninitialized repo exits 0 and does nothing
UNINIT="$TMP/uninit"
make_std_repo "$UNINIT" main
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" --hook "$UNINIT"
if [ ! -e "$UNINIT/.opencode/opencode.jsonc" ]; then pass "--hook on uninitialized repo does nothing"; else fail "--hook touched uninitialized repo"; fi

# --hook on initialized repo's feature worktree sets it up
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" --hook "$WT_FEAT"
assert_link "$WT_FEAT/.opencode/opencode.jsonc" "$RENDERED_REPO_CFG" "--hook sets up feature worktree"

# explicit DIR on another worktree
WT_FEAT2="$TMP/bare-main-wt/main.factory-r2"
git -C "$BARE_MAIN" worktree add -q -b factory/r2 "$WT_FEAT2" main
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" "$WT_FEAT2" >/dev/null
assert_link "$WT_FEAT2/.opencode/opencode.jsonc" "$RENDERED_REPO_CFG" "factory-init DIR sets up explicit worktree"

# --main alias
STD_ALIAS="$TMP/std-alias"
make_std_repo "$STD_ALIAS" main
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" --main "$STD_ALIAS" >/dev/null
assert_link "$STD_ALIAS/.opencode/opencode.jsonc" "$RENDERED_REPO_CFG" "factory-init --main DIR works as alias"

# --remove
HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$FI" --remove "$STD_ALIAS" >/dev/null
if [ -z "$(git -C "$STD_ALIAS" config --local --get factory.main 2>/dev/null || true)" ] && [ ! -e "$STD_ALIAS/.opencode/opencode.jsonc" ]; then
  pass "factory-init --remove disables hooks and removes config link"
else
  fail "factory-init --remove did not clean up"
fi

# D6: factory-run uses ~/.config/factory/state, never $KIT/state
if grep -q 'XDG_CONFIG_HOME.*/factory/state' "$CLONE/bin/factory-run" && ! grep -q '\$KIT/state' "$CLONE/bin/factory-run"; then
  pass "D6: factory-run writes day logs to ~/.config/factory/state, never KIT/state"
else
  fail "D6: factory-run still references KIT/state"
fi

echo "=== 9. Release zip packaging and install from unpacked zip ==="
UNZIP_DIR="$TMP/unzipped"
mkdir -p "$UNZIP_DIR"
unzip -q "$ZIP" -d "$UNZIP_DIR"
assert_file "$UNZIP_DIR/software-factory-4.7/MANIFEST.sha256" "zip unpacks into single top folder software-factory-4.7/"
(cd "$UNZIP_DIR/software-factory-4.7" && sha256sum -c MANIFEST.sha256 >/dev/null) && pass "MANIFEST.sha256 verifies 100% inside unpacked zip"

bad_entries=$(unzip -l "$ZIP" | grep -E '(.git/|__pycache__/|.pyc$|factory-setup.md$|models/models.json$|kit-path$|path.sh$)' || true)
assert_eq "$bad_entries" "" "0 forbidden/machine-local/.git entries inside release zip"

H3="$TMP/home3"
XDG3="$H3/.config"
mkdir -p "$H3" "$XDG3"
write_mock_models_json "$XDG3/factory"
HOME="$H3" XDG_CONFIG_HOME="$XDG3" "$UNZIP_DIR/software-factory-4.7/install" --yes >/dev/null
HOME="$H3" XDG_CONFIG_HOME="$XDG3" "$UNZIP_DIR/software-factory-4.7/install" --check >/dev/null && pass "./install and --check pass from unpacked release zip"

echo "=== 10. Live OpenCode v2.6.3 checks (private HOME/XDG, 0 model calls, 0 lingering processes) ==="
OC_HOME="$TMP/oc-home"
mkdir -p "$OC_HOME/config" "$OC_HOME/data" "$OC_HOME/state" "$OC_HOME/cache"
write_mock_models_json "$OC_HOME/config/factory"
HOME="$OC_HOME" XDG_CONFIG_HOME="$OC_HOME/config" XDG_DATA_HOME="$OC_HOME/data" XDG_STATE_HOME="$OC_HOME/state" XDG_CACHE_HOME="$OC_HOME/cache" "$CLONE/install" --yes >/dev/null

OC_PROJ="$TMP/oc-proj"
make_std_repo "$OC_PROJ" main
(cd "$OC_PROJ" && HOME="$OC_HOME" XDG_CONFIG_HOME="$OC_HOME/config" XDG_DATA_HOME="$OC_HOME/data" XDG_STATE_HOME="$OC_HOME/state" XDG_CACHE_HOME="$OC_HOME/cache" "$FI" >/dev/null)

oc_cfg=$(cd "$OC_PROJ" && HOME="$OC_HOME" XDG_CONFIG_HOME="$OC_HOME/config" XDG_DATA_HOME="$OC_HOME/data" XDG_STATE_HOME="$OC_HOME/state" XDG_CACHE_HOME="$OC_HOME/cache" opencode debug config --standalone 2>&1)
assert_contains "$oc_cfg" "factory-orchestrator" "opencode v2.6.3 debug config --standalone loads project config"

oc_ag_ids=$(cd "$OC_PROJ" && HOME="$OC_HOME" XDG_CONFIG_HOME="$OC_HOME/config" XDG_DATA_HOME="$OC_HOME/data" XDG_STATE_HOME="$OC_HOME/state" XDG_CACHE_HOME="$OC_HOME/cache" opencode debug agents --standalone 2>&1 | python3.14 -c 'import json,sys; d=json.load(sys.stdin); print(" ".join(a.get("id","") for a in d))')
for ag in factory-orchestrator factory-planner factory-builder factory-builder-strong factory-verifier factory-reviewer factory-review-rules factory-review-bugs factory-review-history factory-review-score; do
  assert_contains "$oc_ag_ids" "$ag" "opencode v2.6.3 loads agent $ag"
done

lingering=$(pgrep -f "$OC_HOME" || true)
assert_eq "$lingering" "" "0 lingering opencode processes for private test HOME"

echo "=== 11. Round 2: symlinked scripts, ./install --yes without stdin, read-only zip build ==="
REPO_REAL=$(cd "$REPO" && pwd -P)
S="$TMP/sym"
mkdir -p "$S/home/bin" "$S/chain" "$S/mockbin"
printf '#!/bin/bash\nprintf "openai/gpt-5\\nanthropic/claude-sonnet-4\\n"\n' > "$S/mockbin/opencode"
chmod +x "$S/mockbin/opencode"

# 11a. Symlinked ./install (absolute link, then relative chained link)
ln -s "$REPO_REAL/install" "$S/home/bin/sf-install"
ln -s "../home/bin/sf-install" "$S/chain/install-link"
HS="$S/home-install"
mkdir -p "$HS"
HOME="$HS" XDG_CONFIG_HOME="$HS/.config" PATH="$S/mockbin:$PATH" "$S/chain/install-link" --yes </dev/null >/dev/null 2>&1 && pass "symlinked ./install (relative chained link) runs" || fail "symlinked ./install failed"
assert_eq "$(cat "$HS/.config/factory/kit-path" 2>/dev/null)" "$REPO_REAL" "symlinked ./install writes kit-path of the real repository"
HS2="$S/home-install2"
mkdir -p "$HS2"
HOME="$HS2" XDG_CONFIG_HOME="$HS2/.config" PATH="$S/mockbin:$PATH" "$S/home/bin/sf-install" --yes </dev/null >/dev/null 2>&1 && pass "symlinked ./install (absolute link) runs" || fail "symlinked ./install (absolute) failed"
assert_eq "$(cat "$HS2/.config/factory/kit-path" 2>/dev/null)" "$REPO_REAL" "symlinked ./install (absolute) writes kit-path of the real repository"

# 11b. Symlinked factory-init: Anvil repro (absolute link) and relative chained link
ln -s "$REPO_REAL/bin/factory-init" "$S/home/bin/factory-init"
ln -s "../home/bin/factory-init" "$S/chain/fi-link"
for variant in abs chain; do
  P="$S/proj-$variant"
  mkdir -p "$P"
  (cd "$P" && git init -q -b main && git config user.name Test && git config user.email t@e.invalid && echo x > a && git add a && git commit -q -m init)
  if [ "$variant" = abs ]; then CMD="$S/home/bin/factory-init"; else CMD="$S/chain/fi-link"; fi
  set +e
  out=$(cd "$P" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" PATH="$S/home/bin:$S/mockbin:$PATH" "$CMD" 2>&1)
  rc=$?
  set -e
  assert_eq "$rc" "0" "symlinked factory-init ($variant) exits 0"
  if printf '%s' "$out" | grep -q 'cannot stat'; then fail "symlinked factory-init ($variant) printed cp error"; else pass "symlinked factory-init ($variant) prints no cp error"; fi
  hook=$(grep -o '/.*hooks/dispatch' "$P/.git/factory-hooks/pre-commit" 2>/dev/null || true)
  assert_eq "$hook" "$REPO_REAL/hooks/dispatch" "symlinked factory-init ($variant) writes hook wrapper to repo hooks/dispatch"
  missing=""
  for f in notes.md required-tools.txt ledger.md findings.md protected-paths.txt tasks/TEMPLATE.md; do
    [ -f "$P/.factory/$f" ] || missing="$missing $f"
  done
  assert_eq "$missing" "" "symlinked factory-init ($variant) seeds all 6 .factory template files"
  assert_link "$P/.opencode/opencode.jsonc" "$HS/.config/factory/rendered/opencode/factory-repo.jsonc" "symlinked factory-init ($variant) links rendered repo config"
done

# 11c. factory-init: a missing template stops with a non-zero exit
BROKEN="$S/broken-repo"
mkdir -p "$BROKEN" && (cd "$REPO_REAL" && tar --exclude=./.git -cf - .) | (tar -xf - -C "$BROKEN")
rm -f "$BROKEN/templates/notes.md"
PB="$S/proj-broken"
mkdir -p "$PB"
(cd "$PB" && git init -q -b main && git config user.name Test && git config user.email t@e.invalid && echo x > a && git add a && git commit -q -m init)
set +e
out=$(cd "$PB" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" FACTORY_KIT="$BROKEN" "$BROKEN/bin/factory-init" 2>&1)
rc=$?
set -e
if [ "$rc" -ne 0 ]; then pass "factory-init exits non-zero when a template is missing"; else fail "factory-init exited 0 with a missing template"; fi
assert_contains "$out" "cannot copy template" "factory-init reports the missing template"

# 11d. Symlinked factory-status --doctor and factory-models show
ln -s "$REPO_REAL/bin/factory-status" "$S/home/bin/factory-status"
ln -s "../home/bin/factory-status" "$S/chain/status-link"
ln -s "$REPO_REAL/bin/factory-models" "$S/home/bin/factory-models"
ln -s "../home/bin/factory-models" "$S/chain/models-link"
P="$S/proj-abs"
direct=$(cd "$P" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" "$REPO_REAL/bin/factory-status" --doctor 2>&1 || true)
for CMD in "$S/home/bin/factory-status" "$S/chain/status-link"; do
  via=$(cd "$P" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" "$CMD" --doctor 2>&1 || true)
  assert_eq "$via" "$direct" "symlinked factory-status --doctor ($(basename "$CMD")) matches direct run"
done
direct=$(HOME="$HS" XDG_CONFIG_HOME="$HS/.config" "$REPO_REAL/bin/factory-models" show 2>&1 || true)
for CMD in "$S/home/bin/factory-models" "$S/chain/models-link"; do
  via=$(HOME="$HS" XDG_CONFIG_HOME="$HS/.config" "$CMD" show 2>&1 || true)
  assert_eq "$via" "$direct" "symlinked factory-models show ($(basename "$CMD")) matches direct run"
done
assert_contains "$direct" "factory-orchestrator" "factory-models show lists the factory agents"

# 11e. Symlinked hooks/dispatch finds the kit from the real hooks folder
ln -s "$REPO_REAL/hooks/dispatch" "$S/home/bin/dispatch"
ln -s "../home/bin/dispatch" "$S/chain/dispatch-link"
for CMD in "$S/home/bin/dispatch" "$S/chain/dispatch-link"; do
  set +e
  out=$(cd "$P" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" FACTORY_KIT="" "$CMD" pre-commit 2>&1)
  rc=$?
  set -e
  if printf '%s' "$out" | grep -qiE 'no such file|not found|cannot'; then fail "symlinked dispatch ($(basename "$CMD")) cannot find kit files: $out"; else pass "symlinked dispatch ($(basename "$CMD")) runs (rc=$rc) without missing kit files"; fi
done
direct=$(cd "$P" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" FACTORY_KIT="" "$REPO_REAL/hooks/dispatch" pre-commit 2>&1; echo "rc=$?")
via=$(cd "$P" && HOME="$HS" XDG_CONFIG_HOME="$HS/.config" FACTORY_KIT="" "$S/chain/dispatch-link" pre-commit 2>&1; echo "rc=$?")
assert_eq "$via" "$direct" "symlinked dispatch output matches direct dispatch"

# 11f. Symlinked Python helpers locate sibling modules (factory-checks, factory-rules)
for h in factory-checks factory-rules; do
  ln -s "$REPO_REAL/bin/$h" "$S/home/bin/$h"
  direct=$("$REPO_REAL/bin/$h" --help 2>&1 || true)
  via=$("$S/home/bin/$h" --help 2>&1 || true)
  assert_eq "$via" "$direct" "symlinked $h --help matches direct run"
done

# 11g. Fresh ./install --yes with no stdin
HY="$S/home-yes"
mkdir -p "$HY"
set +e
HOME="$HY" XDG_CONFIG_HOME="$HY/.config" PATH="$S/mockbin:$PATH" "$REPO_REAL/install" --yes </dev/null >"$S/yes.out" 2>&1
rc=$?
set -e
assert_eq "$rc" "0" "fresh ./install --yes </dev/null exits 0"
assert_file "$HY/.config/factory/models.json" "fresh ./install --yes </dev/null writes models.json with defaults"
HN="$S/home-no"
mkdir -p "$HN"
set +e
HOME="$HN" XDG_CONFIG_HOME="$HN/.config" PATH="$S/mockbin:$PATH" "$REPO_REAL/install" </dev/null >/dev/null 2>&1
rc=$?
set -e
assert_eq "$rc" "1" "fresh ./install without --yes and no stdin still stops (interactive wizard kept)"

# 11h. Read-only repository: zip build does not write MANIFEST.sha256
RO="$S/ro-repo"
mkdir -p "$RO" && (cd "$REPO_REAL" && tar --exclude=./.git -cf - .) | (tar -xf - -C "$RO")
chmod -R a-w "$RO"
set +e
python3.14 "$REPO_REAL/tools/build-release-zip.py" --repo "$RO" --out "$S/ro.zip" >/dev/null 2>&1
rc=$?
set -e
assert_eq "$rc" "0" "build-release-zip.py builds from a read-only repository copy"
cmp -s "$RO/MANIFEST.sha256" "$REPO_REAL/MANIFEST.sha256" && pass "read-only build leaves MANIFEST.sha256 unchanged" || fail "read-only build changed MANIFEST.sha256"
if [ -f "$S/ro.zip" ]; then
  mkdir -p "$S/ro-unzip" && unzip -q "$S/ro.zip" -d "$S/ro-unzip"
  (cd "$S/ro-unzip/software-factory-4.7" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1) && pass "zip from read-only build verifies against its MANIFEST.sha256" || fail "zip from read-only build fails manifest check"
fi
chmod -R u+w "$RO"
python3.14 "$REPO_REAL/tools/build-release-zip.py" --repo "$RO" --write-manifest >/dev/null 2>&1 || true
(cd "$RO" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1) && pass "--write-manifest writes a correct MANIFEST.sha256" || fail "--write-manifest output is wrong"

echo "=== SUMMARY ==="
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
