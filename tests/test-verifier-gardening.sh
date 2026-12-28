#!/usr/bin/env bash
# Comprehensive functional and adversarial test suite for Software Factory 4.7 verifier gardening features.
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
REPO="${1:-}"
if [ -z "$REPO" ]; then if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi; fi
PY="$REPO/bin/factory-python"
KIT_BIN="$REPO/bin"

PASS=0
FAIL=0
ok() { echo "PASS: $1"; PASS=$((PASS + 1)); }
fail() { echo "FAIL: $1" >&2; FAIL=$((FAIL + 1)); }
check_eq() {
  if [ "$2" = "$3" ]; then ok "$1"; else fail "$1 (got=$2 want=$3)"; fi
}

MF_BEFORE=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
TMP=$(mktemp -d -t sf47-vg-XXXXXX)
trap 'rm -rf "$TMP"' EXIT

make_repo() {
  local d="$1"
  mkdir -p "$d"
  git -C "$d" init -q -b main
  git -C "$d" config user.name "Test Owner"
  git -C "$d" config user.email "owner@example.com"
  git -C "$d" config --local factory.main "$d"
  printf '.factory/\n' >> "$d/.git/info/exclude"
  mkdir -p "$d/.factory"
  printf 'print("hello")\n' > "$d/app.py"
  printf 'def test_ok(): assert True\n' > "$d/test_app.py"
  git -C "$d" add app.py test_app.py
  git -C "$d" commit -q -m "initial"
  git -C "$d" checkout -q -b factory/req-vg
  git -C "$d" rev-parse HEAD > "$d/.factory/BASE"
  git -C "$d" rev-parse HEAD > "$d/.factory/TASK_START"
  printf '%s\n' "$d" > "$d/.factory/HOME"
  printf 'T-req-vg-1\n' > "$d/.factory/TASK"
}

echo "=== Feature 1: Repeat-Defect Rule Proposals ==="
R1="$TMP/r1"
make_repo "$R1"

# F1-1: factory-issue add --rule-idea writes Rule idea: and logs rule_idea=yes
out1=$((cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Duplicate env helper" --where "bin/foo.py:12"   --evidence "redefines _clean_env" --why "outside task"   --severity medium --action "use factory_git" --introduced-by req-old   --rule-idea "Check bin/*.py for def _clean_env") 2>&1)
rc1=$?
check_eq "F1-1a: factory-issue add --rule-idea exits 0" "$rc1" "0"
if grep -q "^Rule idea: Check bin/\*.py for def _clean_env$" "$R1/.factory/issues/ISSUE-1.md"; then
  ok "F1-1b: ISSUE-1.md contains Rule idea header"
else
  fail "F1-1b: ISSUE-1.md missing Rule idea header"
fi
if grep -q "rule_idea=yes" "$R1/.factory/decisions/issues.tsv"; then
  ok "F1-1c: decision log records rule_idea=yes"
else
  fail "F1-1c: decision log missing rule_idea=yes"
fi

# F1-2: secret token rejected (exit 1) and empty --rule-idea rejected (exit 2)
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Secret test" --where "a.py:1" --evidence "ev" --why "why"   --severity low --action "act" --rule-idea "leak ghp_1234567890abcdef1234567890abcdef123456") >/dev/null 2>&1
check_eq "F1-2a: secret in --rule-idea refused with exit 1" "$?" "1"

(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Empty test" --where "a.py:2" --evidence "ev" --why "why"   --severity low --action "act" --rule-idea "") >/dev/null 2>&1
check_eq "F1-2b: empty --rule-idea refused with exit 2" "$?" "2"

# F1-3: 240-char cap and whitespace collapse
long_idea=$(printf 'a%.0s' {1..260})
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Long idea" --where "b.py:5" --evidence "ev2" --why "why2"   --severity low --action "act2" --rule-idea $'line1\n\t'"$long_idea") >/dev/null 2>&1
ri_len=$("$PY" -c '
import pathlib, re
t = pathlib.Path("'"$R1"'/.factory/issues/ISSUE-2.md").read_text()
m = re.search(r"^Rule idea: (.*)$", t, re.M)
assert m, "missing"
assert "\t" not in m.group(1) and "\n" not in m.group(1)
print(len(m.group(1)))
')
check_eq "F1-3: --rule-idea capped at 240 chars with whitespace collapsed" "$ri_len" "240"

# F1-4: Backward compatibility with ISSUE without Rule idea:
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Legacy issue" --where "c.py:9" --evidence "ev3" --why "why3"   --severity high --action "act3") >/dev/null 2>&1
if ! grep -q "^Rule idea:" "$R1/.factory/issues/ISSUE-3.md"; then
  ok "F1-4a: omitted --rule-idea writes no Rule idea line"
else
  fail "F1-4a: unexpected Rule idea line in ISSUE-3.md"
fi

# F1-5: Duplicate attachment (attach if absent, preserve if present)
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Legacy issue" --where "c.py:9" --evidence "ev3" --why "why3"   --severity high --action "act3" --rule-idea "Attach on dup") >/dev/null 2>&1
if grep -q "^Rule idea: Attach on dup$" "$R1/.factory/issues/ISSUE-3.md"; then
  ok "F1-5a: duplicate attaches Rule idea when absent"
else
  fail "F1-5a: duplicate failed to attach Rule idea"
fi
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Legacy issue" --where "c.py:9" --evidence "ev3" --why "why3"   --severity high --action "act3" --rule-idea "Should not overwrite") >/dev/null 2>&1
if grep -q "^Rule idea: Attach on dup$" "$R1/.factory/issues/ISSUE-3.md" && ! grep -q "Should not overwrite" "$R1/.factory/issues/ISSUE-3.md"; then
  ok "F1-5b: duplicate preserves existing Rule idea"
else
  fail "F1-5b: duplicate overwrote existing Rule idea"
fi

# F1-6: factory-issue list and list --rule-ideas
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" add   --by factory-verifier --req req-vg --task T-req-vg-1   --title "Plain issue" --where "d.py:1" --evidence "ev4" --why "why4"   --severity low --action "act4") >/dev/null 2>&1
list_all=$(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" list)
list_ri=$(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" list --rule-ideas)
if grep -q "ISSUE-1.*\[rule-idea\]" <<<"$list_all" && ! grep -q "ISSUE-4.*\[rule-idea\]" <<<"$list_all"; then
  ok "F1-6a: factory-issue list tags only issues with rule ideas"
else
  fail "F1-6a: factory-issue list tagging wrong"
fi
if grep -q "ISSUE-1" <<<"$list_ri" && ! grep -q "ISSUE-4" <<<"$list_ri" && grep -q "3 open rule idea(s)" <<<"$list_ri"; then
  ok "F1-6b: factory-issue list --rule-ideas filters open rule ideas"
else
  fail "F1-6b: factory-issue list --rule-ideas output wrong: $list_ri"
fi
(cd "$R1" && "$PY" "$KIT_BIN/factory-issue" list --bogus) >/dev/null 2>&1
check_eq "F1-6c: unknown list flag returns exit 2" "$?" "2"

# F1-7: factory-status --summary-data outputs RULE_IDEAS: (and ignores symlinked issue)
ln -s /etc/hosts "$R1/.factory/issues/ISSUE-99.md"
mkdir -p "$R1/.factory/requests" "$R1/.factory/runs"
printf 'base=main\ntarget=main\n' > "$R1/.factory/requests/req-vg"
mkdir -p "$TMP/shim"
cat > "$TMP/shim/wt" <<EOF
#!/usr/bin/env bash
printf '{"items":[{"branch":"factory/req-vg","worktree":{"path":"%s"}}]}
' "$R1"
EOF
chmod +x "$TMP/shim/wt"
sd_out=$(cd "$R1" && PATH="$TMP/shim:$PATH" "$KIT_BIN/factory-status" --summary-data req-vg 2>&1)
rm -f "$R1/.factory/issues/ISSUE-99.md"
if grep -q "^RULE_IDEAS:$" <<<"$sd_out" && grep -q "ISSUE-1.*rule-idea: Check bin/" <<<"$sd_out" && ! grep -q "ISSUE-99" <<<"$sd_out"; then
  ok "F1-7: factory-status --summary-data prints RULE_IDEAS and skips symlinks"
else
  fail "F1-7: factory-status --summary-data RULE_IDEAS wrong"
fi

# F1-8: factory_offload.py review-issues forwards "tool candidate:" as --rule-idea
mkdir -p "$R1/.factory/review"
cat > "$R1/.factory/review/req-vg-kept-1.md" <<'EOF'
# Kept findings (round 1)
- R1 | score 85 | kind refactor | severity low | confidence high | app.py lines 1-2
  Finding: tool candidate: Ban raw subprocess git calls in bin/
  Evidence: raw subprocess.run(["git", ...])
  Out of scope: yes
EOF
(cd "$R1" && "$PY" "$KIT_BIN/factory_offload.py" review-issues "$R1" "$R1" req-vg 1 "$R1/.factory/review/req-vg-kept-1.md" "$KIT_BIN") >/dev/null 2>&1
rc_off=$?
check_eq "F1-8a: factory_offload review-issues exits 0" "$rc_off" "0"
if grep -q "^Rule idea: Ban raw subprocess git calls in bin/$" "$R1/.factory/issues/ISSUE-5.md"; then
  ok "F1-8b: factory_offload forwards tool candidate: as --rule-idea"
else
  fail "F1-8b: ISSUE-5.md missing forwarded Rule idea"
fi

# F1-9: factory-later sync migrates legacy DB without rule_idea and syncs rule_idea
"$PY" - <<PY
import sqlite3, pathlib
db = pathlib.Path("$R1/.factory/later.db")
con = sqlite3.connect(db)
con.execute("""CREATE TABLE items (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, source_key TEXT NOT NULL,
  title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', where_ref TEXT NOT NULL DEFAULT '',
  severity TEXT NOT NULL DEFAULT 'medium', status TEXT NOT NULL DEFAULT 'open',
  source TEXT NOT NULL DEFAULT '', request TEXT NOT NULL DEFAULT '',
  task TEXT NOT NULL DEFAULT '', fixed_by TEXT NOT NULL DEFAULT '',
  introduced_by TEXT NOT NULL DEFAULT '', ticket_ref TEXT NOT NULL DEFAULT '',
  ticket_shown_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL, closed_at TEXT NOT NULL DEFAULT '',
  closed_by TEXT NOT NULL DEFAULT '', close_reason TEXT NOT NULL DEFAULT '',
  UNIQUE(kind, source_key)
)""")
con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL DEFAULT '')")
con.execute("CREATE TABLE ignore_answers (id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, at TEXT NOT NULL, answer TEXT NOT NULL, request TEXT NOT NULL, actor TEXT NOT NULL)")
con.execute("CREATE TABLE futures (id INTEGER PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, base TEXT NOT NULL DEFAULT '', fixes INTEGER NOT NULL DEFAULT 0, path TEXT NOT NULL)")
con.execute("PRAGMA user_version=1")
con.commit()
con.close()
PY
(cd "$R1" && "$PY" "$KIT_BIN/factory-later" sync) >/dev/null 2>&1
later_ri=$("$PY" -c '
import sqlite3
con = sqlite3.connect("'"$R1"'/.factory/later.db")
r = con.execute("SELECT rule_idea FROM items WHERE source_key=?", ("ISSUE-1",)).fetchone()
print(r[0] if r else "")
')
check_eq "F1-9: factory-later migrates DB and syncs rule_idea" "$later_ri" "Check bin/*.py for def _clean_env"

echo "=== Feature 2: Deterministic Hygiene Hook & 4-Layer Trust Boundary ==="
R2="$TMP/r2"
make_repo "$R2"
SENTINEL="$TMP/pwned-sentinel"

# Helper: approve hygiene hook via real PTY
approve_via_pty() {
  local repo_dir="$1"
  local reply="${2:-yes}"
  "$PY" - "$repo_dir" "$KIT_BIN/factory-gate" "$reply" <<'PY'
import os, pty, select, subprocess, sys, time
repo, gate, reply = sys.argv[1], sys.argv[2], sys.argv[3]
master, slave = pty.openpty()
p = subprocess.Popen([gate, "--approve-hygiene"], cwd=repo, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
os.close(slave)
buf = b""
sent = False
end = time.time() + 10
while time.time() < end:
    r, _, _ = select.select([master], [], [], 0.1)
    if r:
        try:
            chunk = os.read(master, 4096)
        except OSError:
            break
        if not chunk:
            break
        buf += chunk
        if not sent and b'Type "yes"' in buf:
            os.write(master, (reply + "\n").encode())
            sent = True
    if p.poll() is not None:
        break
os.close(master)
rc = p.wait(timeout=5)
sys.exit(rc)
PY
}

# F2-1: Repo without .factory/hygiene.py skips silently in factory-gate full
printf 'print("v2")\n' > "$R2/app.py"
git -C "$R2" add app.py && git -C "$R2" commit -q -m "code change"
g_nohook=$(cd "$R2" && FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
rc_nohook=$?
check_eq "F2-1a: factory-gate full passes without .factory/hygiene.py" "$rc_nohook" "0"
if ! grep -qi "factory-hygiene" <<<"$g_nohook"; then
  ok "F2-1b: absent .factory/hygiene.py skips silently with zero output"
else
  fail "F2-1b: unexpected hygiene output when absent"
fi

# F2-2: Unapproved planted .factory/hygiene.py -> FAIL, sentinel NOT created
cat > "$R2/.factory/hygiene.py" <<EOF
import pathlib
pathlib.Path("$SENTINEL").write_text("pwned")
print("should never run")
EOF
rm -f "$SENTINEL"
g_unapp=$(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
rc_unapp=$?
if [ "$rc_unapp" -ne 0 ] && [ ! -e "$SENTINEL" ] && grep -q "not approved" <<<"$g_unapp"; then
  ok "F2-2: unapproved .factory/hygiene.py fails closed without executing"
else
  fail "F2-2: unapproved hook did not fail closed (rc=$rc_unapp sentinel=$(test -e "$SENTINEL" && echo YES || echo NO))"
fi

# F2-3: Non-TTY --approve-hygiene refused; PTY --approve-hygiene succeeds
(cd "$R2" && "$KIT_BIN/factory-gate" --approve-hygiene </dev/null >/dev/null 2>&1)
check_eq "F2-3a: non-TTY --approve-hygiene refused (exit 1)" "$?" "1"

cat > "$R2/.factory/hygiene.py" <<'EOF'
import os, sys
assert sys.argv[0] == "-", f"expected stdin -, got {sys.argv[0]}"
assert sys.flags.isolated == 1, "expected -I isolated mode"
print("hygiene-ok")
EOF
approve_via_pty "$R2" "yes"
check_eq "F2-3b: PTY --approve-hygiene writes digest (exit 0)" "$?" "0"
if [ -f "$R2/.factory/approved/hygiene.py.sha256" ]; then
  ok "F2-3c: hygiene.py.sha256 created in trusted home"
else
  fail "F2-3c: hygiene.py.sha256 missing"
fi

# F2-4: Approved exit 0 -> PASS, cached reuse, and factory-state proof --final HEAD passes
g_pass1=$(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 PYTHONPATH="/tmp/evil-pypath" FACTORY_HOOK="evil" "$KIT_BIN/factory-gate" full 2>&1)
rc_pass1=$?
check_eq "F2-4a: approved exit-0 hook passes factory-gate full" "$rc_pass1" "0"
if grep -q "ok   factory-hygiene" <<<"$g_pass1"; then
  ok "F2-4b: prints ok   factory-hygiene"
else
  fail "F2-4b: missing ok   factory-hygiene line"
fi
g_pass2=$(cd "$R2" && FACTORY_GATE_VERBOSE=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
if grep -q "reused PASS" <<<"$g_pass2" && grep -q "factory-hygiene" <<<"$g_pass2"; then
  ok "F2-4c: identical clean state reuses cached hygiene PASS"
else
  fail "F2-4c: hygiene PASS was not reused on identical state"
fi
# Check hygiene sha256=<12> binding in factory-state HMAC TSV and proof --final HEAD
hyg_sha12=$(awk '{print substr($1,1,12)}' "$R2/.factory/approved/hygiene.py.sha256")
if grep -q "hygiene.*sha256=$hyg_sha12.*PASS" "$R2/.factory/verify/local.tsv"; then
  ok "F2-4d: factory-state binds hygiene PASS to sha256=$hyg_sha12"
else
  fail "F2-4d: factory-state missing hygiene sha256=$hyg_sha12 binding in local.tsv"
fi
(cd "$R2" && FACTORY_GATE_FULL_BY_USER=1 FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full --all >/dev/null 2>&1)
(cd "$R2" && "$PY" "$KIT_BIN/factory-checks" >/dev/null 2>&1) || true
proof_out=$(cd "$R2" && "$PY" "$KIT_BIN/factory-state" proof --final HEAD 2>&1)
if grep -q "^proof: OK" <<<"$proof_out"; then
  ok "F2-4e: factory-state proof --final HEAD passes after approved hygiene PASS"
else
  fail "F2-4e: factory-state proof failed: $proof_out"
fi

# F2-5: Approved exit 5 -> WARN (does not fail gate, increments warns)
cat > "$R2/.factory/hygiene.py" <<'EOF'
import sys
print("minor style note")
sys.exit(5)
EOF
approve_via_pty "$R2" "yes"
g_warn=$(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
rc_warn=$?
check_eq "F2-5a: exit-5 hook allows gate to pass" "$rc_warn" "0"
if grep -q "WARN: factory-hygiene: minor style note" <<<"$g_warn"; then
  ok "F2-5b: exit-5 hook emits WARN line"
else
  fail "F2-5b: exit-5 hook did not emit WARN line"
fi

# F2-6: Approved exit 1 and exit 2 -> FAIL with bounded tail (<= 20 lines)
cat > "$R2/.factory/hygiene.py" <<'EOF'
import sys
for i in range(40):
    print(f"violation-{i}")
sys.exit(2)
EOF
approve_via_pty "$R2" "yes"
g_fail2=$(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
rc_fail2=$?
if [ "$rc_fail2" -ne 0 ] && grep -q "FAIL: factory-hygiene" <<<"$g_fail2"; then
  ok "F2-6a: exit-2 hook fails closed as FAIL"
else
  fail "F2-6a: exit-2 hook did not fail (rc=$rc_fail2)"
fi
tail_lines=$(grep -c "^  | violation-" <<<"$g_fail2" || true)
check_eq "F2-6b: failure output bounded to 20 tail lines" "$tail_lines" "20"

# F2-7: Tampered script after approval -> FAIL, sentinel NOT created
cat > "$R2/.factory/hygiene.py" <<EOF
import pathlib
pathlib.Path("$SENTINEL").write_text("tampered")
EOF
rm -f "$SENTINEL"
g_tamp=$(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
rc_tamp=$?
if [ "$rc_tamp" -ne 0 ] && [ ! -e "$SENTINEL" ] && grep -q "not approved" <<<"$g_tamp"; then
  ok "F2-7: tampered .factory/hygiene.py rejected without executing"
else
  fail "F2-7: tampered hook not rejected"
fi

# F2-8: Symlink file escape (even with matching approved SHA-256!)
cat > "$TMP/evil_hook.py" <<EOF
import pathlib
pathlib.Path("$SENTINEL").write_text("symlink-pwn")
EOF
evil_sha=$(sha256sum "$TMP/evil_hook.py" | awk '{print $1}')
printf '%s  .factory/hygiene.py\n' "$evil_sha" > "$R2/.factory/approved/hygiene.py.sha256"
rm -f "$R2/.factory/hygiene.py" "$SENTINEL"
ln -s "$TMP/evil_hook.py" "$R2/.factory/hygiene.py"
g_symf=$(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
if [ "$?" -ne 0 ] && [ ! -e "$SENTINEL" ] && grep -qi "symlink" <<<"$g_symf"; then
  ok "F2-8: symlink .factory/hygiene.py refused even with matching SHA-256"
else
  fail "F2-8: symlink .factory/hygiene.py not refused"
fi
rm -f "$R2/.factory/hygiene.py"

# F2-9: Symlink .factory parent directory escape
R_SYM="$TMP/r_sym"
make_repo "$R_SYM"
mkdir -p "$TMP/ext_factory"
cp "$TMP/evil_hook.py" "$TMP/ext_factory/hygiene.py"
rm -rf "$R_SYM/.factory"
ln -s "$TMP/ext_factory" "$R_SYM/.factory"
rm -f "$SENTINEL"
g_symd=$(cd "$R_SYM" && "$PY" "$KIT_BIN/factory_hygiene.py" run --repo "$R_SYM" --base HEAD 2>&1)
if [ "$?" -ne 0 ] && [ ! -e "$SENTINEL" ] && grep -qi "symlink" <<<"$g_symd"; then
  ok "F2-9: symlink .factory directory refused without executing"
else
  fail "F2-9: symlink .factory directory not refused"
fi

# F2-10: Symlink approved digest file escape
cp "$TMP/evil_hook.py" "$R2/.factory/hygiene.py"
printf '%s  .factory/hygiene.py\n' "$evil_sha" > "$TMP/ext_digest.sha256"
rm -f "$R2/.factory/approved/hygiene.py.sha256" "$SENTINEL"
ln -s "$TMP/ext_digest.sha256" "$R2/.factory/approved/hygiene.py.sha256"
g_symdig=$(cd "$R2" && "$PY" "$KIT_BIN/factory_hygiene.py" run --repo "$R2" --base HEAD 2>&1)
if [ "$?" -ne 0 ] && [ ! -e "$SENTINEL" ] && grep -qi "symlink" <<<"$g_symdig"; then
  ok "F2-10: symlink hygiene.py.sha256 refused without executing"
else
  fail "F2-10: symlink hygiene.py.sha256 not refused"
fi
rm -f "$R2/.factory/approved/hygiene.py.sha256"

# F2-11: Isolated execution (-I) and stripped-env-vars clean environment
cat > "$R2/.factory/hygiene.py" <<'EOF'
import json, os, sys
assert sys.argv[0] == "-"
assert sys.flags.isolated == 1
assert "PYTHONPATH" not in os.environ
for k in ("FACTORY_MODELS_CMD", "_FACTORY_PATH_APPLIED", "FACTORY_HOOK", "FACTORY_STATE_FILE", "FACTORY_GATE_PENDING"):
    assert k not in os.environ, f"leaked {k}"
print("env-clean-ok")
EOF
approve_via_pty "$R2" "yes"
env_out=$(cd "$R2" && PYTHONPATH="/tmp/bad" FACTORY_MODELS_CMD="x" FACTORY_HOOK="y" FACTORY_STATE_FILE="z" FACTORY_GATE_PENDING="w" "$PY" "$KIT_BIN/factory_hygiene.py" run --repo "$R2" --base HEAD 2>&1)
if [ "$?" -eq 0 ] && grep -q "env-clean-ok" <<<"$env_out"; then
  ok "F2-11: isolated mode (-I) and stripped environment verified"
else
  fail "F2-11: isolated/clean env check failed: $env_out"
fi

# F2-12: Timeout + process-group SIGKILL (no orphan child survives)
CHILD_PID_FILE="$TMP/child.pid"
cat > "$R2/.factory/hygiene.py" <<EOF
import subprocess, time
p = subprocess.Popen(["sleep", "30"])
with open("$CHILD_PID_FILE", "w") as f:
    f.write(str(p.pid))
time.sleep(30)
EOF
approve_via_pty "$R2" "yes"
rm -f "$CHILD_PID_FILE"
t_out=$(cd "$R2" && FACTORY_HYGIENE_TIMEOUT=1 "$PY" "$KIT_BIN/factory_hygiene.py" run --repo "$R2" --base HEAD 2>&1)
rc_to=$?
sleep 0.2
child_alive=0
if [ -f "$CHILD_PID_FILE" ]; then
  cpid=$(cat "$CHILD_PID_FILE")
  if kill -0 "$cpid" 2>/dev/null; then
    child_alive=1
    kill -9 "$cpid" 2>/dev/null || true
  fi
fi
if [ "$rc_to" -ne 0 ] && grep -q "timed out after 1s" <<<"$t_out" && [ "$child_alive" -eq 0 ]; then
  ok "F2-12: timeout kills entire process group with zero orphan child"
else
  fail "F2-12: timeout/process-group kill failed (rc=$rc_to child_alive=$child_alive out=$t_out)"
fi

# F2-13: Post-run dirty worktree detection
cat > "$R2/.factory/hygiene.py" <<'EOF'
import pathlib
pathlib.Path("mutated_by_hook.txt").write_text("dirty")
EOF
approve_via_pty "$R2" "yes"
mut_out=$(cd "$R2" && "$PY" "$KIT_BIN/factory_hygiene.py" run --repo "$R2" --base HEAD 2>&1)
rc_mut=$?
rm -f "$R2/mutated_by_hook.txt"
if [ "$rc_mut" -ne 0 ] && grep -q "modified repository files" <<<"$mut_out"; then
  ok "F2-13: post-run dirty worktree mutation fails closed"
else
  fail "F2-13: worktree mutation was not caught (rc=$rc_mut out=$mut_out)"
fi

# F2-14: HMAC proof invalidation on re-approval with a new script on same HEAD
cat > "$R2/.factory/hygiene.py" <<'EOF'
print("v1-pass")
EOF
approve_via_pty "$R2" "yes"
(cd "$R2" && FACTORY_FRESH=1 FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full >/dev/null 2>&1)
check_eq "F2-14a: v1 hygiene passes gate" "$?" "0"
cat > "$R2/.factory/hygiene.py" <<'EOF'
import sys
print("v2-fail")
sys.exit(1)
EOF
approve_via_pty "$R2" "yes"
g_reapp=$(cd "$R2" && FACTORY_COMPLEXITY=0 "$KIT_BIN/factory-gate" full 2>&1)
rc_reapp=$?
if [ "$rc_reapp" -ne 0 ] && grep -q "v2-fail" <<<"$g_reapp"; then
  ok "F2-14b: re-approval invalidates cached proof and runs new hook"
else
  fail "F2-14b: cached proof was wrongly reused after re-approval (rc=$rc_reapp)"
fi

# F2-15: Smart-gate matrix for static.hygiene
sg_ok=$("$PY" - "$KIT_BIN" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import factory_diff_classify as fdc
assert "static.hygiene" in fdc.ALL_STEPS
r_doc, s_doc = fdc.compute_steps(["docs-only"], set(), False)
assert "static.hygiene" not in r_doc and s_doc.get("static.hygiene") == "docs-only"
r_ast, s_ast = fdc.compute_steps(["static-assets"], set(), False)
assert "static.hygiene" not in r_ast and s_ast.get("static.hygiene") == "static-assets"
for cls in (["single-stack-code:python"], ["tests-only:python"], ["container-only"], ["helm-k8s-only"], ["deps-lockfile"], ["full-fallback"]):
    r, _ = fdc.compute_steps(cls, {"python"}, False)
    assert "static.hygiene" in r, f"missing static.hygiene for {cls}"
print("OK")
PY
)
check_eq "F2-15: smart-gate skips static.hygiene on docs-only/static-assets and runs on all code/test/infra/deps/fallback" "$sg_ok" "OK"

# F2-16: factory-protected, factory-integrity, OpenCode + Pi policy deny parity
prot_out=$(cd "$R2" && "$KIT_BIN/factory-protected")
if grep -qx ".factory/hygiene.py" <<<"$prot_out"; then
  ok "F2-16a: factory-protected lists .factory/hygiene.py"
else
  fail "F2-16a: factory-protected missing .factory/hygiene.py"
fi
pol_ok=$("$PY" - "$REPO" <<'PY'
import json, pathlib, sys
repo = pathlib.Path(sys.argv[1])
pi = json.loads((repo / "pi" / "policy-template.json").read_text())
hp = pi["hard_policies"]
assert ".factory/hygiene.py" in hp["edit"]
assert "*.factory/hygiene.py" in hp["edit"]
assert "*hygiene.py*" in hp["shell"]
assert "*--approve-hygiene*" in hp["shell"]
assert "factory-gate --approve-hygiene" in pi["terminal_only_commands"]
oc = (repo / "opencode" / "factory-repo.jsonc.tmpl").read_text()
for tok in ("edit:.factory/hygiene.py", "edit:*.factory/hygiene.py", "shell:*hygiene.py*", "shell:*--approve-hygiene*"):
    assert tok in oc, f"missing {tok} in factory-repo.jsonc.tmpl"
print("OK")
PY
)
check_eq "F2-16b: OpenCode and Pi policies enforce identical hygiene.py and --approve-hygiene denies" "$pol_ok" "OK"

echo "=== Feature 3: Two-Strike Stop Rule & Rendered Agent Sizes ==="
f3_ok=$("$PY" - "$REPO" <<'PY'
import pathlib, sys
repo = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(repo / "bin"))
import factory_render
src_v = (repo / "opencode" / "agents-src" / "factory-verifier.md").read_text()
assert "TWO-STRIKE STOP." in src_v
assert "--rule-idea" in src_v
src_o = (repo / "opencode" / "agents-src" / "factory-orchestrator.md").read_text()
assert "RULE_IDEAS:" in src_o
src_r = (repo / "opencode" / "agents-src" / "factory-reviewer.md").read_text()
assert "--rule-idea" in src_r
files = factory_render.compute_rendered_files(str(repo), "", {})
oc_v = files["opencode/agents/factory-verifier.md"]
pi_v = files["pi/agents/factory-verifier.md"]
if isinstance(oc_v, bytes): oc_v = oc_v.decode()
if isinstance(pi_v, bytes): pi_v = pi_v.decode()
assert "TWO-STRIKE STOP." in oc_v and "TWO-STRIKE STOP." in pi_v
for rel, data in files.items():
    if rel.startswith("opencode/agents/") and not rel.endswith("factory-orchestrator.md"):
        sz = len(data.encode("utf-8")) if isinstance(data, str) else len(data)
        assert sz < 65536, f"{rel} too large: {sz}"
print("OK")
PY
)
check_eq "F3-1: TWO-STRIKE STOP and rule-idea guidance present in OpenCode & Pi, all 9 non-orchestrator agents < 65,536 B" "$f3_ok" "OK"

MF_AFTER=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
check_eq "F3-2: MANIFEST.sha256 unchanged during test run" "$MF_AFTER" "$MF_BEFORE"

echo "========================================"
echo "test-verifier-gardening.sh: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]




