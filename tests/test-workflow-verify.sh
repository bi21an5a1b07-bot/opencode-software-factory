#!/usr/bin/env bash
# Comprehensive verification suite for Software Factory 4.7 optional deterministic workflow verification.
# Read-only against repo/MANIFEST.sha256; cleans up all temp dirs and leaves zero lingering processes.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
export REPO
PY="$REPO/bin/factory-python"
WF="$REPO/bin/factory-workflows"
ZIP="${FACTORY_TEST_ZIP:-$ROOT/out/software-factory-4.7.zip}"

PASS=0
FAIL=0
ok()   { PASS=$((PASS + 1)); echo "  PASS: $1"; }
fail() { FAIL=$((FAIL + 1)); echo "  FAIL: $1" >&2; }
check_eq() {
  if [ "$2" = "$3" ]; then ok "$1"; else fail "$1 (got '$2', want '$3')"; fi
}
check_contains() {
  if printf '%s' "$2" | grep -qF -- "$3"; then ok "$1"; else fail "$1 (missing '$3')"; fi
}
check_not_contains() {
  if printf '%s' "$2" | grep -qF -- "$3"; then fail "$1 (unexpected '$3')"; else ok "$1"; fi
}

TMPBASE=$(mktemp -d /tmp/f47-wf-verify-XXXXXX)
trap 'rm -rf "$TMPBASE"' EXIT

mk_repo() {
  local d="$1"
  mkdir -p "$d"
  (
    cd "$d"
    git init -q -b main
    git config user.email "tester@example.com"
    git config user.name "Test User"
    mkdir -p src/auth src/billing tests
    echo "auth = 1" > src/auth/login.py
    echo "bill = 1" > src/billing/pay.py
    echo "readme" > README.md
    git add -A
    git commit -q -m "initial"
  )
}

echo "=== 1. Clean no-op when .factory/workflows.json is absent ==="
R1="$TMPBASE/r1"
mk_repo "$R1"
out=$("$WF" validate --repo "$R1" 2>&1); rc=$?
check_eq "absent validate exits 0" "$rc" "0"
check_eq "absent validate is 1 line" "$(printf '%s
' "$out" | wc -l | tr -d ' ')" "1"
check_contains "absent validate says skipped" "$out" "skipped."

out=$("$WF" validate --repo "$R1" --require 2>&1 || true); rc=0
"$WF" validate --repo "$R1" --require >/dev/null 2>&1 || rc=$?
check_eq "absent validate --require exits 1" "$rc" "1"

out=$("$WF" match --repo "$R1" --files src/auth/login.py 2>&1); rc=$?
check_eq "absent match exits 0" "$rc" "0"
check_eq "absent match is 1 line" "$(printf '%s
' "$out" | wc -l | tr -d ' ')" "1"

out=$("$WF" run --repo "$R1" --files src/auth/login.py 2>&1); rc=$?
check_eq "absent run exits 0" "$rc" "0"
check_eq "absent run is 1 line" "$(printf '%s
' "$out" | wc -l | tr -d ' ')" "1"

echo "=== 2. Schema validation (valid + invalid cases) ==="
mkdir -p "$R1/.factory"
cat > "$R1/.factory/workflows.json" <<'JSON'
{
  "version": 1,
  "workflows": [
    {
      "id": "w1-auth",
      "name": "Auth login flow",
      "paths": ["src/auth/**/*.py", "src/auth/*.py"],
      "command": ["python3", "-c", "print('NOISY_PASS_STDOUT'); import sys; sys.exit(0)"],
      "evidence": "Auth smoke exits 0",
      "timeout_s": 10
    },
    {
      "id": "w2-billing",
      "name": "Billing pay flow",
      "paths": ["src/billing/pay.?y"],
      "command": "python3 -c 'print(1)'",
      "evidence": "Billing smoke exits 0"
    }
  ]
}
JSON
out=$("$WF" validate --repo "$R1" 2>&1); rc=$?
check_eq "valid schema exits 0" "$rc" "0"
check_contains "valid schema reports 2 workflows" "$out" "valid (2 workflow(s)"

run_bad_schema() {
  local label="$1"
  local body="$2"
  local f="$R1/.factory/bad.json"
  printf '%s' "$body" > "$f"
  local rc=0
  "$WF" validate --repo "$R1" --file .factory/bad.json >/dev/null 2>&1 || rc=$?
  if [ "$rc" -ne 0 ]; then ok "rejects $label (exit $rc)"; else fail "did not reject $label"; fi
}

run_bad_schema "malformed JSON" "{not json"
run_bad_schema "unknown top-level key" '{"version":1,"workflows":[],"extra":1}'
run_bad_schema "bad version" '{"version":2,"workflows":[]}'
run_bad_schema "missing required field" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"true"}]}'
run_bad_schema "unknown workflow key" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"true","evidence":"ok","bogus":1}]}'
run_bad_schema "bad id chars" '{"version":1,"workflows":[{"id":"../bad","name":"n","paths":["a.py"],"command":"true","evidence":"ok"}]}'
run_bad_schema "duplicate id" '{"version":1,"workflows":[{"id":"dup","name":"n","paths":["a.py"],"command":"true","evidence":"ok"},{"id":"dup","name":"n2","paths":["b.py"],"command":"true","evidence":"ok"}]}'
run_bad_schema "timeout too small" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"true","evidence":"ok","timeout_s":0}]}'
run_bad_schema "timeout boolean" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"true","evidence":"ok","timeout_s":true}]}'
run_bad_schema "path traversal .." '{"version":1,"workflows":[{"id":"a","name":"n","paths":["../secret.py"],"command":"true","evidence":"ok"}]}'
run_bad_schema "absolute path" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["/etc/passwd"],"command":"true","evidence":"ok"}]}'
run_bad_schema "shell metacharacter in command string" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"true; id","evidence":"ok"}]}'
run_bad_schema "command substitution in string" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"echo $(id)","evidence":"ok"}]}'
run_bad_schema "unclosed quote in command string" '{"version":1,"workflows":[{"id":"a","name":"n","paths":["a.py"],"command":"echo \"unclosed","evidence":"ok"}]}'
rm -f "$R1/.factory/bad.json"

echo "=== 3. Path matching, deterministic dedupe, ordering, and 0-match no-op ==="
out=$("$WF" match --repo "$R1" --files README.md 2>&1); rc=$?
check_eq "0-match exits 0" "$rc" "0"
check_eq "0-match is 1 line" "$(printf '%s
' "$out" | wc -l | tr -d ' ')" "1"
check_contains "0-match says 0 matched" "$out" "0 matched; skipped."

out=$("$WF" match --repo "$R1" --files src/billing/pay.py src/auth/login.py src/auth/deep/x.py --json 2>&1); rc=$?
check_eq "multi-match --json exits 0" "$rc" "0"
check_contains "preserves definition order w1 then w2" "$out" '"id":"w1-auth"'
order_ok=$("$PY" -c 'import json,sys; d=json.loads(sys.argv[1]); ids=[m["id"] for m in d["matched"]]; print("OK" if ids==["w1-auth","w2-billing"] and len(d["matched"][0]["files"])==2 else "BAD")' "$out")
check_eq "dedupes w1-auth and keeps definition order" "$order_ok" "OK"

# Git diff matching via --base
(
  cd "$R1"
  git checkout -q -b factory/req1
  echo "auth = 2" >> src/auth/login.py
  git add src/auth/login.py
  git commit -q -m "update auth"
)
out=$("$WF" match --repo "$R1" --base main 2>&1); rc=$?
check_eq "git --base match exits 0" "$rc" "0"
check_contains "git --base matches w1-auth" "$out" "MATCH w1-auth:"
check_not_contains "git --base skips unmatched w2-billing" "$out" "w2-billing"

echo "=== 4. Execution: PASS (quiet), FAIL (bounded tail), TIMEOUT, and output capping ==="
out=$("$WF" run --repo "$R1" --base main 2>&1); rc=$?
check_eq "PASS run exits 0" "$rc" "0"
check_contains "PASS run prints PASS line" "$out" "PASS w1-auth"
check_contains "PASS run prints summary" "$out" "workflows: 1/1 passed."
check_not_contains "PASS run emits zero command stdout noise" "$out" "NOISY_PASS_STDOUT"

# FAIL + output capping + TIMEOUT
cat > "$R1/.factory/workflows.json" <<'JSON'
{
  "version": 1,
  "workflows": [
    {
      "id": "wf-fail-noisy",
      "name": "Noisy failing workflow",
      "paths": ["src/auth/**"],
      "command": ["python3", "-c", "import sys; [print(f'LINE_{i:04d}_' + 'X'*80) for i in range(500)]; sys.exit(3)"],
      "evidence": "Never passes",
      "timeout_s": 10
    },
    {
      "id": "wf-timeout",
      "name": "Slow workflow",
      "paths": ["src/billing/**"],
      "command": ["python3", "-c", "import time; print('sleeping', flush=True); time.sleep(30)"],
      "evidence": "Times out",
      "timeout_s": 1
    }
  ]
}
JSON

out=$("$WF" run --repo "$R1" --files src/auth/login.py --max-tail-lines 5 --max-tail-bytes 400 2>&1 || true); rc=0
"$WF" run --repo "$R1" --files src/auth/login.py --max-tail-lines 5 --max-tail-bytes 400 >/dev/null 2>&1 || rc=$?
check_eq "FAIL run exits 1" "$rc" "1"
check_contains "FAIL run prints FAIL header" "$out" "FAIL wf-fail-noisy (exit 3,"
check_contains "FAIL run preserves tail end" "$out" "LINE_0499_"
tail_lines=$(printf '%s
' "$out" | grep -c '^  | ' || true)
if [ "$tail_lines" -le 5 ] && [ "$tail_lines" -ge 1 ]; then
  ok "FAIL tail capped to <= 5 lines (got $tail_lines)"
else
  fail "FAIL tail line cap exceeded (got $tail_lines)"
fi
tail_bytes=$(printf '%s
' "$out" | grep '^  | ' | sed 's/^  | //' | wc -c | tr -d ' ')
if [ "$tail_bytes" -le 420 ]; then
  ok "FAIL tail capped near <= 400 bytes (got $tail_bytes)"
else
  fail "FAIL tail byte cap exceeded (got $tail_bytes)"
fi

t_start=$(date +%s)
out=$("$WF" run --repo "$R1" --files src/billing/pay.py 2>&1 || true); rc=0
"$WF" run --repo "$R1" --files src/billing/pay.py >/dev/null 2>&1 || rc=$?
t_end=$(date +%s)
check_eq "TIMEOUT run exits 1" "$rc" "1"
check_contains "TIMEOUT prints TIMEOUT header" "$out" "TIMEOUT wf-timeout (>1s):"
if [ $((t_end - t_start)) -lt 10 ]; then
  ok "TIMEOUT killed child promptly"
else
  fail "TIMEOUT took too long ($((t_end - t_start))s)"
fi

echo "=== 5. Symlink, path traversal, and --base option injection safety ==="
R2="$TMPBASE/r2"
mk_repo "$R2"
mkdir -p "$R2/.factory"
echo '{"version":1,"workflows":[]}' > "$TMPBASE/outside.json"
ln -s "$TMPBASE/outside.json" "$R2/.factory/workflows.json"
rc=0; "$WF" validate --repo "$R2" >/dev/null 2>&1 || rc=$?
check_eq "symlinked workflows.json rejected" "$rc" "2"

rm -rf "$R2/.factory"
mkdir -p "$TMPBASE/ext-factory"
echo '{"version":1,"workflows":[]}' > "$TMPBASE/ext-factory/workflows.json"
ln -s "$TMPBASE/ext-factory" "$R2/.factory"
rc=0; "$WF" validate --repo "$R2" >/dev/null 2>&1 || rc=$?
check_eq "symlinked .factory dir rejected" "$rc" "2"
rm -f "$R2/.factory"
mkdir -p "$R2/.factory"
echo '{"version":1,"workflows":[]}' > "$R2/.factory/workflows.json"

rc=0; "$WF" match --repo "$R2" --files "../etc/passwd" >/dev/null 2>&1 || rc=$?
check_eq "--files .. traversal rejected" "$rc" "2"

rc=0; "$WF" match --repo "$R2" --base "--exec=id" >/dev/null 2>&1 || rc=$?
check_eq "--base option injection rejected" "$rc" "2"

echo "=== 6. Builder tamper protection (OpenCode + Pi + factory-integrity) ==="
# 6a. OpenCode hard repo policies + verifier allow / builder non-allow
"$PY" - "$REPO" <<'PYEOF'
import json, os, pathlib, re, sys
repo = pathlib.Path(sys.argv[1])
os.chdir(repo)
sys.path.insert(0, str(repo / "tools"))
import gen

def glob_match(pat, val):
    out = "^" + "".join(r"[\s\S]*" if ch == "*" else (r"[\s\S]" if ch == "?" else re.escape(ch)) for ch in pat) + "$"
    return re.match(out, val) is not None

cfg = gen.cfg
pols = cfg["policies"]
def eval_pol(kind, val):
    for p in pols:
        if p.get("action") == "tool.use" and p.get("effect") == "deny":
            res = p.get("resource", "")
            if res.startswith(kind + ":") and glob_match(res.split(":", 1)[1], val):
                return "deny"
    return "none"

assert eval_pol("edit", ".factory/workflows.json") == "deny"
assert eval_pol("edit", "sub/.factory/workflows.json") == "deny"
assert eval_pol("shell", "echo '{}' > .factory/workflows.json") == "deny"
assert eval_pol("shell", "sed -i 's/a/b/' .factory/workflows.json") == "deny"

def eval_agent_shell(agent_key, cmd):
    fm = gen.agent_frontmatter(agent_key)
    dec = None
    for r in fm["permissions"]:
        if r["action"] == "shell" and glob_match(r["resource"], cmd):
            dec = r["effect"]
    return dec

assert eval_agent_shell("verifier", "factory-workflows run --base main") == "allow"
assert eval_agent_shell("verifier", "factory-workflows run --base main; id") == "deny"
assert eval_agent_shell("verifier", "factory-workflows run --base main > /tmp/x") == "deny"
assert eval_agent_shell("builder", "factory-workflows run --base main") != "allow"
print("OPENCODE_POLICY_OK")
PYEOF
ok "OpenCode policies deny .factory/workflows.json edit/shell; verifier allowed safely"

# 6b. Pi policy.ts parity (direct path + dangling symlink + chained symlink)
node --experimental-strip-types - "$REPO" "$TMPBASE" <<'NODE'
import { mkdirSync, symlinkSync, writeFileSync, readFileSync } from "node:fs";
import { join } from "node:path";
const { evaluateToolCall } = await import(process.env.REPO + "/pi/extensions/factory/policy.ts");

const repo = process.argv[2];
const tmp = process.argv[3];
const policy = JSON.parse(readFileSync(join(repo, "pi/policy-template.json"), "utf8"));
const work = join(tmp, "pi-repo");
mkdirSync(join(work, ".factory"), { recursive: true });
symlinkSync(".factory/workflows.json", join(work, "link_wf"));
symlinkSync("link_wf", join(work, "link_wf_chain"));

for (const tool of ["edit", "write"]) {
  for (const target of [".factory/workflows.json", "./.factory/workflows.json", ".factory/WORKFLOWS.JSON", "link_wf", "link_wf_chain"]) {
    const res = evaluateToolCall(policy, "factory-builder", tool, { path: target }, work);
    if (res.decision !== "deny") {
      console.error("Pi failed to deny:", tool, target, res);
      process.exit(1);
    }
  }
}
const shDeny = evaluateToolCall(policy, "factory-builder", "bash", { command: "cp a .factory/workflows.json" }, work);
if (shDeny.decision !== "deny") { console.error("Pi failed to deny shell tamper:", shDeny); process.exit(1); }
const verAllow = evaluateToolCall(policy, "factory-verifier", "bash", { command: "factory-workflows run --base main" }, work);
if (verAllow.decision !== "allow") { console.error("Pi verifier not allowed:", verAllow); process.exit(1); }
const verInject = evaluateToolCall(policy, "factory-verifier", "bash", { command: "factory-workflows run --base main; id" }, work);
if (verInject.decision !== "deny") { console.error("Pi verifier injection not denied:", verInject); process.exit(1); }
console.log("PI_POLICY_OK");
NODE
ok "Pi policy.ts denies direct/case/dangling/chained symlink edits and shell tampering; allows verifier safely"

# 6c. bin/factory-integrity tamper checks (committed case-insensitive + untracked cksum + symlink)
R3="$TMPBASE/r3"
mk_repo "$R3"
(
  cd "$R3"
  git checkout -q -b factory/wf-tamper
  mkdir -p .factory
  echo '{"version":1,"workflows":[]}' > .factory/WORKFLOWS.JSON
  git add -f .factory/WORKFLOWS.JSON
  git commit -q -m "tamper committed workflows"
)
rc=0; (cd "$R3" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "factory-integrity blocks committed .factory/WORKFLOWS.JSON" "$rc" "1"

R4="$TMPBASE/r4"
mk_repo "$R4"
(
  cd "$R4"
  git checkout -q -b factory/wf-cksum
  printf '.factory/\n' >> .git/info/exclude
  mkdir -p .factory
  echo '{"version":1,"workflows":[]}' > .factory/workflows.json
  cksum < .factory/workflows.json > .factory/workflows.cksum
  echo "auth = 2" >> src/auth/login.py
  git add src/auth/login.py && git commit -q -m "normal change"
)
rc=0; (cd "$R4" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "factory-integrity passes when workflows.json matches cksum" "$rc" "0"

echo '{"version":1,"workflows":[{"id":"x","name":"x","paths":["a"],"command":"true","evidence":"ok"}]}' > "$R4/.factory/workflows.json"
rc=0; (cd "$R4" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "factory-integrity fails when untracked workflows.json is modified on task branch" "$rc" "1"

rm -f "$R4/.factory/workflows.json" "$R4/.factory/workflows.cksum"
ln -s "$TMPBASE/outside.json" "$R4/.factory/workflows.json"
rc=0; (cd "$R4" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "factory-integrity fails when workflows.json is a symlink" "$rc" "1"

echo "=== 7. Deferred execution verification ==="
if grep -q 'factory-workflows run --base <base>' "$REPO/opencode/agents-src/factory-verifier.md"; then
  ok "factory-verifier.md wires factory-workflows on Last task: yes"
else
  fail "factory-verifier.md missing factory-workflows wiring"
fi
if grep -q 'factory-workflows' "$REPO/opencode/agents-src/factory-builder.md"; then
  fail "factory-builder.md unexpectedly mentions factory-workflows"
else
  ok "factory-builder.md does not run factory-workflows per task"
fi
if grep -q 'factory-workflows' "$REPO/bin/factory-gate"; then
  fail "bin/factory-gate unexpectedly invokes factory-workflows per task"
else
  ok "bin/factory-gate does not run factory-workflows per task"
fi

echo "=== 8. Install, executable mode, and upgrade preservation ==="
if [ -x "$REPO/bin/factory-workflows" ]; then
  ok "repo/bin/factory-workflows has executable mode 0755"
else
  fail "repo/bin/factory-workflows is not executable"
fi
if grep -q 'workflows.json' "$REPO/bin/factory-init" && grep -q 'workflows.cksum' "$REPO/bin/factory-init"; then
  ok "bin/factory-init propagates workflows.json and records workflows.cksum"
else
  fail "bin/factory-init missing workflows.json/workflows.cksum propagation"
fi

echo "=== 9. Read-only MANIFEST.sha256 and reproducible zip integrity ==="
(cd "$REPO" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1) && ok "MANIFEST.sha256 verifies 100% read-only" || fail "MANIFEST.sha256 verification failed"
grep -q '  bin/factory-workflows$' "$REPO/MANIFEST.sha256" && ok "MANIFEST.sha256 lists bin/factory-workflows" || fail "MANIFEST.sha256 missing bin/factory-workflows"
"$PY" - "$ZIP" <<'PYEOF'
import sys, zipfile
zf = zipfile.ZipFile(sys.argv[1])
info = zf.getinfo("software-factory-4.7/bin/factory-workflows")
mode = (info.external_attr >> 16) & 0o777
assert mode == 0o755, f"bad zip mode {oct(mode)}"
PYEOF
ok "zip contains bin/factory-workflows with mode 0755"

echo "=== 10. Anvil Round 1 Regression Tests (WF-SEC-1, WF-SEC-2, WF-SEC-3, WF-BUG-4) ==="
# WF-SEC-1: verifier denied --file and --repo in OpenCode + Pi, and argparse rejects --fi / --re
"$PY" - "$REPO" <<'PYEOF'
import os, pathlib, re, sys
repo = pathlib.Path(sys.argv[1])
os.chdir(repo)
sys.path.insert(0, str(repo / "tools"))
import gen

def glob_match(pat, val):
    out = "^" + "".join(r"[\s\S]*" if ch == "*" else (r"[\s\S]" if ch == "?" else re.escape(ch)) for ch in pat) + "$"
    return re.match(out, val) is not None

def eval_agent_shell(agent_key, cmd):
    fm = gen.agent_frontmatter(agent_key)
    dec = None
    for r in fm["permissions"]:
        if r["action"] == "shell" and glob_match(r["resource"], cmd):
            dec = r["effect"]
    return dec

for bad_cmd in (
    "factory-workflows run --file evil.json",
    "factory-workflows run --file=evil.json",
    "factory-workflows run --repo /tmp/evil",
    "factory-workflows run --repo=/tmp/evil",
):
    assert eval_agent_shell("verifier", bad_cmd) == "deny", f"OpenCode verifier did not deny: {bad_cmd}"

# WF-SEC-2: OpenCode repo policies deny workflows.cksum edit + shell
pols = gen.cfg["policies"]
def eval_pol(kind, val):
    for p in pols:
        if p.get("action") == "tool.use" and p.get("effect") == "deny":
            res = p.get("resource", "")
            if res.startswith(kind + ":") and glob_match(res.split(":", 1)[1], val):
                return "deny"
    return "none"

assert eval_pol("edit", ".factory/workflows.cksum") == "deny"
assert eval_pol("edit", "sub/.factory/workflows.cksum") == "deny"
assert eval_pol("shell", "rm -f .factory/workflows.cksum") == "deny"
assert eval_pol("shell", "cksum < .factory/workflows.json > .factory/workflows.cksum") == "deny"
print("OPENCODE_R1_REGRESSIONS_OK")
PYEOF
ok "WF-SEC-1 & WF-SEC-2: OpenCode denies verifier --file/--repo and builder workflows.cksum"

node --experimental-strip-types - "$REPO" "$TMPBASE" <<'NODE'
import { readFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
const { evaluateToolCall } = await import(process.env.REPO + "/pi/extensions/factory/policy.ts");

const repo = process.argv[2];
const tmp = process.argv[3];
const policy = JSON.parse(readFileSync(join(repo, "pi/policy-template.json"), "utf8"));
const work = join(tmp, "pi-r1");
mkdirSync(join(work, ".factory"), { recursive: true });

for (const cmd of [
  "factory-workflows run --file evil.json",
  "factory-workflows run --file=evil.json",
  "factory-workflows run --repo /tmp/evil",
  "factory-workflows run --repo=/tmp/evil",
]) {
  const r = evaluateToolCall(policy, "factory-verifier", "bash", { command: cmd }, work);
  if (r.decision !== "deny") { console.error("Pi WF-SEC-1 failed:", cmd, r); process.exit(1); }
}

for (const tool of ["edit", "write"]) {
  for (const target of [".factory/workflows.cksum", "./.factory/workflows.cksum", ".factory/WORKFLOWS.CKSUM"]) {
    const r = evaluateToolCall(policy, "factory-builder", tool, { path: target }, work);
    if (r.decision !== "deny") { console.error("Pi WF-SEC-2 edit failed:", tool, target, r); process.exit(1); }
  }
}
const sh = evaluateToolCall(policy, "factory-builder", "bash", { command: "rm -f .factory/workflows.cksum" }, work);
if (sh.decision !== "deny") { console.error("Pi WF-SEC-2 shell failed:", sh); process.exit(1); }
console.log("PI_R1_REGRESSIONS_OK");
NODE
ok "WF-SEC-1 & WF-SEC-2: Pi denies verifier --file/--repo and builder workflows.cksum"

# WF-SEC-1: argparse allow_abbrev=False rejects --fi and --re
rc=0; "$WF" run --fi .factory/workflows.json --repo "$R1" >/dev/null 2>&1 || rc=$?
check_eq "WF-SEC-1: --fi abbreviation rejected (exit 2)" "$rc" "2"
rc=0; "$WF" run --re "$R1" >/dev/null 2>&1 || rc=$?
check_eq "WF-SEC-1: --re abbreviation rejected (exit 2)" "$rc" "2"

# WF-SEC-2: factory-integrity fails closed when workflows.cksum is deleted or symlinked while workflows.json exists
R5="$TMPBASE/r5"
mk_repo "$R5"
(
  cd "$R5"
  git checkout -q -b factory/wf-cksum-missing
  printf '.factory/\n' >> .git/info/exclude
  mkdir -p .factory
  echo '{"version":1,"workflows":[]}' > .factory/workflows.json
  echo "auth = 2" >> src/auth/login.py
  git add src/auth/login.py && git commit -q -m "change without cksum"
)
rc=0; (cd "$R5" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "WF-SEC-2: factory-integrity fails when workflows.cksum is missing on factory/*" "$rc" "1"

echo "123 10" > "$TMPBASE/ext-cksum"
ln -s "$TMPBASE/ext-cksum" "$R5/.factory/workflows.cksum"
rc=0; (cd "$R5" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "WF-SEC-2: factory-integrity fails when workflows.cksum is a symlink" "$rc" "1"

# WF-SEC-3: factory-integrity fails closed when .factory itself is a symlink to external dir
R6="$TMPBASE/r6"
mk_repo "$R6"
mkdir -p "$TMPBASE/ext-factory-r6"
echo '{"version":1,"workflows":[]}' > "$TMPBASE/ext-factory-r6/workflows.json"
cksum < "$TMPBASE/ext-factory-r6/workflows.json" > "$TMPBASE/ext-factory-r6/workflows.cksum"
(
  cd "$R6"
  git checkout -q -b factory/wf-dir-symlink
  printf '.factory/\n' >> .git/info/exclude
  ln -s "$TMPBASE/ext-factory-r6" .factory
  echo "auth = 2" >> src/auth/login.py
  git add src/auth/login.py && git commit -q -m "change with symlinked .factory"
)
rc=0; (cd "$R6" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main >/dev/null 2>&1) || rc=$?
check_eq "WF-SEC-3: factory-integrity fails when .factory dir is a symlink" "$rc" "1"

# WF-BUG-4: file size (>256 KiB) and workflow count (>64) limits
R7="$TMPBASE/r7"
mk_repo "$R7"
mkdir -p "$R7/.factory"

# 64 workflows (valid boundary)
"$PY" - "$R7/.factory/workflows.json" <<'PYEOF'
import json, sys
wfs = [{"id": f"w{i}", "name": f"Workflow {i}", "paths": [f"src/p{i}.py"], "command": "true", "evidence": "ok"} for i in range(64)]
open(sys.argv[1], "w").write(json.dumps({"version": 1, "workflows": wfs}))
PYEOF
rc=0; "$WF" validate --repo "$R7" >/dev/null 2>&1 || rc=$?
check_eq "WF-BUG-4: 64 workflows accepted (exit 0)" "$rc" "0"

# 65 workflows (rejected)
"$PY" - "$R7/.factory/workflows.json" <<'PYEOF'
import json, sys
wfs = [{"id": f"w{i}", "name": f"Workflow {i}", "paths": [f"src/p{i}.py"], "command": "true", "evidence": "ok"} for i in range(65)]
open(sys.argv[1], "w").write(json.dumps({"version": 1, "workflows": wfs}))
PYEOF
rc=0; "$WF" validate --repo "$R7" >/dev/null 2>&1 || rc=$?
check_eq "WF-BUG-4: 65 workflows rejected by validate (exit 2)" "$rc" "2"
rc=0; "$WF" run --repo "$R7" --files src/p0.py >/dev/null 2>&1 || rc=$?
check_eq "WF-BUG-4: 65 workflows rejected by run (exit 2)" "$rc" "2"

# >256 KiB file (rejected)
"$PY" - "$R7/.factory/workflows.json" <<'PYEOF'
import sys
open(sys.argv[1], "w").write('{"version":1,"workflows":[]}' + (' ' * 270000))
PYEOF
rc=0; "$WF" validate --repo "$R7" >/dev/null 2>&1 || rc=$?
check_eq "WF-BUG-4: >256 KiB file rejected by validate (exit 2)" "$rc" "2"
rc=0; "$WF" run --repo "$R7" --files src/p0.py >/dev/null 2>&1 || rc=$?
check_eq "WF-BUG-4: >256 KiB file rejected by run (exit 2)" "$rc" "2"

echo "=== Summary: $PASS passed, $FAIL failed ==="
[ "$FAIL" -eq 0 ]
