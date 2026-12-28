#!/usr/bin/env bash
set -uo pipefail

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
REPO="${1:-}"
if [ -z "$REPO" ]; then if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi; fi
ZIP="${FACTORY_TEST_ZIP:-${2:-$ROOT/out/software-factory-4.7.zip}}"
PY="$REPO/bin/factory-python"
export PYTHONDONTWRITEBYTECODE=1

PASS=0
FAIL=0
ok()   { PASS=$((PASS + 1)); echo "PASS: $1"; }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $1"; }
check_eq() {
  if [ "$2" = "$3" ]; then ok "$1"; else fail "$1 (got '$2', expected '$3')"; fi
}
check_contains() {
  if grep -qF -- "$3" <<< "$2"; then ok "$1"; else fail "$1 (missing '$3')"; fi
}
check_not_contains() {
  if grep -qF -- "$3" <<< "$2"; then fail "$1 (unexpected '$3')"; else ok "$1"; fi
}

TMPBASE=$(mktemp -d /tmp/test-security-tools.XXXXXX)
trap 'rm -rf "$TMPBASE"' EXIT

MANIFEST_BEFORE=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')

mk_git_repo() {
  local d="$1"
  mkdir -p "$d"
  (
    cd "$d" || exit 1
    git init -q -b main
    git config user.name "Test User"
    git config user.email "test@example.com"
    echo "def add(a, b): return a + b" > app.py
    echo "flask==2.0.0" > requirements.txt
    git add app.py requirements.txt
    git commit -q -m "initial commit"
  )
}

echo "=== 1. Per-task speed (factory-gate fast unchanged) & Manifest/Zip/Hygiene ==="
if grep -q 'if \[ "$MODE" = full \]; then' "$REPO/bin/factory-gate" && ! grep -q 'factory_diff_classify.*fast' "$REPO/bin/factory-gate"; then
  ok "ST-1: bin/factory-gate fast mode stays unchanged (zero per-task slowdown; smart gate is full-mode only)"
else
  fail "ST-1: bin/factory-gate fast mode was altered"
fi

check_eq "ST-1: MANIFEST.sha256 has 214 entries" "$(wc -l < "$REPO/MANIFEST.sha256" | tr -d ' ')" "214"
if (cd "$REPO" && sha256sum -c --quiet MANIFEST.sha256); then
  ok "ST-1: MANIFEST.sha256 verifies all 214 files"
else
  fail "ST-1: MANIFEST.sha256 verification failed"
fi

if [ -f "$ZIP" ]; then
  ZCOUNT=$("$PY" -c "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); print(len(z.namelist()))" "$ZIP")
  check_eq "ST-1: release zip has 215 entries" "$ZCOUNT" "215"
else
  fail "ST-1: release zip missing at $ZIP"
fi

PYC_CNT=$(find "$REPO" -name '__pycache__' -o -name '*.pyc' | wc -l | tr -d ' ')
check_eq "ST-1: zero __pycache__ or .pyc files in repo/" "$PYC_CNT" "0"

HYG_OUT=$("$PY" - "$REPO" <<'PY'
import pathlib, re, sys
repo = pathlib.Path(sys.argv[1])
files = [
    "bin/factory_threat_lite.py",
    "bin/factory-security",
    "bin/factory-checks",
    "bin/factory-integrity",
    "standards/coding-standards.md",
    "opencode/agents-src/factory-verifier.md",
    "opencode/agents-src/factory-orchestrator.md",
    "tools/gen.py",
    "tools/gen_pi.py",
]
priv_re = re.compile("(" + "|".join(["br"+"ian", "eh"+"mann", "en"+"lighten", "corp-"+"gateway"]) + ")", re.I)
dash_re = re.compile(r"[\u2013\u2014]")
bad = []
for f in files:
    txt = (repo / f).read_text(encoding="utf-8")
    if priv_re.search(txt):
        bad.append(f"PRIV:{f}")
    if f in ("bin/factory_threat_lite.py", "standards/coding-standards.md") and dash_re.search(txt):
        bad.append(f"DASH:{f}")
    if f == "bin/factory_threat_lite.py" and re.search(r"\b" + "co" + "st" + r"\b", txt, re.I):
        bad.append(f"COST:{f}")
print("OK" if not bad else ",".join(bad))
PY
)
check_eq "ST-1: privacy, commercial-term, and no-dash hygiene on new/updated files" "$HYG_OUT" "OK"

echo "=== 2. Offline mode (Semgrep, Grype, osv-scanner, Trivy, telemetry off) ==="
R_OFF="$TMPBASE/repo-offline"
mk_git_repo "$R_OFF"
MOCK_OFF="$TMPBASE/mock-off"
mkdir -p "$MOCK_OFF"
cat > "$MOCK_OFF/semgrep" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > "${MOCK_ARGS:?}"
printf 'SEMGREP_SEND_METRICS=%s\n' "${SEMGREP_SEND_METRICS:-}" > "${MOCK_ENV:?}"
echo '{"results":[]}'
EOF
chmod +x "$MOCK_OFF/semgrep"

(cd "$R_OFF" && git checkout -q -b factory/off-test && echo "def f(): return 1" >> app.py && git add app.py && git commit -q -m "change app")

out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 MOCK_ARGS="$TMPBASE/sg1.args" MOCK_ENV="$TMPBASE/sg1.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan semgrep 2>&1); rc=$?
check_eq "ST-2a: offline semgrep without local rules exits 5 (WARN)" "$rc" "5"
check_contains "ST-2a: offline semgrep reports no local rules" "$out" "offline mode: no local Semgrep rules found"

echo "rules: []" > "$R_OFF/.semgrep.yaml"
out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 MOCK_ARGS="$TMPBASE/sg2.args" MOCK_ENV="$TMPBASE/sg2.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan semgrep 2>&1); rc=$?
check_eq "ST-2b: offline semgrep with local .semgrep.yaml exits 0" "$rc" "0"
sg2_args=$(cat "$TMPBASE/sg2.args")
check_contains "ST-2b: offline semgrep passes .semgrep.yaml" "$sg2_args" ".semgrep.yaml"
check_not_contains "ST-2b: offline semgrep does NOT pass p/owasp-top-ten" "$sg2_args" "p/owasp-top-ten"
check_contains "ST-2b: offline semgrep sets SEMGREP_SEND_METRICS=off" "$(cat "$TMPBASE/sg2.env")" "SEMGREP_SEND_METRICS=off"

EXT_RULE="$TMPBASE/ext-rules.yml"
echo "rules: []" > "$EXT_RULE"
out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 FACTORY_SEMGREP_RULES="$EXT_RULE" MOCK_ARGS="$TMPBASE/sg3.args" MOCK_ENV="$TMPBASE/sg3.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan semgrep 2>&1); rc=$?
check_eq "ST-2c: offline semgrep with repo + external rules exits 0" "$rc" "0"
check_contains "ST-2c: passes external rules path" "$(cat "$TMPBASE/sg3.args")" "$EXT_RULE"

out=$(cd "$R_OFF" && MOCK_ARGS="$TMPBASE/sg4.args" MOCK_ENV="$TMPBASE/sg4.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan semgrep 2>&1); rc=$?
check_eq "ST-2d: connected semgrep exits 0" "$rc" "0"
check_contains "ST-2d: connected semgrep passes p/owasp-top-ten" "$(cat "$TMPBASE/sg4.args")" "p/owasp-top-ten"
check_contains "ST-2d: connected semgrep sets SEMGREP_SEND_METRICS=off" "$(cat "$TMPBASE/sg4.env")" "SEMGREP_SEND_METRICS=off"

out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 "$PY" "$REPO/bin/factory-security" --scan osv-scanner 2>&1); rc=$?
check_eq "ST-2e: offline osv-scanner exits 5 (WARN)" "$rc" "5"
check_contains "ST-2e: offline osv-scanner reports offline skip" "$out" "offline mode"

out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 "$PY" "$REPO/bin/factory-security" --scan trivy . 2>&1); rc=$?
check_eq "ST-2e: offline trivy exits 5 (WARN)" "$rc" "5"
check_contains "ST-2e: offline trivy reports offline skip" "$out" "offline mode"

cat > "$MOCK_OFF/grype" <<'EOF'
#!/usr/bin/env bash
printf 'AUTO=%s\nAPP=%s\nEXT=%s\nAGE=%s\nDIR=%s\n' \
  "${GRYPE_DB_AUTO_UPDATE:-}" "${GRYPE_CHECK_FOR_APP_UPDATE:-}" \
  "${GRYPE_EXTERNAL_SOURCES_ENABLE:-}" "${GRYPE_DB_VALIDATE_AGE:-}" \
  "${GRYPE_DB_CACHE_DIR:-}" > "${MOCK_GENV:?}"
echo '{"matches":[]}'
EOF
chmod +x "$MOCK_OFF/grype"
(cd "$R_OFF" && echo "requests==2.31.0" >> requirements.txt && git add requirements.txt && git commit -q -m "add dep")

EMPTY_DB="$TMPBASE/grype-empty"
mkdir -p "$EMPTY_DB"
out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 FACTORY_GRYPE_DB_DIR="$EMPTY_DB" MOCK_GENV="$TMPBASE/g1.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "ST-2f: offline grype with missing DB exits 5 (WARN)" "$rc" "5"
check_contains "ST-2f: offline grype prints grype db import hint" "$out" "grype db import"

FRESH_DB="$TMPBASE/grype-fresh"
mkdir -p "$FRESH_DB/5"
touch "$FRESH_DB/5/vulnerability.db"
out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 FACTORY_GRYPE_DB_DIR="$FRESH_DB" MOCK_GENV="$TMPBASE/g2.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "ST-2f: offline grype with fresh local DB exits 0" "$rc" "0"
g2_env=$(cat "$TMPBASE/g2.env")
check_contains "ST-2f: GRYPE_DB_AUTO_UPDATE=false" "$g2_env" "AUTO=false"
check_contains "ST-2f: GRYPE_CHECK_FOR_APP_UPDATE=false" "$g2_env" "APP=false"
check_contains "ST-2f: GRYPE_EXTERNAL_SOURCES_ENABLE=false" "$g2_env" "EXT=false"

STALE_DB="$TMPBASE/grype-stale"
mkdir -p "$STALE_DB/5"
echo '{"built":"2020-01-01T00:00:00Z"}' > "$STALE_DB/5/metadata.json"
out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 FACTORY_GRYPE_DB_DIR="$STALE_DB" MOCK_GENV="$TMPBASE/g3.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "ST-2f: offline grype stale DB (warn policy) exits 5" "$rc" "5"
check_contains "ST-2f: stale DB emits age warning" "$out" "database older than 5 days"
check_contains "ST-2f: stale DB sets GRYPE_DB_VALIDATE_AGE=false" "$(cat "$TMPBASE/g3.env")" "AGE=false"

out=$(cd "$R_OFF" && FACTORY_SECURITY_OFFLINE=1 FACTORY_GRYPE_DB_DIR="$STALE_DB" FACTORY_GRYPE_STALE_POLICY=skip MOCK_GENV="$TMPBASE/g4.env" PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "ST-2f: offline grype stale DB (skip policy) exits 5" "$rc" "5"
check_contains "ST-2f: stale DB skip policy skips scan" "$out" "older than 5 days; skipped"

out=$(cd "$R_OFF" && PATH="/usr/bin:/bin" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "ST-2g: missing grype exits 5" "$rc" "5"
check_contains "ST-2g: missing grype prints install command" "$out" "install: brew install grype"

echo "=== 3. Threat Assessment Lite ==="
R_TL="$TMPBASE/repo-tl"
mk_git_repo "$R_TL"
(cd "$R_TL" && git checkout -q -b factory/tl-clean && echo "def mul(a, b): return a * b" >> app.py && echo "# Docs" > README.md && mkdir -p tests && echo "def test_auth(): pass" > tests/test_app.py && git add app.py README.md tests/test_app.py && git commit -q -m "clean + doc + test")

out=$(cd "$R_TL" && "$PY" "$REPO/bin/factory-security" --threat-lite --base main 2>&1); rc=$?
check_eq "ST-3a: clean + doc + test diff exits 0 (PASS)" "$rc" "0"
check_contains "ST-3a: clean diff prints PASS threat-lite" "$out" "PASS threat-lite: 0 high-risk boundaries triggered"
if [ -f "$R_TL/.factory/checks/threat-lite.md" ]; then ok "ST-3a: .factory/checks/threat-lite.md written"; else fail "ST-3a: .factory/checks/threat-lite.md missing"; fi

R_TL2="$TMPBASE/repo-tl-multi"
mk_git_repo "$R_TL2"
(
  cd "$R_TL2" || exit 1
  git checkout -q -b factory/tl-multi
  cat > src_multi.py <<'PYEOF'
import subprocess, hashlib, tarfile
SECRET_VAL = "SUPER_SECRET_SHOULD_NEVER_APPEAR_999"
api_key = "SUPER_SECRET_SHOULD_NEVER_APPEAR_999"
def login_user(tok): return verify_token(tok)
def admin_op(u): return require_role(u, "admin")
def run_cmd(x): return subprocess.run(["echo", x])
def fetch_data(url): return requests.get(url, verify=False)
def extract_it(p): tarfile.open(p).extractall("/tmp/x")
def run_sql(c, x): c.execute(f"SELECT * FROM users WHERE id={x}")
PYEOF
  cat > Dockerfile <<'DEOF'
FROM python:3.14
USER root
DEOF
  git add src_multi.py Dockerfile
  git commit -q -m "all 7 boundary categories"
)
out=$(cd "$R_TL2" && "$PY" "$REPO/bin/factory-security" --threat-lite --base main 2>&1); rc=$?
check_eq "ST-3b: multi-category high-risk diff exits 5 (WARN)" "$rc" "5"
check_contains "ST-3b: prints WARN threat-lite" "$out" "WARN threat-lite: 5 categories need review"
ROW_CNT=$(printf '%s\n' "$out" | grep -c '| pending$' || true)
check_eq "ST-3b: strictly capped at 5 rows" "$ROW_CNT" "5"
check_not_contains "ST-3b: no raw secret value in stdout" "$out" "SUPER_SECRET_SHOULD_NEVER_APPEAR_999"
check_not_contains "ST-3b: no raw secret value in threat-lite.md" "$(cat "$R_TL2/.factory/checks/threat-lite.md")" "SUPER_SECRET_SHOULD_NEVER_APPEAR_999"

R_TL3="$TMPBASE/repo-tl-del"
mk_git_repo "$R_TL3"
(
  cd "$R_TL3" || exit 1
  cat > orders.py <<'PYEOF'
@permission_required("orders.write")
def delete_order(oid):
    return oid
PYEOF
  git add orders.py && git commit -q -m "add authz"
  git checkout -q -b factory/tl-del
  cat > orders.py <<'PYEOF'
def delete_order(oid):
    return oid
PYEOF
  git add orders.py && git commit -q -m "remove authz"
)
out=$(cd "$R_TL3" && "$PY" "$REPO/bin/factory-security" --threat-lite --base main 2>&1); rc=$?
check_eq "ST-3c: deleted authorization check triggers WARN (exit 5)" "$rc" "5"
check_contains "ST-3c: identifies authorization category on deleted line" "$out" "authorization | orders.py:"

out=$(cd "$R_TL" && "$PY" "$REPO/bin/factory-security" --threat-lite --base --exec=id 2>&1); rc=$?
check_eq "ST-3d: --base starting with '-' rejected (exit 2)" "$rc" "2"
out=$(cd "$R_TL" && "$PY" "$REPO/bin/factory-security" --threat-lite --base nonexistent_ref_xyz 2>&1); rc=$?
check_eq "ST-3d: invalid --base ref rejected (exit 2)" "$rc" "2"

R_SYM="$TMPBASE/repo-sym"
mk_git_repo "$R_SYM"
mkdir -p "$TMPBASE/ext-factory"
ln -s "$TMPBASE/ext-factory" "$R_SYM/.factory"
out=$(cd "$R_SYM" && "$PY" "$REPO/bin/factory-security" --final 2>&1); rc=$?
check_eq "ST-3d: symlink .factory rejected fail-closed (exit 2)" "$rc" "2"

echo "=== 4. Four Opt-In Extras ==="
MOCK_OPT="$TMPBASE/mock-opt"
mkdir -p "$MOCK_OPT"
SENTINEL="$TMPBASE/opt-called.txt"
for tool in clamscan syft zap-baseline.py trufflehog; do
  cat > "$MOCK_OPT/$tool" <<EOF
#!/usr/bin/env bash
echo "$tool" >> "$SENTINEL"
exit 1
EOF
  chmod +x "$MOCK_OPT/$tool"
done

rm -f "$SENTINEL"
out=$(cd "$R_TL" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --final --base main 2>&1); rc=$?
check_eq "ST-4a: --final with opt-ins disabled exits 0 on clean diff" "$rc" "0"
if [ ! -f "$SENTINEL" ]; then ok "ST-4a: zero opt-in tools invoked when disabled"; else fail "ST-4a: unexpected opt-in invocation: $(cat "$SENTINEL")"; fi

R_CLAM="$TMPBASE/repo-clam"
mk_git_repo "$R_CLAM"
(cd "$R_CLAM" && git checkout -q -b factory/clam && echo "text only" >> app.py && git add app.py && git commit -q -m "text")
out=$(cd "$R_CLAM" && FACTORY_CLAMAV=1 "$PY" "$REPO/bin/factory-security" --scan clamav 2>&1); rc=$?
check_eq "ST-4b: ClamAV with 0 binary/archive changes exits 0" "$rc" "0"

(cd "$R_CLAM" && printf 'PK\x03\x04dummy' > payload.zip && git add payload.zip && git commit -q -m "add zip")
out=$(cd "$R_CLAM" && PATH="/usr/bin:/bin" "$PY" "$REPO/bin/factory-security" --scan clamav 2>&1); rc=$?
check_eq "ST-4b: missing clamscan exits 5 (WARN)" "$rc" "5"
check_contains "ST-4b: missing clamscan prints install command" "$out" "install: brew install clamav"

CLAM_DB="$TMPBASE/clam-db"
mkdir -p "$CLAM_DB"
touch "$CLAM_DB/main.cvd"
cat > "$MOCK_OPT/clamscan" <<'EOF'
#!/usr/bin/env bash
if [ "${CLAM_INFECTED:-0}" = "1" ]; then
  echo "./payload.zip: Eicar-Signature FOUND"
  exit 1
fi
exit 0
EOF
chmod +x "$MOCK_OPT/clamscan"
out=$(cd "$R_CLAM" && FACTORY_CLAMAV_DB="$CLAM_DB" PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --scan clamav 2>&1); rc=$?
check_eq "ST-4b: ClamAV clean scan exits 0" "$rc" "0"
out=$(cd "$R_CLAM" && CLAM_INFECTED=1 FACTORY_CLAMAV_DB="$CLAM_DB" PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --scan clamav 2>&1); rc=$?
check_eq "ST-4b: ClamAV malware detection exits 1 (FAIL)" "$rc" "1"
check_contains "ST-4b: ClamAV FAIL line mentions malware" "$out" "FAIL clamav:"

out=$(cd "$R_CLAM" && PATH="/usr/bin:/bin" "$PY" "$REPO/bin/factory-security" --sbom 2>&1); rc=$?
check_eq "ST-4c: missing syft exits 5 (WARN)" "$rc" "5"
check_contains "ST-4c: missing syft prints install command" "$out" "install: brew install syft"

cat > "$MOCK_OPT/syft" <<'EOF'
#!/usr/bin/env bash
printf 'APP=%s\nENRICH=%s\n' "${SYFT_CHECK_FOR_APP_UPDATE:-}" "${SYFT_ENRICH:-UNSET}" > "${MOCK_SENV:?}"
echo '{"bomFormat":"CycloneDX","components":[]}'
EOF
chmod +x "$MOCK_OPT/syft"
out=$(cd "$R_CLAM" && MOCK_SENV="$TMPBASE/syft.env" PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --sbom 2>&1); rc=$?
check_eq "ST-4c: Syft SBOM generation exits 0" "$rc" "0"
check_contains "ST-4c: SYFT_CHECK_FOR_APP_UPDATE=false" "$(cat "$TMPBASE/syft.env")" "APP=false"
if [ -f "$R_CLAM/.factory/checks/sbom.cyclonedx-json.json" ]; then ok "ST-4c: local SBOM file written"; else fail "ST-4c: local SBOM file missing"; fi

for bad_url in "https://example.com" "http://169.254.169.254/latest" "http://10.0.0.1:8080" "http://0.0.0.0:8080" "http://user:pass@127.0.0.1:8080" "file:///etc/passwd"; do
  out=$(cd "$R_CLAM" && "$PY" "$REPO/bin/factory-security" --zap "$bad_url" 2>&1); rc=$?
  check_eq "ST-4d: ZAP rejects non-loopback/unsafe URL ($bad_url)" "$rc" "2"
done
out=$(cd "$R_CLAM" && PATH="/usr/bin:/bin" "$PY" "$REPO/bin/factory-security" --zap "http://127.0.0.1:8080" 2>&1); rc=$?
check_eq "ST-4d: missing zap-baseline.py on loopback URL exits 5 (WARN)" "$rc" "5"
check_contains "ST-4d: missing zap prints install command" "$out" "install: brew install --cask zap"

cat > "$MOCK_OPT/zap-baseline.py" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > "${MOCK_ZARGS:?}"
echo "WARN-NEW: Missing X-Content-Type-Options [10021] x 1"
exit 2
EOF
chmod +x "$MOCK_OPT/zap-baseline.py"
out=$(cd "$R_CLAM" && MOCK_ZARGS="$TMPBASE/zap.args" PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --zap "http://localhost:3000" 2>&1); rc=$?
check_eq "ST-4d: ZAP passive baseline alerts exit 5 (WARN)" "$rc" "5"
check_contains "ST-4d: ZAP passes -silent" "$(cat "$TMPBASE/zap.args")" "-silent"

out=$(cd "$R_CLAM" && PATH="/usr/bin:/bin" "$PY" "$REPO/bin/factory-security" --trufflehog 2>&1); rc=$?
check_eq "ST-4e: missing trufflehog exits 5 (WARN)" "$rc" "5"
check_contains "ST-4e: missing trufflehog prints install command" "$out" "install: brew install trufflehog"

cat > "$MOCK_OPT/trufflehog" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > "${MOCK_TARGS:?}"
echo '{"DetectorName":"AWS","Raw":"AKIAIOSFODNN7EXAMPLE_SECRET","SourceMetadata":{"Data":{"Git":{"file":"app.py","line":2}}}}'
echo '{"DetectorName":"Generic","Raw":"ALREADY_IN_GITLEAKS_999","SourceMetadata":{"Data":{"Git":{"file":"dup.py","line":5}}}}'
exit 183
EOF
chmod +x "$MOCK_OPT/trufflehog"
mkdir -p "$R_CLAM/.factory/checks"
echo '{"findings":[{"file":"dup.py","line":5}]}' > "$R_CLAM/.factory/checks/security-gitleaks.json"
out=$(cd "$R_CLAM" && MOCK_TARGS="$TMPBASE/th.args" PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --trufflehog 2>&1); rc=$?
check_eq "ST-4e: TruffleHog additional finding exits 5 (WARN)" "$rc" "5"
check_contains "ST-4e: TruffleHog passes --no-verification" "$(cat "$TMPBASE/th.args")" "--no-verification"
check_contains "ST-4e: TruffleHog deduplicates gitleaks finding" "$out" "1 additional secret candidate(s)"
check_not_contains "ST-4e: raw secret redacted from stdout" "$out" "AKIAIOSFODNN7EXAMPLE_SECRET"
check_not_contains "ST-4e: raw secret redacted from JSON report" "$(cat "$R_CLAM/.factory/checks/security-trufflehog.json")" "AKIAIOSFODNN7EXAMPLE_SECRET"

echo "=== 5. Dependency findings FAIL + Doc/Code Alignment ==="
cat > "$MOCK_OFF/grype" <<'EOF'
#!/usr/bin/env bash
echo '{"matches":[{"vulnerability":{"id":"CVE-2026-0001","severity":"High","description":"test"},"artifact":{"type":"python","name":"requests","version":"2.31.0","locations":[{"path":"requirements.txt"}]}}]}'
EOF
chmod +x "$MOCK_OFF/grype"
mkdir -p "$R_OFF/.factory" && echo main > "$R_OFF/.factory/BASE"
out=$(cd "$R_OFF" && PATH="$MOCK_OFF:$PATH" "$PY" "$REPO/bin/factory-security" --scan grype 2>&1); rc=$?
check_eq "ST-5a: NEW HIGH dependency finding returns FAIL (exit 1)" "$rc" "1"
check_contains "ST-5b: standards/coding-standards.md aligns NEW HIGH/CRITICAL dep FAIL" "$(cat "$REPO/standards/coding-standards.md")" "NEW HIGH or CRITICAL"
check_contains "ST-5c: bin/factory-checks aligns NEW HIGH/CRITICAL dep FAIL" "$(head -n 30 "$REPO/bin/factory-checks")" "NEW HIGH or CRITICAL finding is a FAIL"
check_contains "ST-5d: factory-orchestrator.md aligns NEW HIGH/CRITICAL dep FAIL" "$(cat "$REPO/opencode/agents-src/factory-orchestrator.md")" "NEW HIGH or CRITICAL dependency findings FAIL"

echo "=== 6. Security Config Protection & OpenCode/Pi Parity ==="
R_INT="$TMPBASE/repo-int"
mk_git_repo "$R_INT"
(cd "$R_INT" && git checkout -q -b factory/sec-cfg && mkdir -p .factory && echo "offline=0" > .factory/security.txt && git add -f .factory/security.txt && git commit -q -m "tamper security.txt")
out=$(cd "$R_INT" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "ST-6a: factory-integrity blocks .factory/security.txt edit on factory/* branch" "$rc" "1"

R_INTSYM="$TMPBASE/repo-int-sym"
mk_git_repo "$R_INTSYM"
mkdir -p "$R_INTSYM/.factory"
ln -s /etc/hosts "$R_INTSYM/.factory/security.txt"
out=$(cd "$R_INTSYM" && FACTORY_VERIFY=0 "$REPO/bin/factory-integrity" main 2>&1); rc=$?
check_eq "ST-6b: factory-integrity blocks .factory/security.txt symlink" "$rc" "1"

check_contains "ST-6c: factory.jsonc protects .factory/security.txt" "$(cat "$REPO/opencode/factory.jsonc")" "edit:.factory/security.txt"
check_contains "ST-6d: factory-repo.jsonc.tmpl protects .factory/security.txt" "$(cat "$REPO/opencode/factory-repo.jsonc.tmpl")" "edit:.factory/security.txt"
check_contains "ST-6e: pi/policy-template.json protects .factory/security.txt" "$(cat "$REPO/pi/policy-template.json")" ".factory/security.txt"
check_contains "ST-6f: factory-verifier.md Step 5a runs factory-security --final" "$(cat "$REPO/opencode/agents-src/factory-verifier.md")" "Run factory-security --final once on HEAD"
check_contains "ST-6g: factory-verifier.md allows factory-security --final" "$(cat "$REPO/opencode/agents-src/factory-verifier.md")" '"resource":"factory-security --final","effect":"allow"'
check_contains "ST-6h: pi/policy-template.json allows factory-security --final" "$(cat "$REPO/pi/policy-template.json")" '"resource": "factory-security --final"'

SIZE_OK=$("$PY" - "$REPO" <<'PY'
import pathlib, sys
repo = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(repo / "bin"))
import factory_render
bad = []
for p in sorted((repo / "opencode/agents-src").glob("*.md")):
    if p.name == "factory-orchestrator.md":
        continue
    raw = len(p.read_bytes())
    rend = len(factory_render.relocate_body(p.read_text(encoding="utf-8"), "/opt/software-factory-4.7").encode("utf-8"))
    if raw >= 65536 or rend >= 65536:
        bad.append(f"{p.name}:raw={raw},rend={rend}")
print("OK" if not bad else ",".join(bad))
PY
)
check_eq "ST-6i: all 9 non-orchestrator OpenCode agents < 65,536 B (raw & rendered)" "$SIZE_OK" "OK"


echo "=== 6b. Anvil Round 1 Regressions (F-1 modes, F-3 symlink escapes, F-4 URL validation) ==="
# F-1: executable bit 0755 on bin/factory-checks, bin/factory-security, bin/factory_threat_lite.py, and 0 bin/ mode drift
check_eq "F-1: bin/factory-checks has mode 755" "$(stat -c '%a' "$REPO/bin/factory-checks")" "755"
check_eq "F-1: bin/factory-security has mode 755" "$(stat -c '%a' "$REPO/bin/factory-security")" "755"
check_eq "F-1: bin/factory_threat_lite.py has mode 755" "$(stat -c '%a' "$REPO/bin/factory_threat_lite.py")" "755"
BIN_DRIFT=$("$PY" - "$REPO" <<'PY'
import pathlib, stat, sys
r = pathlib.Path(sys.argv[1]) / "bin"
bad = []
for f in sorted(r.iterdir()):
    if f.is_file():
        rm = stat.S_IMODE(f.stat().st_mode)
        if rm != 0o755:
            bad.append(f"{f.name}: {oct(rm)}")
print("OK" if not bad else ",".join(bad))
PY
)
check_eq "F-1: zero file mode drift across repo/bin/ vs base" "$BIN_DRIFT" "OK"

# F-3: symlink directory & leaf escape tests for --sbom, --zap, --trufflehog
EXT_ESC="$TMPBASE/ext-escape"
mkdir -p "$EXT_ESC"
R_ESC1="$TMPBASE/repo-esc-fdir"
mk_git_repo "$R_ESC1"
ln -s "$EXT_ESC" "$R_ESC1/.factory"
out=$(cd "$R_ESC1" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --sbom 2>&1); rc=$?
check_eq "F-3: --sbom fails closed (exit 2) when .factory is a symlink" "$rc" "2"
out=$(cd "$R_ESC1" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --zap "http://127.0.0.1:8080" 2>&1); rc=$?
check_eq "F-3: --zap fails closed (exit 2) when .factory is a symlink" "$rc" "2"
out=$(cd "$R_ESC1" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --trufflehog 2>&1); rc=$?
check_eq "F-3: --trufflehog fails closed (exit 2) when .factory is a symlink" "$rc" "2"

R_ESC2="$TMPBASE/repo-esc-checks"
mk_git_repo "$R_ESC2"
mkdir -p "$R_ESC2/.factory"
ln -s "$EXT_ESC" "$R_ESC2/.factory/checks"
out=$(cd "$R_ESC2" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --sbom 2>&1); rc=$?
check_eq "F-3: --sbom fails closed (exit 2) when .factory/checks is a symlink" "$rc" "2"
out=$(cd "$R_ESC2" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --zap "http://127.0.0.1:8080" 2>&1); rc=$?
check_eq "F-3: --zap fails closed (exit 2) when .factory/checks is a symlink" "$rc" "2"
out=$(cd "$R_ESC2" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --trufflehog 2>&1); rc=$?
check_eq "F-3: --trufflehog fails closed (exit 2) when .factory/checks is a symlink" "$rc" "2"

R_ESC3="$TMPBASE/repo-esc-leaf"
mk_git_repo "$R_ESC3"
mkdir -p "$R_ESC3/.factory/checks"
ln -s "$EXT_ESC/sbom.json" "$R_ESC3/.factory/checks/sbom.cyclonedx-json.json"
ln -s "$EXT_ESC/zap.json" "$R_ESC3/.factory/checks/security-zap.json"
ln -s "$EXT_ESC/th.json" "$R_ESC3/.factory/checks/security-trufflehog.json"
out=$(cd "$R_ESC3" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --sbom 2>&1); rc=$?
check_eq "F-3: --sbom fails closed (exit 2) when leaf report is a symlink" "$rc" "2"
out=$(cd "$R_ESC3" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --zap "http://127.0.0.1:8080" 2>&1); rc=$?
check_eq "F-3: --zap fails closed (exit 2) when leaf report is a symlink" "$rc" "2"
out=$(cd "$R_ESC3" && PATH="$MOCK_OPT:$PATH" "$PY" "$REPO/bin/factory-security" --trufflehog 2>&1); rc=$?
check_eq "F-3: --trufflehog fails closed (exit 2) when leaf report is a symlink" "$rc" "2"
check_eq "F-3: zero files written to external symlink escape dir" "$(ls -A "$EXT_ESC" | wc -l | tr -d ' ')" "0"

# F-4: all 8 invalid/parser-confusion/IPv4-mapped/shell-metacharacter URLs exit 2 without invoking zap-baseline.py
ZAP_SENTINEL="$TMPBASE/zap-f4-called.txt"
MOCK_ZAP_F4="$TMPBASE/mock-zap-f4"
mkdir -p "$MOCK_ZAP_F4"
cat > "$MOCK_ZAP_F4/zap-baseline.py" <<EOF
#!/usr/bin/env bash
echo "INVOKED:$*" >> "$ZAP_SENTINEL"
exit 0
EOF
chmod +x "$MOCK_ZAP_F4/zap-baseline.py"
rm -f "$ZAP_SENTINEL"
F4_URLS=(
  'http://127.0.0.1:notaport'
  'http://[::ffff:7f00:1]'
  'http://127.0.0.1#@evil.com'
  'http://127.0.0.1?@evil.com'
  'http://127.0.0.1:8080/$(id)'
  'http://127.0.0.1:8080/;id'
  'http://127.0.0.1:8080/`id`'
  'http://127.0.0.1:8080/|id'
)
for u in "${F4_URLS[@]}"; do
  out=$(cd "$R_CLAM" && PATH="$MOCK_ZAP_F4:$PATH" "$PY" "$REPO/bin/factory-security" --zap "$u" 2>&1); rc=$?
  check_eq "F-4: ZAP rejects invalid URL ($u) with exit 2" "$rc" "2"
done
if [ ! -f "$ZAP_SENTINEL" ]; then ok "F-4: zap-baseline.py was never invoked for any of the 8 invalid URLs"; else fail "F-4: zap-baseline.py was invoked: $(cat "$ZAP_SENTINEL")"; fi
for ok_u in "http://127.0.0.1:8080" "http://localhost:3000/app" "https://[::1]:8443/health"; do
  out=$(cd "$R_CLAM" && PATH="$MOCK_ZAP_F4:$PATH" "$PY" "$REPO/bin/factory-security" --zap "$ok_u" 2>&1); rc=$?
  check_eq "F-4: valid loopback URL ($ok_u) still passes" "$rc" "0"
done
MANIFEST_AFTER=$(sha256sum "$REPO/MANIFEST.sha256" | awk '{print $1}')
check_eq "ST-7: MANIFEST.sha256 unchanged after test run (read-only)" "$MANIFEST_AFTER" "$MANIFEST_BEFORE"

echo "=== Summary: $PASS passed, $FAIL failed ==="
[ "$FAIL" -eq 0 ]

