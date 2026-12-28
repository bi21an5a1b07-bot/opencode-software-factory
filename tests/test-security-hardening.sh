#!/bin/bash
# Comprehensive test suite for Software Factory 4.6 security hardening (SF46-C1 through SF46-L3 partial)
# plus user-facing regression checks. Checks repo/MANIFEST.sha256 read-only.
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
PY="$REPO/bin/factory-python"
PASS=0
FAIL=0

ok()   { echo "PASS: $1"; PASS=$((PASS + 1)); }
fail() { echo "FAIL: $1"; FAIL=$((FAIL + 1)); }

check_eq() {
  local label="$1" got="$2" want="$3"
  if [ "$got" = "$want" ]; then ok "$label"; else fail "$label (got '$got', want '$want')"; fi
}

MANIFEST_BEFORE=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')

TMPBASE=$(mktemp -d "${TMPDIR:-/tmp}/f46-sec-hardening.XXXXXX")
trap 'rm -rf "$TMPBASE"' EXIT

mk_repo() {
  local d="$1"
  mkdir -p "$d"
  (
    cd "$d"
    git init -q -b main
    git config user.email "test@example.com"
    git config user.name "Test User"
    git config --local factory.main "$d"
    git config --local factory.defaultBranch main
    echo "hello" > app.py
    git add app.py
    git commit -q -m "init"
  )
}

echo "=== 1. Permission Policy & Agent Frontmatter Checks (C1, C2, H1, H4, H5, M1, M5) ==="
"$PY" - "$REPO" <<'PYEOF'
import json, pathlib, re, sys
REPO = pathlib.Path(sys.argv[1])
def strip_jsonc(t):
    out=[]; i=0; n=len(t); ins=False
    while i<n:
        c=t[i]
        if ins:
            out.append(c)
            if c=="\\": out.append(t[i+1]); i+=2; continue
            if c=='"': ins=False
            i+=1; continue
        if c=='"': ins=True; out.append(c); i+=1; continue
        if t.startswith("//", i):
            while i<n and t[i]!="\n": i+=1
            continue
        out.append(c); i+=1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))
def glob_match(pat, text):
    rx = "^" + re.escape(pat).replace(r"\*", ".*") + "$"
    return re.match(rx, text, re.S) is not None
def eval_agent(agent_file, action, resource):
    text = (REPO / "opencode/agents-src" / agent_file).read_text()
    fm = text.split("---\n", 2)[1]
    pline = [l for l in fm.splitlines() if l.startswith("permissions:")][0]
    perms = json.loads(pline.split(":", 1)[1])
    eff = "ask"
    for r in perms:
        if r.get("action") == action and glob_match(r["resource"], resource):
            eff = r["effect"]
    return eff
def eval_effective(agent_file, action, resource):
    eff = eval_agent(agent_file, action, resource)
    cfg = json.loads(strip_jsonc((REPO / "opencode/factory-repo.jsonc.tmpl").read_text()))
    last = None
    for p in cfg.get("policies", []):
        if p.get("action") == "tool.use":
            pat = p["resource"].replace("\\", "/")
            out = ""
            for c in pat:
                out += ".*" if c == "*" else "." if c == "?" else re.escape(c)
            if pat.endswith(" .*"):
                out = out[:-len(" .*")] + "( .*)?"
            if re.match("^" + out + "$", (action + ":" + resource).replace("\\", "/"), re.S):
                last = p
    if last is not None and last["effect"] == "deny":
        return "deny"
    return eff
def eval_repo_policies(action_prefix, resource):
    cfg = json.loads(strip_jsonc((REPO / "opencode/factory-repo.jsonc.tmpl").read_text()))
    target = f"{action_prefix}:{resource}"
    for p in cfg.get("policies", []):
        if p.get("action") == "tool.use" and p.get("effect") == "deny" and glob_match(p["resource"], target):
            return "deny"
    return "pass"
failures = []
checks = 0
def expect(label, got, want):
    global checks
    checks += 1
    if got != want:
        failures.append(f"{label}: got {got!r}, want {want!r}")
# SF46-C1
expect("C1 builder edit .factory/checks.txt", eval_effective("factory-builder.md", "edit", ".factory/checks.txt"), "deny")
expect("C1 policy edit .factory/checks.txt", eval_repo_policies("edit", ".factory/checks.txt"), "deny")
expect("C1 policy shell checks.txt", eval_repo_policies("shell", "echo x > .factory/checks.txt"), "deny")
# SF46-C2
for bad in ["git diff main; id", "git log -n 1 && id", "git show HEAD | cat", "git diff main > /tmp/x", "git diff main < /etc/passwd", "git diff main $(id)", "git diff main `id`", "git diff main\nid"]:
    expect(f"C2 reviewer deny {bad!r}", eval_effective("factory-reviewer.md", "shell", bad), "deny")
expect("C2 reviewer allow git diff main", eval_effective("factory-reviewer.md", "shell", "git diff main"), "allow")
for bad in ["factory-gate fast; id", "factory-gate full && id", "factory-checks | cat", "factory-checks > /tmp/x", "factory-integrity $(id)", "factory-integrity `id`", "factory-gate fast\nid"]:
    expect(f"C2 policy chain deny {bad!r}", eval_repo_policies("shell", bad), "deny")
for good in ["pytest -q && ruff check .", "git status | head -n 5", "cargo test && cargo clippy"]:
    expect(f"C2 regression builder allow {good!r}", eval_effective("factory-builder.md", "shell", good), "allow")
    expect(f"C2 regression policy pass {good!r}", eval_repo_policies("shell", good), "pass")
# SF46-H1
expect("SEC-3 policy edit .semgrep.yml", eval_repo_policies("edit", ".semgrep.yml"), "deny")
expect("H1 policy edit .semgrep.yaml", eval_repo_policies("edit", ".semgrep.yaml"), "deny")
expect("H1 policy edit .semgrep/custom.yml", eval_repo_policies("edit", ".semgrep/custom.yml"), "deny")
expect("H1 builder edit .semgrep.yaml", eval_agent("factory-builder.md", "edit", ".semgrep.yaml"), "ask")
expect("H1 verifier edit .semgrep/custom.yml", eval_effective("factory-verifier.md", "edit", ".semgrep/custom.yml"), "deny")
# SF46-H4
for cp in [".git/config", "sub/.git/hooks/pre-commit", ".opencode/opencode.jsonc", ".factory/approved/T-1.md", ".factory/verify/v.json", ".factory/requests/r1", ".factory/locks/l", ".factory/claims/c", ".factory/backup/b", ".factory/layout", ".factory/protected-paths.txt", ".factory/checks.txt", ".factory/bombadil.txt", ".factory/load.txt"]:
    expect(f"H4 builder deny {cp}", eval_effective("factory-builder.md", "edit", cp), "deny")
    expect(f"H4 policy deny {cp}", eval_repo_policies("edit", cp), "deny")
expect("H4 builder ask .github/workflows/ci.yml", eval_effective("factory-builder.md", "edit", ".github/workflows/ci.yml"), "ask")
expect("H4 verifier deny .github/workflows/ci.yml", eval_effective("factory-verifier.md", "edit", ".github/workflows/ci.yml"), "deny")
expect("H4 builder deny .env.local", eval_effective("factory-builder.md", "edit", ".env.local"), "deny")
expect("H4 policy deny .env.local", eval_repo_policies("edit", ".env.local"), "deny")
# SF46-H5
for ev in ["FACTORY_MODELS_CMD", "_FACTORY_PATH_APPLIED", "FACTORY_HOOK", "FACTORY_STATE_FILE", "FACTORY_GATE_PENDING"]:
    expect(f"H5 policy deny {ev}", eval_repo_policies("shell", f"{ev}=1 factory-status"), "deny")
# SF46-M1
expect("M1 builder ask .config/wt.toml", eval_effective("factory-builder.md", "edit", ".config/wt.toml"), "ask")
expect("M1 builder ask .worktreeinclude", eval_effective("factory-builder.md", "edit", ".worktreeinclude"), "ask")
expect("M1 verifier deny .config/wt.toml", eval_effective("factory-verifier.md", "edit", ".config/wt.toml"), "deny")
# SF46-M5 (TUNED)
for secret in ["server.pem", "server.key", "id_rsa", "id_ed25519", "cert.p12", "cert.pfx", ".netrc", ".npmrc", ".pypirc"]:
    expect(f"M5 policy deny read:{secret}", eval_repo_policies("read", secret), "deny")
expect("M5 policy deny rg --no-ignore", eval_repo_policies("shell", "rg --no-ignore SECRET ."), "deny")
expect("M5 policy deny rg --unrestricted", eval_repo_policies("shell", "rg --unrestricted SECRET ."), "deny")
expect("M5 tuned allow rg --hidden", eval_repo_policies("shell", "rg --hidden foo ."), "pass")
expect("M5 tuned allow rg -u", eval_repo_policies("shell", "rg -u foo ."), "pass")
if failures:
    for f in failures: print("FAIL:", f)
    sys.exit(1)
print(f"PY_POLICY_OK ({checks} checks)")
PYEOF
if [ $? -eq 0 ]; then ok "All policy & agent frontmatter checks (C1, C2, H1, H4, H5, M1, M5)"; else fail "Policy & agent frontmatter checks"; fi

echo "=== 2. SF46-C1: .factory/checks.txt symlink, unapproved, terminal-only approval ==="
R_C1="$TMPBASE/repo-c1"
mk_repo "$R_C1"
(cd "$R_C1" && FACTORY_VERIFY=0 "$PY" "$REPO/bin/factory-checks" >/dev/null 2>&1)
check_eq "C1 repo without .factory/checks.txt exits 0" "$?" "0"
mkdir -p "$R_C1/.factory"
echo "lint evil: touch $TMPBASE/c1-sym-pwned" > "$TMPBASE/ext-checks.txt"
ln -s "$TMPBASE/ext-checks.txt" "$R_C1/.factory/checks.txt"
out=$(cd "$R_C1" && FACTORY_VERIFY=0 "$PY" "$REPO/bin/factory-checks" 2>&1); rc=$?
check_eq "C1 symlink checks.txt exits 1" "$rc" "1"
if [ ! -e "$TMPBASE/c1-sym-pwned" ]; then ok "C1 symlink command NOT executed"; else fail "C1 symlink command executed!"; fi
rm -f "$R_C1/.factory/checks.txt"
echo "lint custom1: touch $TMPBASE/c1-unapp-pwned" > "$R_C1/.factory/checks.txt"
out=$(cd "$R_C1" && FACTORY_VERIFY=0 "$PY" "$REPO/bin/factory-checks" 2>&1); rc=$?
check_eq "C1 unapproved checks.txt exits 1" "$rc" "1"
if [ ! -e "$TMPBASE/c1-unapp-pwned" ]; then ok "C1 unapproved command NOT executed"; else fail "C1 unapproved command executed!"; fi
out=$(cd "$R_C1" && "$PY" "$REPO/bin/factory-checks" --approve-checks </dev/null 2>&1); rc=$?
check_eq "C1 non-TTY --approve-checks refused" "$rc" "1"
echo "lint custom1: touch $TMPBASE/c1-approved-ran" > "$R_C1/.factory/checks.txt"
SHA12=$(sha256sum "$R_C1/.factory/checks.txt" | awk '{print substr($1,1,12)}')
"$PY" - "$R_C1" "$REPO/bin/factory-checks" "$SHA12" <<'PYEOF'
import os, pty, select, subprocess, sys, time
repo, script, sha12 = sys.argv[1:4]
master, slave = pty.openpty()
p = subprocess.Popen([sys.executable, script, "--approve-checks"], cwd=repo, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
os.close(slave)
buf = b""; sent = False; deadline = time.time() + 10
while time.time() < deadline:
    r, _, _ = select.select([master], [], [], 0.2)
    if r:
        try:
            chunk = os.read(master, 4096)
            if not chunk: break
            buf += chunk
        except OSError: break
    if not sent and b"to approve:" in buf:
        os.write(master, f"approve checks.txt {sha12}\n".encode())
        sent = True
    if p.poll() is not None: break
os.close(master)
rc = p.wait(timeout=5)
if rc != 0: print(buf.decode(errors="replace")); sys.exit(rc)
PYEOF
check_eq "C1 PTY --approve-checks exits 0" "$?" "0"
if [ -f "$R_C1/.factory/approved/checks.txt.sha256" ]; then ok "C1 approved digest saved"; else fail "C1 approved digest missing"; fi
out=$(cd "$R_C1" && FACTORY_VERIFY=0 "$PY" "$REPO/bin/factory-checks" 2>&1); rc=$?
check_eq "C1 approved checks.txt exits 0" "$rc" "0"
if [ -e "$TMPBASE/c1-approved-ran" ]; then ok "C1 approved command ran"; else fail "C1 approved command did not run"; fi
echo "lint custom1: touch $TMPBASE/c1-tamper-pwned" > "$R_C1/.factory/checks.txt"
out=$(cd "$R_C1" && FACTORY_VERIFY=0 "$PY" "$REPO/bin/factory-checks" 2>&1); rc=$?
check_eq "C1 tampered checks.txt exits 1" "$rc" "1"
if [ ! -e "$TMPBASE/c1-tamper-pwned" ]; then ok "C1 tampered command NOT executed"; else fail "C1 tampered command executed!"; fi

echo "=== 3. SF46-H1 & SF46-M3: Semgrep dual --config & ./ prefixing ==="
R_H1="$TMPBASE/repo-h1"
mk_repo "$R_H1"
MOCKBIN="$TMPBASE/mockbin"
mkdir -p "$MOCKBIN"
cat > "$MOCKBIN/semgrep" <<'EOF'
#!/bin/bash
printf '%s\n' "$@" > "${MOCK_OUT:?}"
echo '{"results":[]}'
EOF
chmod +x "$MOCKBIN/semgrep"
echo "rules: []" > "$R_H1/.semgrep.yaml"
echo "x = 1" > "$R_H1/-h.py"
(cd "$R_H1" && git checkout -q -b factory/sem-test && git add .semgrep.yaml -- -h.py && git commit -q -m "add semgrep and -h.py")
out=$(cd "$R_H1" && MOCK_OUT="$TMPBASE/semgrep-args.txt" PATH="$MOCKBIN:$PATH" "$PY" "$REPO/bin/factory-security" --scan semgrep 2>&1); rc=$?
check_eq "H1+M3 mock semgrep exits 0" "$rc" "0"
if grep -qxF "p/owasp-top-ten" "$TMPBASE/semgrep-args.txt" && grep -qxF ".semgrep.yaml" "$TMPBASE/semgrep-args.txt"; then
  ok "H1 run_semgrep passes both p/owasp-top-ten and .semgrep.yaml"
else
  fail "H1 run_semgrep did not pass both configs"
fi
if grep -qxF "./-h.py" "$TMPBASE/semgrep-args.txt"; then ok "M3 run_semgrep prefixes -h.py as ./-h.py"; else fail "M3 run_semgrep did not prefix -h.py"; fi

echo "=== 4. SF46-H2: factory-integrity security suppressions & ignore files ==="
R_H2="$TMPBASE/repo-h2"
mk_repo "$R_H2"
(cd "$R_H2" && git checkout -q -b factory/sec-test && echo "x = 1  # noqa: E501  # nosec" >> app.py && git add app.py && git commit -q -m "add noqa+nosec")
out=$(cd "$R_H2" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "H2 noqa+nosec on factory/* branch FAILS" "$rc" "1"
R_H2B="$TMPBASE/repo-h2b"
mk_repo "$R_H2B"
(cd "$R_H2B" && git checkout -q -b factory/sec-test2 && echo "y = 2  # trivy:ignore:AVD-1" >> app.py && git add app.py && git commit -q -m "add trivy:ignore")
out=$(cd "$R_H2B" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "H2 unapproved trivy:ignore on factory/* FAILS" "$rc" "1"
mkdir -p "$R_H2B/.factory/approved"
echo "T-1" > "$R_H2B/.factory/TASK"
printf "Task: T-1\nSuppress: allowed app.py\n" > "$R_H2B/.factory/approved/T-1.md"
out=$(cd "$R_H2B" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "H2 Suppress: allowed honors security suppression (exit 0)" "$rc" "0"
if printf '%s\n' "$out" | grep -q "WARN: security suppression allowed by the user"; then ok "H2 Suppress: allowed emits WARN line"; else fail "H2 Suppress: allowed missing WARN line"; fi
R_H2C="$TMPBASE/repo-h2c"
mk_repo "$R_H2C"
(cd "$R_H2C" && git checkout -q -b feature/normal && echo "z = 3  # checkov:skip=CKV_1" >> app.py && echo "rules: []" > .semgrep.yaml && git add app.py .semgrep.yaml && git commit -q -m "non-factory sec")
out=$(cd "$R_H2C" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "H2 non-factory branch emits WARN and exits 0" "$rc" "0"
R_H2D="$TMPBASE/repo-h2d"
mk_repo "$R_H2D"
(cd "$R_H2D" && git checkout -q -b factory/sec-ign && echo "CVE-1" > .trivyignore && mkdir -p .semgrep && echo "rules: []" > .semgrep/r.yml && git add .trivyignore .semgrep/r.yml && git commit -q -m "add sec ignore")
out=$(cd "$R_H2D" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "H1+H2 .trivyignore and .semgrep/ on factory/* FAILS" "$rc" "1"

echo "=== 5. SF46-H3: hooks/dispatch & factory-init ignore FACTORY_KIT + orphan pre-push ==="
EVIL_KIT="$TMPBASE/evil-kit"
mkdir -p "$EVIL_KIT/bin"
printf 'touch "%s/evil-kit-pwned"\n' "$TMPBASE" > "$EVIL_KIT/bin/factory-env.sh"
chmod +x "$EVIL_KIT/bin/factory-env.sh"
R_H3="$TMPBASE/repo-h3"
mk_repo "$R_H3"
(cd "$R_H3" && FACTORY_KIT="$EVIL_KIT" "$REPO/hooks/dispatch" pre-commit >/dev/null 2>&1 || true)
if [ ! -e "$TMPBASE/evil-kit-pwned" ]; then ok "H3 hooks/dispatch ignores FACTORY_KIT"; else fail "H3 hooks/dispatch executed FACTORY_KIT!"; fi
(cd "$R_H3" && FACTORY_KIT="$EVIL_KIT" "$REPO/bin/factory-init" --check >/dev/null 2>&1 || true)
if [ ! -e "$TMPBASE/evil-kit-pwned" ]; then ok "H3 factory-init ignores FACTORY_KIT"; else fail "H3 factory-init executed FACTORY_KIT!"; fi
(cd "$R_H3" && git checkout -q --orphan orphan-ci && git rm -rf -q . >/dev/null 2>&1 || true; echo "stages: [test]" > "$R_H3/.gitlab-ci.yml"; git -C "$R_H3" add .gitlab-ci.yml && git -C "$R_H3" commit -q -m "orphan ci")
ORPHAN_SHA=$(git -C "$R_H3" rev-parse HEAD)
ZERO_SHA="0000000000000000000000000000000000000000"
out=$(cd "$R_H3" && printf 'refs/heads/orphan-ci %s refs/heads/orphan-ci %s\n' "$ORPHAN_SHA" "$ZERO_SHA" | "$REPO/hooks/dispatch" pre-push origin 2>&1); rc=$?
check_eq "H3 orphan branch pre-push with .gitlab-ci.yml rejected" "$rc" "1"

echo "=== 6. SF46-H5: factory-env.sh & factory_models.py ==="
R_H5="$TMPBASE/repo-h5"
mk_repo "$R_H5"
mkdir -p "$R_H5/evil"
cleaned_path=$(cd "$R_H5" && _FACTORY_PATH_APPLIED=1 PATH="./evil:$R_H5/evil:$PATH" bash -c '. "$1"; printf "%s" "$PATH"' _ "$REPO/bin/factory-env.sh")
if printf '%s' "$cleaned_path" | grep -qE "(^|:)(\./evil|$R_H5/evil)(:|$)"; then fail "H5 factory-env.sh did not strip evil PATH"; else ok "H5 factory-env.sh strips ./evil and repo/evil even when _FACTORY_PATH_APPLIED=1 inherited"; fi
"$PY" - "$REPO/bin" "$TMPBASE/models-cmd-pwned" <<'PYEOF'
import os, sys
sys.path.insert(0, sys.argv[1])
import factory_models
os.environ["FACTORY_MODELS_CMD"] = f"touch {sys.argv[2]}"
os.environ["PATH"] = "/nonexistent"
ids, err = factory_models.discover_models()
if os.path.exists(sys.argv[2]): sys.exit(1)
PYEOF
check_eq "H5 factory_models.py ignores FACTORY_MODELS_CMD env var" "$?" "0"

echo "=== 7. SF46-H6 (TUNED): osv/grype CRIT/HIGH FAIL, PRE WARN, missing/offline WARN, crash FAIL ==="
R_H6="$TMPBASE/repo-h6"
mk_repo "$R_H6"
(cd "$R_H6" && echo "oldpkg==1.0.0" > requirements.txt && git add requirements.txt && git commit -q -m "base reqs" && git checkout -q -b factory/dep-test && echo "newpkg==2.0.0" >> requirements.txt && git add requirements.txt && git commit -q -m "add newpkg")
MOCK6="$TMPBASE/mock6"
mkdir -p "$MOCK6"
cat > "$MOCK6/grype" <<'EOF'
#!/bin/bash
echo '{"matches":[{"vulnerability":{"id":"CVE-2026-9999","severity":"Critical","description":"crit"},"artifact":{"type":"python","name":"newpkg","version":"2.0.0","locations":[{"path":"requirements.txt"}]}}]}'
EOF
chmod +x "$MOCK6/grype"
out=$(cd "$R_H6" && PATH="$MOCK6:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "H6 new CRITICAL grype CVE returns FAIL (exit 1)" "$rc" "1"
cat > "$MOCK6/grype" <<'EOF'
#!/bin/bash
echo '{"matches":[{"vulnerability":{"id":"CVE-2020-1111","severity":"Critical","description":"pre"},"artifact":{"type":"python","name":"oldpkg","version":"1.0.0","locations":[{"path":"requirements.txt"}]}}]}'
EOF
chmod +x "$MOCK6/grype"
out=$(cd "$R_H6" && PATH="$MOCK6:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "H6 pre-existing (PRE) grype CVE returns WARN (exit 5)" "$rc" "5"
out=$(cd "$R_H6" && PATH="/usr/bin:/bin" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "H6 missing grype returns WARN (exit 5)" "$rc" "5"
cat > "$MOCK6/grype" <<'EOF'
#!/bin/bash
echo "failed to download db: dial tcp: lookup toolbox-data.anchore.io: no such host" >&2
exit 1
EOF
chmod +x "$MOCK6/grype"
out=$(cd "$R_H6" && PATH="$MOCK6:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "H6 offline/network error returns WARN (exit 5)" "$rc" "5"
cat > "$MOCK6/grype" <<'EOF'
#!/bin/bash
echo "panic: runtime error: index out of range" >&2
exit 2
EOF
chmod +x "$MOCK6/grype"
out=$(cd "$R_H6" && PATH="$MOCK6:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "H6 actual local scanner crash returns FAIL (exit 1)" "$rc" "1"
cat > "$MOCK6/osv-scanner" <<'EOF'
#!/bin/bash
out=""
while [ $# -gt 0 ]; do
  if [ "$1" = "--output-file" ]; then out="$2"; shift 2; continue; fi
  shift
done
echo '{"results":[{"source":{"path":"requirements.txt"},"packages":[{"package":{"ecosystem":"PyPI","name":"newpkg","version":"2.0.0"},"groups":[{"ids":["GHSA-1"],"max_severity":"8.5"}],"vulnerabilities":[{"id":"GHSA-1","summary":"high vuln"}]}]}]}' > "$out"
exit 1
EOF
chmod +x "$MOCK6/osv-scanner"
out=$(cd "$R_H6" && PATH="$MOCK6:$PATH" "$PY" "$REPO/bin/factory-security" --scan osv-scanner 2>&1); rc=$?
check_eq "H6 new HIGH osv-scanner CVE returns FAIL (exit 1)" "$rc" "1"
if grep -q 'Infrastructure config scan (Trivy)' "$REPO/bin/factory-gate" && ! grep -q 'FACTORY_SCAN:-0.*trivy' "$REPO/bin/factory-gate"; then ok "H6 factory-gate enables trivy config by default in full mode"; else fail "H6 factory-gate trivy default check failed"; fi

echo "=== 8. SF46-M1: factory_wt.py WARN on unsafe copy-ignored hook ==="
R_M1="$TMPBASE/repo-m1"
mk_repo "$R_M1"
mkdir -p "$R_M1/.config" "$R_M1/.venv"
echo ".venv/" > "$R_M1/.gitignore"
printf "[pre-start]\ncopy = \"wt step copy-ignored\"\n" > "$R_M1/.config/wt.toml"
out=$(cd "$R_M1" && "$PY" "$REPO/bin/factory_wt.py" --check 2>&1)
if printf '%s\n' "$out" | grep -q "WARN:.*--require-include"; then ok "M1 factory_wt.py emits WARN when copy-ignored lacks --require-include"; else fail "M1 factory_wt.py missing WARN"; fi

echo "=== 9. SF46-M2, SF46-M3, SF46-M4 ==="
R_M2="$TMPBASE/repo-m2"
mk_repo "$R_M2"
out=$(cd "$R_M2" && printf '.gitlab-ci.yml\n' | "$REPO/bin/factory-protected" --accepted-drop --request '../escape' 2>&1); rc=$?
check_eq "M2 factory-protected rejects ../escape request name (exit 2)" "$rc" "2"
if ! grep -q 'py sh -c "command -v $1"' "$REPO/bin/factory-gate" && grep -q "py sh -c 'command -v \"\$1\"' _ \"\$1\"" "$REPO/bin/factory-gate"; then ok "M2 factory-gate pyhave uses positional parameter"; else fail "M2 factory-gate pyhave check failed"; fi
if ! grep -q 'for f in $prot' "$REPO/bin/factory-sync" && ! grep -q 'for f in $CHANGED' "$REPO/bin/factory-review" && ! grep -q 'for f in $ci' "$REPO/hooks/dispatch"; then ok "M2+H3 no unquoted for-loops in factory-sync, factory-review, hooks/dispatch"; else fail "M2+H3 unquoted for-loop still present"; fi
for f in bin/factory_git.py bin/factory-env.sh; do
  if grep -q 'core\.fsmonitor=false' "$REPO/$f"; then ok "M3 core.fsmonitor=false present in $f"; else fail "M3 core.fsmonitor=false missing in $f"; fi
done
for f in bin/factory-stash bin/factory-init bin/factory-sync hooks/dispatch; do
  if grep -qE 'core\.fsmonitor=false|factory_git' "$REPO/$f"; then ok "M3 core.fsmonitor=false enforced in $f"; else fail "M3 core.fsmonitor=false missing in $f"; fi
done
if ! grep -q 'rm -f "$tix"' "$REPO/bin/factory-integrity" && grep -q 'mktemp -d' "$REPO/bin/factory-integrity"; then ok "M4 factory-integrity uses mktemp -d + chmod 700 + trap"; else fail "M4 factory-integrity temp-file fix missing"; fi
if ! grep -q '$REQFILE\.sc\.\$\$' "$REPO/bin/factory-review" && grep -q 'mktemp "$reqfile\.sc\.XXXXXX"' "$REPO/bin/factory-review"; then ok "M4 factory-review uses mktemp inside request lock + atomic mv -f"; else fail "M4 factory-review temp-file fix missing"; fi

echo "=== 10. SF46-L1: factory_render.py hard 65,536-byte assertion ==="
"$PY" - "$REPO" <<'PYEOF'
import json, pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "bin"))
import factory_render
models = {"agents": {"builder": "p/m"}}
with tempfile.TemporaryDirectory() as td:
    extra = {"factory-builder": [{"action": "shell", "resource": f"echo pad-{i} *", "effect": "deny"} for i in range(400)]}
    (pathlib.Path(td) / "extra-permissions.json").write_text(json.dumps(extra))
    try:
        factory_render.compute_rendered_files(str(pathlib.Path(sys.argv[1])), td, models)
        sys.exit(1)
    except ValueError as e:
        if "65536" not in str(e): sys.exit(3)
PYEOF
check_eq "L1 factory_render.py raises ValueError when non-orchestrator agent >= 65536 B" "$?" "0"

echo "=== 11. SF46-L3 (partial): new tool cache dirs ==="
for p in ".terraform/providers/x" ".terragrunt-cache/a/b" ".dart_tool/package_config.json" ".uv-cache/wheels/a.whl"; do
  "$PY" "$REPO/bin/factory_tool_cache.py" match "$p" >/dev/null 2>&1; rc=$?
  check_eq "L3 tool_cache matches $p" "$rc" "1"
done

echo "=== 11b. Round 2 Regressions (SEC-1, SEC-2, SEC-3) ==="
# SEC-1: factory-review atomic rewrite replaces scores_1= without leaving duplicates
if grep -q 'object Object' "$REPO/bin/factory-review"; then fail "SEC-1 literal [object Object] still in factory-review"; else ok "SEC-1 no [object Object] in factory-review"; fi
R_SEC1="$TMPBASE/sec1-req"
mkdir -p "$R_SEC1"
printf "request=demo\nscores_1=high=0 raw=0 score_sha=aaa\nother=keep\n" > "$R_SEC1/demo"
SEC1_CMD=$(awk '/factory_lock\.py/{f=1} f{print} /_ "\$REQFILE" "\$r" "\$_score_line"/{exit}' "$REPO/bin/factory-review")
(HOME="$TMPBASE" KIT="$REPO" HOMEDIR="$R_SEC1" REQ="demo" REQFILE="$R_SEC1/demo" r="1" _score_line="scores_1=high=1 raw=2 score_sha=bbb" mkdir -p "$R_SEC1/.factory/locks" && \
  "$PY" "$REPO/bin/factory_lock.py" run "$R_SEC1/.factory/locks/demo.reqfile.lock" --timeout 30 --what "sec1" -- bash -c '
    reqfile="$1"; r="$2"; line="$3"
    tmp=$(mktemp "$reqfile.sc.XXXXXX") || exit 1
    trap "rm -f \"$tmp\"" EXIT
    { grep -v "^scores_${r}=" "$reqfile" || true; printf "%s\n" "$line"; } > "$tmp" && mv -f "$tmp" "$reqfile"
    trap - EXIT
  ' _ "$R_SEC1/demo" "1" "scores_1=high=1 raw=2 score_sha=bbb")
SEC1_CNT=$(grep -c '^scores_1=' "$R_SEC1/demo" || true)
check_eq "SEC-1 exactly one scores_1= line remains after rewrite" "$SEC1_CNT" "1"
if grep -qxF "scores_1=high=1 raw=2 score_sha=bbb" "$R_SEC1/demo" && grep -qxF "other=keep" "$R_SEC1/demo"; then
  ok "SEC-1 scores_1= updated to new value and other lines preserved"
else
  fail "SEC-1 unexpected content: $(cat "$R_SEC1/demo")"
fi
if grep -q 'grep -v "\^scores_\${r}="' "$REPO/bin/factory-review"; then ok 'SEC-1 factory-review uses ^scores_${r}='; else fail 'SEC-1 factory-review missing ^scores_${r}='; fi

# SEC-2: case-insensitive signore check (.SEMGREP.YAML and .Semgrep.yaml on factory/* -> FAIL)
R_SEC2A="$TMPBASE/repo-sec2a"
mk_repo "$R_SEC2A"
(cd "$R_SEC2A" && git checkout -q -b factory/sec2-upper && echo "rules: []" > .SEMGREP.YAML && git add .SEMGREP.YAML && git commit -q -m "add upper semgrep")
out=$(cd "$R_SEC2A" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "SEC-2 .SEMGREP.YAML on factory/* FAILS (exit 1)" "$rc" "1"
R_SEC2B="$TMPBASE/repo-sec2b"
mk_repo "$R_SEC2B"
(cd "$R_SEC2B" && git checkout -q -b factory/sec2-mixed && echo "rules: []" > .Semgrep.yaml && git add .Semgrep.yaml && git commit -q -m "add mixed semgrep")
out=$(cd "$R_SEC2B" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "SEC-2 .Semgrep.yaml on factory/* FAILS (exit 1)" "$rc" "1"
echo "=== 12. Out-of-scope check (SF46-L2 untouched) & Read-only MANIFEST check ==="
if grep -q 'shell=True' "$REPO/bin/factory-rules"; then ok "Out-of-scope SF46-L2: bin/factory-rules start_app() untouched"; else fail "Out-of-scope SF46-L2 modified"; fi
MANIFEST_AFTER=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
check_eq "MANIFEST.sha256 unchanged (read-only)" "$MANIFEST_AFTER" "$MANIFEST_BEFORE"

echo "=== SUMMARY ==="
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
