#!/usr/bin/env bash
set -uo pipefail

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
REPO="${1:-}"
if [ -z "$REPO" ]; then if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi; fi
ZIP="${FACTORY_TEST_ZIP:-${2:-$ROOT/out/software-factory-4.7.zip}}"
BASE_REPO="${FACTORY_BASE_REPO:-}"
PY="$REPO/bin/factory-python"
export PYTHONDONTWRITEBYTECODE=1

PASS=0
FAIL=0
TMPDIRS=()

cleanup() {
  for d in "${TMPDIRS[@]:-}"; do
    [ -n "$d" ] && rm -rf "$d"
  done
}
trap cleanup EXIT

ok() {
  PASS=$((PASS + 1))
  printf '  PASS: %s\n' "$1"
}

fail() {
  FAIL=$((FAIL + 1))
  printf '  FAIL: %s\n' "$1"
}

check_eq() {
  local desc="$1" got="$2" want="$3"
  if [ "$got" = "$want" ]; then
    ok "$desc"
  else
    fail "$desc (got='$got', want='$want')"
  fi
}

echo "=== 0. Read-only MANIFEST.sha256 & File Mode Checks ==="
if [ -f "$REPO/MANIFEST.sha256" ] && (cd "$REPO" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1); then
  ok "MANIFEST.sha256 verifies all repository files cleanly (read-only)"
else
  fail "MANIFEST.sha256 verification failed"
fi

if [ -f "$ZIP" ]; then
  ok "Release zip exists at $ZIP"
else
  fail "Release zip missing at $ZIP"
fi

MODE_DRIFT=$("$PY" - "$BASE_REPO" "$REPO" <<'PY'
import os, sys
base, cur = sys.argv[1], sys.argv[2]
drifts = []
for root, _, files in os.walk(cur):
    for f in files:
        p = os.path.join(root, f)
        rel = os.path.relpath(p, cur)
        bp = os.path.join(base, rel)
        if os.path.exists(bp):
            m1 = os.stat(bp).st_mode & 0o777
            m2 = os.stat(p).st_mode & 0o777
            if m1 != m2:
                drifts.append(f"{rel}:{oct(m1)}->{oct(m2)}")
print("OK" if not drifts else ",".join(drifts))
PY
)
check_eq "Zero file mode drift across entire repo/ vs base" "$MODE_DRIFT" "OK"

BIN_MODE_CHECK=$("$PY" - "$REPO" <<'PY'
import pathlib, stat, sys
r = pathlib.Path(sys.argv[1]) / "bin"
bad = [f.name for f in sorted(r.iterdir()) if f.is_file() and stat.S_IMODE(f.stat().st_mode) != 0o755]
print("OK" if not bad else ",".join(bad))
PY
)
check_eq "All repo/bin/ scripts have executable mode 0755" "$BIN_MODE_CHECK" "OK"

echo "=== 1. AUDIT-01, AUDIT-02, AUDIT-03, AUDIT-04: Pi policy-template.json & policy.ts ==="
PI_TMP=$(mktemp -d)
TMPDIRS+=("$PI_TMP")
mkdir -p "$PI_TMP/repo/src" "$PI_TMP/repo/.factory/review/raw" "$PI_TMP/repo/tests/acceptance" "$PI_TMP/repo/.factory/handoff" "$PI_TMP/repo/.factory/runs"
echo "x = 1" > "$PI_TMP/repo/src/app.py"
ln -s "../../../src/app.py" "$PI_TMP/repo/.factory/review/raw/escape-link.md"

PI_SYM_DIR=$(mktemp -d)
TMPDIRS+=("$PI_SYM_DIR")
mkdir -p "$PI_SYM_DIR/repo/src" "$PI_SYM_DIR/repo/.factory/review"
ln -s "../../src" "$PI_SYM_DIR/repo/.factory/review/raw"

PI_FAC_SYM=$(mktemp -d)
TMPDIRS+=("$PI_FAC_SYM")
mkdir -p "$PI_FAC_SYM/repo" "$PI_FAC_SYM/outside/review/raw"
ln -s "$PI_FAC_SYM/outside" "$PI_FAC_SYM/repo/.factory"

NODE_OUT=$(node --input-type=module - "$REPO" "$PI_TMP/repo" "$PI_SYM_DIR/repo" "$PI_FAC_SYM/repo" <<'NODE'
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const [repo, rr, rrRawLink, rrFacLink] = process.argv.slice(2);
const policyMod = await import(path.join(repo, "pi", "extensions", "factory", "policy.ts"));
const pol = JSON.parse(fs.readFileSync(path.join(repo, "pi", "policy-template.json"), "utf8"));
const ev = (ag, tool, input, root = rr) => policyMod.evaluateToolCall(pol, ag, tool, input, root);

// AUDIT-01: verifier has edit & write in policy-template.json
assert.ok(pol.agents["factory-verifier"].tools.includes("edit"), "verifier missing edit");
assert.ok(pol.agents["factory-verifier"].tools.includes("write"), "verifier missing write");
assert.equal(ev("factory-verifier", "write", { path: "tests/acceptance/test_ac1.py" }).decision, "allow");
assert.equal(ev("factory-verifier", "edit", { path: ".factory/handoff/from-verifier.md" }).decision, "allow");
assert.equal(ev("factory-verifier", "write", { path: "src/app.py" }).decision, "deny");
assert.equal(ev("factory-verifier", "edit", { path: ".factory/workflows.json" }).decision, "deny");

// AUDIT-04: orchestrator has edit & write in policy-template.json
assert.ok(pol.agents["factory-orchestrator"].tools.includes("edit"), "orchestrator missing edit");
assert.ok(pol.agents["factory-orchestrator"].tools.includes("write"), "orchestrator missing write");
assert.equal(ev("factory-orchestrator", "write", { path: ".factory/runs/req1.md" }).decision, "allow");
assert.equal(ev("factory-orchestrator", "edit", { path: ".factory/handoff/req1/to-verifier.md" }).decision, "allow");
assert.equal(ev("factory-orchestrator", "write", { path: "src/app.py" }).decision, "deny");
assert.equal(ev("factory-orchestrator", "edit", { path: ".factory/workflows.json" }).decision, "deny");

// reviewer stays strictly read-only without edit/write
assert.ok(!pol.agents["factory-reviewer"].tools.includes("edit"), "reviewer must not have edit");
assert.ok(!pol.agents["factory-reviewer"].tools.includes("write"), "reviewer must not have write");
assert.equal(ev("factory-reviewer", "write", { path: ".factory/review/raw/req1-reviewer-1.md" }).decision, "deny");

// AUDIT-02: 4 review subagents can edit/write ONLY .factory/review/raw/*; symlinks, escapes, metachars, MCP denied
for (const ag of ["factory-review-rules", "factory-review-bugs", "factory-review-history", "factory-review-score"]) {
  assert.ok(pol.agents[ag].tools.includes("edit"), ag + " missing edit");
  assert.ok(pol.agents[ag].tools.includes("write"), ag + " missing write");
  assert.equal(pol.agents[ag].read_only, true, ag + " must remain read_only");
  assert.equal(pol.agents[ag].allow_mcp, false, ag + " must deny mcp");

  assert.equal(ev(ag, "write", { path: ".factory/review/raw/req1-out-1.md" }).decision, "allow", ag + " raw write");
  assert.equal(ev(ag, "edit", { path: ".factory/review/raw/req1-out-1.md" }).decision, "allow", ag + " raw edit");
  assert.equal(ev(ag, "write", { path: "src/app.py" }).decision, "deny", ag + " product write");
  assert.equal(ev(ag, "edit", { path: ".factory/review/other.md" }).decision, "deny", ag + " outside raw");
  assert.equal(ev(ag, "write", { path: ".factory/review/raw/../../src/app.py" }).decision, "deny", ag + " traversal");
  assert.equal(ev(ag, "write", { path: "/tmp/escape.md" }).decision, "deny", ag + " abs outside");
  assert.equal(ev(ag, "write", { path: ".factory/review/raw/escape-link.md" }).decision, "deny", ag + " leaf symlink");
  assert.equal(ev(ag, "write", { path: ".factory/review/raw/x.md" }, rrRawLink).decision, "deny", ag + " raw dir symlink");
  assert.equal(ev(ag, "write", { path: ".factory/review/raw/x.md" }, rrFacLink).decision, "deny", ag + " .factory symlink");
  assert.equal(ev(ag, "bash", { command: "git status; id" }).decision, "deny", ag + " shell metachar ;");
  assert.equal(ev(ag, "bash", { command: "git log | cat" }).decision, "deny", ag + " shell metachar |");
  assert.equal(ev(ag, "mcp__github__list_issues", {}).decision, "deny", ag + " mcp");
  assert.equal(ev(ag, "chrome-devtools_click", {}).decision, "deny", ag + " devtools");
}

// AUDIT-03: factory-continue permissions in Pi policy (orchestrator + planner allow/ask, others deny)
assert.equal(ev("factory-orchestrator", "bash", { command: "factory-continue --status" }).decision, "allow");
assert.equal(ev("factory-orchestrator", "bash", { command: "factory-continue --status req-1" }).decision, "allow");
assert.equal(ev("factory-orchestrator", "bash", { command: "factory-continue --check req-1" }).decision, "allow");
assert.equal(ev("factory-orchestrator", "bash", { command: "factory-continue req-1" }).decision, "ask");
assert.equal(ev("factory-orchestrator", "bash", { command: "factory-continue --status; id" }).decision, "deny");
assert.equal(ev("factory-orchestrator", "bash", { command: "factory-continue req-1 && id" }).decision, "deny");
// F-1 regression: single-backslash and literal newline/tab/CR denied in Pi policy
for (const badCmd of [
  "factory-continue --status \\x",
  "factory-continue --status\nid",
  "factory-continue --status\tid",
  "factory-continue --status\rid",
  "factory-continue --check \\x",
  "factory-continue --check\nid",
  "factory-continue --check\tid",
  "factory-continue --check\rid",
]) {
  assert.equal(ev("factory-orchestrator", "bash", { command: badCmd }).decision, "deny", "F-1 orch Pi: " + JSON.stringify(badCmd));
}
for (const badCmd of [
  "factory-continue --status \\x",
  "factory-continue --status\nid",
  "factory-continue --status\tid",
  "factory-continue --status\rid",
]) {
  assert.equal(ev("factory-planner", "bash", { command: badCmd }).decision, "deny", "F-1 planner Pi: " + JSON.stringify(badCmd));
}

assert.equal(ev("factory-planner", "bash", { command: "factory-continue --status" }).decision, "allow");
assert.equal(ev("factory-planner", "bash", { command: "factory-continue --status req-1" }).decision, "allow");
assert.equal(ev("factory-planner", "bash", { command: "factory-continue --check req-1" }).decision, "deny");
assert.equal(ev("factory-planner", "bash", { command: "factory-continue req-1" }).decision, "deny");
assert.equal(ev("factory-planner", "bash", { command: "factory-continue --status; id" }).decision, "deny");

for (const ag of ["factory-builder", "factory-builder-strong", "factory-verifier"]) {
  assert.notEqual(ev(ag, "bash", { command: "factory-continue --status" }).decision, "allow", ag + " continue status");
  assert.notEqual(ev(ag, "bash", { command: "factory-continue req-1" }).decision, "allow", ag + " continue req");
}
for (const ag of ["factory-reviewer", "factory-review-rules"]) {
  assert.equal(ev(ag, "bash", { command: "factory-continue --status" }).decision, "deny", ag + " continue status");
  assert.equal(ev(ag, "bash", { command: "factory-continue req-1" }).decision, "deny", ag + " continue req");
}

console.log("NODE_PI_POLICY_OK");
NODE
)
check_eq "AUDIT-01/02/03/04: Pi policy-template.json & policy.ts enforcement" "$NODE_OUT" "NODE_PI_POLICY_OK"

# Also check OpenCode rendered frontmatter for AUDIT-03
OC_CONT_CHECK=$("$PY" - "$REPO" <<'PY'
import json, pathlib, sys
repo = pathlib.Path(sys.argv[1])
def load_perms(name):
    txt = (repo / "opencode" / "agents-src" / f"{name}.md").read_text(encoding="utf-8")
    for line in txt.splitlines():
        if line.startswith("permissions: "):
            return json.loads(line[len("permissions: "):])
    raise RuntimeError(f"no permissions in {name}")

op = load_perms("factory-orchestrator")
pp = load_perms("factory-planner")
assert {"action": "shell", "resource": "factory-continue *", "effect": "ask"} in op
assert {"action": "shell", "resource": "factory-continue --status*", "effect": "allow"} in op
assert {"action": "shell", "resource": "factory-continue --check*", "effect": "allow"} in op
assert {"action": "shell", "resource": "factory-continue --status*", "effect": "allow"} in pp
assert not any(r["action"] == "shell" and "factory-continue --check" in r["resource"] for r in pp)
assert {"action": "shell", "resource": "factory-continue *", "effect": "deny"} in pp
for name in ("factory-orchestrator", "factory-planner"):
    for r in load_perms(name):
        if r["action"] == "shell" and "factory-continue" in r["resource"]:
            assert not r["resource"].startswith("*"), f"leading wildcard in {name}: {r}"
import fnmatch
def eval_oc_shell(perms, cmd):
    dec = "ask"
    for r in perms:
        if r["action"] == "shell" and fnmatch.fnmatchcase(cmd, r["resource"]):
            dec = r["effect"]
    return dec

assert {"action": "shell", "resource": "factory-continue *\\*", "effect": "deny"} in op
assert {"action": "shell", "resource": "factory-continue *\\*", "effect": "deny"} in pp
for bad in (
    "factory-continue --status \\x",
    "factory-continue --status\nid",
    "factory-continue --status\tid",
    "factory-continue --status\rid",
    "factory-continue --check \\x",
    "factory-continue --check\nid",
    "factory-continue --check\tid",
    "factory-continue --check\rid",
):
    assert eval_oc_shell(op, bad) == "deny", f"F-1 orch OC failed: {bad!r}"
for bad in (
    "factory-continue --status \\x",
    "factory-continue --status\nid",
    "factory-continue --status\tid",
    "factory-continue --status\rid",
):
    assert eval_oc_shell(pp, bad) == "deny", f"F-1 planner OC failed: {bad!r}"
print("OC_CONTINUE_OK")
PY
)
check_eq "AUDIT-03: OpenCode frontmatter factory-continue rules & 0 leading wildcards" "$OC_CONT_CHECK" "OC_CONTINUE_OK"

echo "=== 2. AUDIT-05: factory-workflows --base <base> in factory-verifier.md ==="
VMD="$REPO/opencode/agents-src/factory-verifier.md"
if grep -q 'factory-workflows run --base <base>' "$VMD" && grep -q '<request_base>' "$VMD" && ! grep -q 'factory-workflows run --base <start>' "$VMD"; then
  ok "AUDIT-05: opencode/agents-src/factory-verifier.md uses --base <base> (and notes <request_base>)"
else
  fail "AUDIT-05: opencode/agents-src/factory-verifier.md still uses --base <start> or misses <base>"
fi

echo "=== 3. AUDIT-06: bin/factory-state proof --final accepts verify, final, user ==="
run_state_proof_case() {
  local role="$1" expect_rc="$2" extra_env="${3:-}"
  local d
  d=$(mktemp -d)
  TMPDIRS+=("$d")
  git -C "$d" init -q -b main
  git -C "$d" config user.email "test@example.com"
  git -C "$d" config user.name "Test"
  echo ".factory/" >> "$d/.git/info/exclude"
  echo "hello" > "$d/a.txt"
  git -C "$d" add a.txt
  git -C "$d" commit -q -m "init"
  local sha
  sha=$(git -C "$d" rev-parse HEAD)
  mkdir -p "$d/.factory"
  echo "T-1 $role" > "$d/.factory/ACTIVE"
  local aux; aux=$(mktemp -d); TMPDIRS+=("$aux"); local fp="$aux/fp.json" pend="$aux/pend.tsv"
  (cd "$d" && "$PY" "$REPO/bin/factory-state" save "$fp")
  printf 'checks.all\ttree\t-\tPASS\t-\t-\ngate.full\ttree\t-\tPASS\t-\t-\n' > "$pend"
  if [ -n "$extra_env" ]; then
    (cd "$d" && env "$extra_env" "$PY" "$REPO/bin/factory-state" commit "$fp" "$pend")
  else
    (cd "$d" && "$PY" "$REPO/bin/factory-state" commit "$fp" "$pend")
  fi
  local out rc=0
  out=$(cd "$d" && "$PY" "$REPO/bin/factory-state" proof --final "$sha" 2>&1) || rc=$?
  if [ "$rc" -eq "$expect_rc" ]; then
    if [ "$expect_rc" -eq 0 ]; then
      local label="$role"; [ -n "$extra_env" ] && label="user"; ok "AUDIT-06: factory-state proof --final accepts role='$label'"
    elif printf '%s' "$out" | grep -q 'factory-run REQ TASK verify' && ! printf '%s' "$out" | grep -q 'factory-run REQ TASK final'; then
      ok "AUDIT-06: factory-state rejects role='$role' and error references 'factory-run REQ TASK verify'"
    else
      fail "AUDIT-06: unexpected proof --final error for role='$role': $out"
    fi
  else
    fail "AUDIT-06: role='$role' expected rc=$expect_rc, got rc=$rc ($out)"
  fi
}

run_state_proof_case "verify" 0
run_state_proof_case "final" 0
run_state_proof_case "build" 0 "FACTORY_GATE_FULL_BY_USER=1"
run_state_proof_case "build" 1

echo "=== 4. AUDIT-07: bin/factory-run --measure excludes validated verifier commits ==="
MR_TMP=$(mktemp -d)
TMPDIRS+=("$MR_TMP")
HOME_REPO="$MR_TMP/main"
WT_REPO="$MR_TMP/req-1"
mkdir -p "$MR_TMP/fakebin"
cat > "$MR_TMP/fakebin/wt" <<WTEOF
#!/usr/bin/env bash
printf '{"items":[{"branch":"factory/req-1","worktree":{"path":"%s"}}]}\n' "$WT_REPO"
exit 0
WTEOF
chmod 0755 "$MR_TMP/fakebin/wt"
mkdir -p "$HOME_REPO"
git -C "$HOME_REPO" init -q -b main
git -C "$HOME_REPO" config user.email "test@example.com"
git -C "$HOME_REPO" config user.name "Test"
git -C "$HOME_REPO" config factory.main main
mkdir -p "$HOME_REPO/src"
echo "base" > "$HOME_REPO/src/app.py"
git -C "$HOME_REPO" add src/app.py
git -C "$HOME_REPO" commit -q -m "init"
BASE_SHA=$(git -C "$HOME_REPO" rev-parse HEAD)

git -C "$HOME_REPO" worktree add -q -b factory/req-1 "$WT_REPO"
mkdir -p "$HOME_REPO/.factory/requests" "$HOME_REPO/.factory/approved"
cat > "$HOME_REPO/.factory/requests/req-1" <<EOF
branch=factory/req-1
worktree=$WT_REPO
base_sha=$BASE_SHA
EOF
echo "# T-1" > "$HOME_REPO/.factory/approved/T-1.md"

# Builder commit: 10 lines in src/app.py
for i in $(seq 1 10); do echo "line_$i = $i" >> "$WT_REPO/src/app.py"; done
git -C "$WT_REPO" add src/app.py
git -C "$WT_REPO" commit -q -m "T-1: add 10 lines"

# Validated verifier commit: 300 lines in tests/acceptance/test_ac1.py
mkdir -p "$WT_REPO/tests/acceptance"
for i in $(seq 1 300); do echo "# acc line $i" >> "$WT_REPO/tests/acceptance/test_ac1.py"; done
git -C "$WT_REPO" add tests/acceptance/test_ac1.py
git -C "$WT_REPO" commit -q -m "T-1: acceptance tests" -m "Factory-Role: verifier"

MEAS_OUT=$(cd "$HOME_REPO" && PATH="$MR_TMP/fakebin:$PATH" "$REPO/bin/factory-run" --measure req-1 T-1 2>&1)
if printf '%s' "$MEAS_OUT" | grep -q 'measure: T-1 lines=10 '; then
  ok "AUDIT-07: factory-run --measure excludes validated verifier commit (lines=10, not 310)"
else
  fail "AUDIT-07: expected lines=10, got: $MEAS_OUT"
fi

# Forged verifier commit touching product code (260 lines in src/app.py) MUST be counted
for i in $(seq 1 260); do echo "forged_$i = $i" >> "$WT_REPO/src/app.py"; done
git -C "$WT_REPO" add src/app.py
git -C "$WT_REPO" commit -q -m "T-1: forged verifier" -m "Factory-Role: verifier"

MEAS_FORGED=$(cd "$HOME_REPO" && PATH="$MR_TMP/fakebin:$PATH" "$REPO/bin/factory-run" --measure req-1 T-1 2>&1)
if printf '%s' "$MEAS_FORGED" | grep -q 'measure: T-1 lines=270 '; then
  ok "AUDIT-07: forged Factory-Role: verifier commit touching product code is NOT excluded (lines=270)"
else
  fail "AUDIT-07: expected lines=270 for forged commit, got: $MEAS_FORGED"
fi

# Option injection / invalid base_sha ref must fail closed
cat > "$HOME_REPO/.factory/requests/req-1" <<EOF
branch=factory/req-1
worktree=$WT_REPO
base_sha=--exec=id
EOF
if (cd "$HOME_REPO" && PATH="$MR_TMP/fakebin:$PATH" "$REPO/bin/factory-run" --measure req-1 T-1 >/dev/null 2>&1); then
  fail "AUDIT-07: invalid/option-like base_sha ref was not rejected"
else
  ok "AUDIT-07: invalid/option-like base_sha ref rejected cleanly"
fi

echo "=== 5. AUDIT-08: factory-issue origin <file:line> and <file> <line> ==="
for af in factory-verifier.md factory-builder.md factory-builder-strong.md; do
  if grep -q 'factory-issue origin <file:line>' "$REPO/opencode/agents-src/$af" && ! grep -q 'factory-issue origin <file> <line>' "$REPO/opencode/agents-src/$af"; then
    ok "AUDIT-08: $af uses factory-issue origin <file:line>"
  else
    fail "AUDIT-08: $af still has old factory-issue origin <file> <line>"
  fi
done

IS_TMP=$(mktemp -d)
TMPDIRS+=("$IS_TMP")
git -C "$IS_TMP" init -q -b main
git -C "$IS_TMP" config user.email "test@example.com"
git -C "$IS_TMP" config user.name "Test"
mkdir -p "$IS_TMP/src"
echo "line1" > "$IS_TMP/src/app.py"
git -C "$IS_TMP" add src/app.py
git -C "$IS_TMP" commit -q -m "init"
git -C "$IS_TMP" checkout -q -b factory/req-42
echo "line2_from_req42" >> "$IS_TMP/src/app.py"
git -C "$IS_TMP" add src/app.py
git -C "$IS_TMP" commit -q -m "T-1: add line2"
git -C "$IS_TMP" checkout -q main
git -C "$IS_TMP" merge -q --no-ff factory/req-42 -m "Merge branch 'factory/req-42'"

ORIG_1=$(cd "$IS_TMP" && "$PY" "$REPO/bin/factory-issue" origin src/app.py:2 2>&1)
check_eq "AUDIT-08: factory-issue origin <file:line> returns req-42" "$ORIG_1" "req-42"
ORIG_2=$(cd "$IS_TMP" && "$PY" "$REPO/bin/factory-issue" origin src/app.py 2 2>&1)
check_eq "AUDIT-08: factory-issue origin <file> <line> returns req-42" "$ORIG_2" "req-42"

BAD_OK=1
for bad in "src/app.py:0" "src/app.py:-1" "/etc/passwd:1" "../x:1" "-flag:1" "src/app.py:abc"; do
  rc=0
  (cd "$IS_TMP" && "$PY" "$REPO/bin/factory-issue" origin "$bad" >/dev/null 2>&1) || rc=$?
  if [ "$rc" -ne 2 ]; then BAD_OK=0; fail "AUDIT-08: expected rc=2 for '$bad', got $rc"; fi
done
rc=0; (cd "$IS_TMP" && "$PY" "$REPO/bin/factory-issue" origin -flag 1 >/dev/null 2>&1) || rc=$?
[ "$rc" -eq 2 ] || { BAD_OK=0; fail "AUDIT-08: expected rc=2 for '-flag 1', got $rc"; }
rc=0; (cd "$IS_TMP" && "$PY" "$REPO/bin/factory-issue" origin src/app.py 0 >/dev/null 2>&1) || rc=$?
[ "$rc" -eq 2 ] || { BAD_OK=0; fail "AUDIT-08: expected rc=2 for 'src/app.py 0', got $rc"; }
rc=0; (cd "$IS_TMP" && "$PY" "$REPO/bin/factory-issue" origin >/dev/null 2>&1) || rc=$?
[ "$rc" -eq 2 ] || { BAD_OK=0; fail "AUDIT-08: expected rc=2 for no args, got $rc"; }
[ "$BAD_OK" -eq 1 ] && ok "AUDIT-08: all invalid origin arguments exit 2"

echo "=== 6. AUDIT-09: bin/factory-integrity ACCEPT_RE matches all 6 patterns ==="
ACCEPT_RE=$(sed -n "s/^ACCEPT_RE='\(.*\)'$/\1/p" "$REPO/bin/factory-integrity" | head -n 1)
POS_OK=1
for p in   "tests/acceptance/foo.py"   "src/acceptanceTest/Bar.java"   "pkg/foo/acceptance_test.go"   "pkg/foo/auth_acceptance_test.go"   "src/test/java/FooAcceptanceTest.java"   "src/test/kotlin/BarAcceptanceIT.kt"   "BazAcceptanceTests.java"   "tests/test_acceptance.py"   "tests/test_acceptance_auth.py"   "tests/auth_acceptance_test.py"   "web/auth.acceptance.test.ts"   "web/acceptance.spec.jsx"   "web/foo.acceptance.test.mjs"   "tests/acceptance.rs"   "tests/auth_acceptance_flow.rs"
do
  if ! printf '%s\n' "$p" | grep -qE "$ACCEPT_RE"; then
    POS_OK=0
    fail "AUDIT-09: ACCEPT_RE did not match positive path '$p'"
  fi
done
[ "$POS_OK" -eq 1 ] && ok "AUDIT-09: ACCEPT_RE matches all 15 positive acceptance-test paths across 6 patterns"

NEG_OK=1
for p in   "src/app.py"   "pkg/foo/foo_test.go"   "tests/test_unit.py"   "web/app.test.ts"   "src/acceptance.rs"   "src/test/java/FooTest.java"
do
  if printf '%s\n' "$p" | grep -qE "$ACCEPT_RE"; then
    NEG_OK=0
    fail "AUDIT-09: ACCEPT_RE matched negative path '$p'"
  fi
done
[ "$NEG_OK" -eq 1 ] && ok "AUDIT-09: ACCEPT_RE rejects all 6 non-acceptance paths"

# Behavioral factory-integrity check on pkg/foo/acceptance_test.go
INT_TMP=$(mktemp -d)
TMPDIRS+=("$INT_TMP")
git -C "$INT_TMP" init -q -b main
git -C "$INT_TMP" config user.email "test@example.com"
git -C "$INT_TMP" config user.name "Test"
echo "module example.com/m" > "$INT_TMP/go.mod"
git -C "$INT_TMP" add go.mod
git -C "$INT_TMP" commit -q -m "init"
git -C "$INT_TMP" checkout -q -b feat/test-go
mkdir -p "$INT_TMP/pkg/foo"
echo "package foo" > "$INT_TMP/pkg/foo/acceptance_test.go"
git -C "$INT_TMP" add pkg/foo/acceptance_test.go
git -C "$INT_TMP" commit -q -m "T-1: builder touches go acceptance test"
if (cd "$INT_TMP" && "$REPO/bin/factory-integrity" main >/dev/null 2>&1); then
  fail "AUDIT-09: factory-integrity failed to block non-verifier pkg/foo/acceptance_test.go commit"
else
  ok "AUDIT-09: factory-integrity blocks non-verifier pkg/foo/acceptance_test.go commit"
fi

git -C "$INT_TMP" commit -q --amend -m "T-1: verifier go acceptance test" -m "Factory-Role: verifier"
if (cd "$INT_TMP" && "$REPO/bin/factory-integrity" main >/dev/null 2>&1); then
  ok "AUDIT-09: factory-integrity allows verifier pkg/foo/acceptance_test.go commit"
else
  fail "AUDIT-09: factory-integrity rejected valid verifier pkg/foo/acceptance_test.go commit"
fi

echo "=== 7. Hygiene: privacy, no-dashes, no-pycache ==="
PYC_COUNT=$(find "$REPO" -name '__pycache__' -o -name '*.pyc' | wc -l | tr -d ' ')
check_eq "Zero __pycache__ or .pyc files in repo/" "$PYC_COUNT" "0"

HYG_OUT=$("$PY" - "$REPO" <<'PY'
import pathlib, re, sys
repo = pathlib.Path(sys.argv[1])
priv = re.compile("(" + "|".join(["bri" + "an", "ehm" + "ann", "enligh" + "ten", "corp-" + "gateway"]) + ")", re.IGNORECASE)
hits = []
for p in sorted(repo.rglob("*")):
    if not p.is_file() or p.name == "MANIFEST.sha256":
        continue
    try:
        txt = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    if priv.search(txt):
        hits.append(f"privacy:{p.relative_to(repo)}")
print("OK" if not hits else ",".join(hits))
PY
)
check_eq "Zero privacy hits across repo/" "$HYG_OUT" "OK"

echo "=== SUMMARY ==="
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
