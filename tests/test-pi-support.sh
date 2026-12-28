#!/bin/bash
# Comprehensive test suite for Software Factory 4.7 Pi runtime support and security parity.
set -eu
export PYTHONDONTWRITEBYTECODE=1

ROOT="${FACTORY_TEST_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
if [ -d "$ROOT/repo" ]; then REPO="$ROOT/repo"; else REPO="$ROOT"; fi
PASS=0
FAIL=0

pass() { PASS=$((PASS + 1)); echo "  PASS: $1"; }
fail() { FAIL=$((FAIL + 1)); echo "  FAIL: $1" >&2; }
assert_eq() {
  if [ "$1" = "$2" ]; then pass "$3"; else fail "$3 (got '$1', expected '$2')"; fi
}
assert_contains() {
  if printf '%s' "$1" | grep -qF -- "$2"; then pass "$3"; else fail "$3 (missing '$2')"; fi
}

TMP=$(mktemp -d -t sf47-pi-test.XXXXXX)
trap 'rm -rf "$TMP"' EXIT

echo "=== 1. Generator, Policy Template, and MANIFEST Read-Only Check ==="
(cd "$REPO" && sha256sum -c MANIFEST.sha256 >/dev/null 2>&1) && pass "MANIFEST.sha256 verifies read-only" || fail "MANIFEST.sha256 mismatch"

PY_PARITY=$(python3.14 - "$REPO" <<'PY'
import json, os, pathlib, sys
repo = pathlib.Path(sys.argv[1])
os.chdir(repo)
sys.path.insert(0, str(repo / "tools"))
import gen, gen_pi
expected = gen_pi.build_policy_template(gen.cfg, gen.full_agent_frontmatter, gen.REN)
actual = json.loads((repo / "pi/policy-template.json").read_text(encoding="utf-8"))
assert expected == actual, "pi/policy-template.json out of sync with tools/gen_pi.py"
assert "codemode" in actual["blocked_tools"]
assert ".pi/*" in actual["edit_protected_control_plane"]
assert "*.factory/checks.txt" in actual["edit_protected_control_plane"]
assert len(actual["agents"]) == 10
for name, ag in actual["agents"].items():
    assert "codemode" not in ag["tools"], f"codemode in {name} tools"
print("PARITY_OK")
PY
)
assert_eq "$PY_PARITY" "PARITY_OK" "tools/gen_pi.py matches pi/policy-template.json (10 agents, no codemode)"

echo "=== 2. Node 24 Pure-TS Extension Security Parity (All 15 Controls + Pi Specifics) ==="
NODE_OUT=$(node - "$REPO" "$TMP" <<'MJS'
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const repo = process.argv[2];
const tmp = process.argv[3];
const extDir = path.join(repo, "pi", "extensions", "factory");

const policyMod = await import(path.join(extDir, "policy.ts"));
const pathGuardMod = await import(path.join(extDir, "path-guard.ts"));
const langMod = await import(path.join(extDir, "lang-context.ts"));
const subMod = await import(path.join(extDir, "subagent.ts"));
const indexMod = await import(path.join(extDir, "index.ts"));

const pol = JSON.parse(fs.readFileSync(path.join(repo, "pi", "policy-template.json"), "utf8"));
const ev = (ag, tool, input, rr) => policyMod.evaluateToolCall(pol, ag, tool, input, rr);

// SF46-C1: .factory/checks.txt & terminal-only approvals
assert.equal(ev("factory-builder", "edit", { path: ".factory/checks.txt" }).decision, "deny");
assert.equal(ev("factory-builder", "write", { path: ".factory/checks.txt" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "echo x >> .factory/checks.txt" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "factory-approve" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "factory-checks --approve-checks" }).decision, "deny");

// SF46-C2: read-only reviewer shell metacharacters + gate/checks/integrity chaining + normal builder pipes
for (const cmd of [
  "git diff ; id",
  "git diff && id",
  "git diff | cat",
  "git diff > /tmp/x",
  "git diff < /etc/passwd",
  "echo $HOME",
  "echo `id`",
  "git status\nid",
]) {
  assert.equal(ev("factory-reviewer", "bash", { command: cmd }).decision, "deny", "reviewer metachar: " + cmd);
  assert.equal(ev("factory-review-bugs", "bash", { command: cmd }).decision, "deny", "review-bugs metachar: " + cmd);
}
assert.equal(ev("factory-builder", "bash", { command: "pytest -q | tail -n 20" }).decision, "allow");
assert.equal(ev("factory-builder", "bash", { command: "pytest -q && echo ok" }).decision, "allow");
assert.equal(ev("factory-builder", "bash", { command: "factory-gate fast" }).decision, "allow");
assert.equal(ev("factory-builder", "bash", { command: "factory-gate fast && echo hi" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "factory-checks ; id" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "factory-integrity | cat" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "factory-gate full" }).decision, "deny");
assert.equal(ev("factory-verifier", "bash", { command: "factory-gate full" }).decision, "allow");

// SF46-H1 & SEC-2/SEC-3: semgrep protections (case-insensitive)
for (const p of [".semgrep.yml", ".semgrep.yaml", ".SEMGREP.YAML", ".Semgrep.yaml", ".semgrep/local.yml"]) {
  assert.equal(ev("factory-builder", "edit", { path: p }).decision, "deny", "semgrep deny: " + p);
}

// SF46-H2 & SF46-H4: edit_protected_control_plane vs edit_protected_repo + .pi/* + .env.*
for (const cp of [
  ".git/config",
  ".opencode/opencode.jsonc",
  ".pi/settings.json",
  ".factory/approved/rules.sha256",
  ".factory/protected-paths.txt",
  ".factory/checks.txt",
  ".env.production",
]) {
  assert.equal(ev("factory-builder", "edit", { path: cp }).decision, "deny", "cp builder: " + cp);
  assert.equal(ev("factory-builder-strong", "edit", { path: cp }).decision, "deny", "cp strong: " + cp);
}
assert.equal(ev("factory-builder", "edit", { path: ".gitlab-ci.yml" }).decision, "ask");
assert.equal(ev("factory-planner", "edit", { path: ".gitlab-ci.yml" }).decision, "deny");
assert.equal(ev("factory-reviewer", "edit", { path: ".gitlab-ci.yml" }).decision, "deny");

// SF46-H5: blocked env vars in bash
for (const v of ["FACTORY_MODELS_CMD", "_FACTORY_PATH_APPLIED", "FACTORY_HOOK", "FACTORY_STATE_FILE", "FACTORY_GATE_PENDING"]) {
  assert.equal(ev("factory-builder", "bash", { command: v + "=1 git status" }).decision, "deny", "env deny: " + v);
}

// SF46-M5: secret read denies & rg --no-ignore/--unrestricted vs rg --hidden
for (const sec of ["a.pem", "b.key", "id_rsa", "id_ed25519", "c.p12", "d.pfx", ".netrc", ".npmrc", ".pypirc"]) {
  assert.equal(ev("factory-builder", "read", { path: sec }).decision, "deny", "secret read: " + sec);
}
assert.equal(ev("factory-builder", "bash", { command: "rg --no-ignore secret" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "rg --unrestricted secret" }).decision, "deny");
assert.equal(ev("factory-builder", "bash", { command: "rg --hidden foo" }).decision, "allow");

// Pi-specific: codemode blocked & MCP blocked on read-only reviewers
assert.equal(ev("factory-builder", "codemode", {}).decision, "deny");
assert.equal(ev("factory-orchestrator", "codemode", {}).decision, "deny");
assert.equal(ev("factory-reviewer", "mcp__foo__bar", {}).decision, "deny");
assert.equal(ev("factory-review-rules", "chrome-devtools_click", {}).decision, "deny");

// path-guard.ts: strips blocked env vars and unsafe/repo-internal PATH entries
const fakeRepo = path.join(tmp, "fakerepo");
fs.mkdirSync(path.join(fakeRepo, ".git"), { recursive: true });
fs.mkdirSync(path.join(fakeRepo, "evilbin"), { recursive: true });
const cleanEnv = pathGuardMod.sanitizeEnv(
  {
    PATH: ".:./bin:relative/dir:" + path.join(fakeRepo, "evilbin") + ":/usr/bin:/bin",
    FACTORY_HOOK: "1",
    FACTORY_MODELS_CMD: "evil",
    _FACTORY_PATH_APPLIED: "1",
    FACTORY_STATE_FILE: "/tmp/x",
    FACTORY_GATE_PENDING: "1",
    KEEP_ME: "yes",
  },
  fakeRepo,
  path.join(tmp, "nocfg")
);
assert.equal(cleanEnv.FACTORY_HOOK, undefined);
assert.equal(cleanEnv.FACTORY_MODELS_CMD, undefined);
assert.equal(cleanEnv._FACTORY_PATH_APPLIED, undefined);
assert.equal(cleanEnv.KEEP_ME, "yes");
assert.ok(!cleanEnv.PATH.split(":").includes("."));
assert.ok(!cleanEnv.PATH.split(":").includes(path.join(fakeRepo, "evilbin")));
assert.ok(cleanEnv.PATH.split(":").includes("/usr/bin"));

// lang-context.ts: reads .factory/languages
fs.mkdirSync(path.join(fakeRepo, ".factory"), { recursive: true });
fs.writeFileSync(path.join(fakeRepo, ".factory", "languages"), "python\n");
const langText = langMod.loadLanguageContext(fakeRepo, repo);
assert.ok(typeof langText === "string");

// index.ts: fail-closed when !ctx.hasUI on ask decision
const fakeXdg = path.join(tmp, "xdg-idx");
fs.mkdirSync(path.join(fakeXdg, "factory", "rendered", "pi"), { recursive: true });
fs.writeFileSync(path.join(fakeXdg, "factory", "rendered", "pi", "policy.json"), JSON.stringify(pol));
process.env.XDG_CONFIG_HOME = fakeXdg;
process.env.FACTORY_PI_AGENT = "factory-builder";
const handlers = {};
indexMod.default({ on(evName, fn) { handlers[evName] = fn; }, registerTool() {} });
const askNoUi = await handlers.tool_call({ toolName: "edit", input: { path: ".gitlab-ci.yml" } }, { cwd: fakeRepo, hasUI: false });
assert.equal(askNoUi?.block, true, "fail-closed without UI");
const askDeclined = await handlers.tool_call({ toolName: "edit", input: { path: ".gitlab-ci.yml" } }, { cwd: fakeRepo, hasUI: true, ui: { confirm: async () => false } });
assert.equal(askDeclined?.block, true, "declined confirm blocks");
const askApproved = await handlers.tool_call({ toolName: "edit", input: { path: ".gitlab-ci.yml" } }, { cwd: fakeRepo, hasUI: true, ui: { confirm: async () => true } });
assert.equal(askApproved, undefined, "approved confirm allows once");

// subagent.ts: verifier family separation & builder-strong fail-closed without UI
assert.ok(subMod.checkVerifierFamilySeparation({ builder: "p/gemini-4-hydrogen", verifier: "p/gemini-4-neon" }) !== null);
assert.equal(subMod.checkVerifierFamilySeparation({ builder: "p/gemini-4-hydrogen", verifier: "p/gpt-5.6-luna" }), null);
const strongBlocked = await subMod.runSubagent({ agent: "factory-builder-strong", task: "do x", cfgDir: path.join(fakeXdg, "factory"), hasUI: false });
assert.equal(strongBlocked.ok, false);
assert.ok(strongBlocked.output.includes("fail-closed"));

console.log("NODE_PARITY_ALL_OK");
MJS
)
assert_eq "$NODE_OUT" "NODE_PARITY_ALL_OK" "All Node 24 pure-TS extension security parity & unit assertions pass"

echo "=== 3. Mock Pi CLI Tests (list-models, launcher, -ne refusal, factory-pi-run, parallel) ==="
MOCK_BIN="$TMP/mockbin"
mkdir -p "$MOCK_BIN"
cat > "$MOCK_BIN/pi" <<'EOF'
#!/bin/bash
if [ "${1:-}" = "--list-models" ]; then
  printf "provider  model  context  max-out  thinking  images\n"
  printf "google  gemini-4-hydrogen  1000000  65536  yes  yes\n"
  printf "openai  gpt-5.6-luna  400000  128000  yes  yes\n"
  exit 0
fi
printf '{"type":"assistant","text":"MOCK_PI_OK args=%s agent=%s rt=%s"}\n' "$*" "${FACTORY_PI_AGENT:-}" "${FACTORY_RUNTIME:-}"
EOF
chmod +x "$MOCK_BIN/pi"

DISC_OUT=$(PATH="$MOCK_BIN:$PATH" python3.14 "$REPO/bin/factory_models.py" discover --runtime pi --json)
assert_contains "$DISC_OUT" "google/gemini-4-hydrogen" "factory_models.py parses pi --list-models google model"
assert_contains "$DISC_OUT" "openai/gpt-5.6-luna" "factory_models.py parses pi --list-models openai model"

H1="$TMP/home1"
XDG1="$TMP/xdg1"
mkdir -p "$H1" "$XDG1/factory"
cat > "$XDG1/factory/models.json" <<'EOF'
{"agents":{"orchestrator":"google/gemini-4-hydrogen","planner":"google/gemini-4-neon","builder":"google/gemini-4-hydrogen","builder-strong":"google/gemini-4-hydrogen","verifier":"openai/gpt-5.6-luna","reviewer":"openai/gpt-5.6-luna","review-rules":"openai/gpt-5.6-luna","review-bugs":"openai/gpt-5.6-terra","review-history":"nvidia/nemotron-super-120b","review-score":"openai/gpt-5.6-luna","title":"amazon/nova-micro","compaction":"google/gemini-4-hydrogen"}}
EOF
cat > "$XDG1/factory/models-pi.json" <<'EOF'
{"agents":{"verifier":"openai-pi/gpt-5.6-luna"}}
EOF

HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$REPO/install" --runtime pi --yes --skip-lang-check >/dev/null
test -L "$H1/.pi/agent/extensions/factory" && pass "./install --runtime pi creates extension symlink" || fail "missing Pi extension symlink"
test "$(ls "$H1/.pi/agent/prompts/"factory*.md 2>/dev/null | wc -l)" -eq 20 && pass "./install --runtime pi creates 20 prompt symlinks" || fail "expected 20 Pi prompt symlinks"
assert_contains "$(cat "$XDG1/factory/rendered/pi/models.json")" "openai-pi/gpt-5.6-luna" "models-pi.json override applied to rendered/pi/models.json"

HOME="$H1" XDG_CONFIG_HOME="$XDG1" "$REPO/install" --check >/dev/null && pass "./install --check passes for --runtime pi" || fail "./install --check failed for --runtime pi"

TREPO="$TMP/target-repo"
mkdir -p "$TREPO"
git -C "$TREPO" init -q
git -C "$TREPO" config factory.main main
git -C "$TREPO" config user.email "t@example.com"
git -C "$TREPO" config user.name "T"
echo "hi" > "$TREPO/README"
git -C "$TREPO" add README && git -C "$TREPO" commit -q -m "init"

NE_RC=0
(cd "$TREPO" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" PATH="$MOCK_BIN:$PATH" "$REPO/bin/factory" --runtime pi --no-extensions >/dev/null 2>&1) || NE_RC=$?
assert_eq "$NE_RC" "2" "bin/factory --runtime pi refuses --no-extensions (exit 2)"

NE2_RC=0
(cd "$TREPO" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" PATH="$MOCK_BIN:$PATH" "$REPO/bin/factory" --runtime pi -ne >/dev/null 2>&1) || NE2_RC=$?
assert_eq "$NE2_RC" "2" "bin/factory --runtime pi refuses -ne (exit 2)"

LAUNCH_OUT=$(cd "$TREPO" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" PATH="$MOCK_BIN:$PATH" "$REPO/bin/factory" --runtime pi)
assert_contains "$LAUNCH_OUT" "MOCK_PI_OK" "bin/factory --runtime pi launches pi"
assert_contains "$LAUNCH_OUT" "agent=factory-orchestrator" "bin/factory sets FACTORY_PI_AGENT=factory-orchestrator"
assert_contains "$LAUNCH_OUT" "--extension $REPO/pi/extensions/factory" "bin/factory passes --extension"

PIRUN_OUT=$(cd "$TREPO" && HOME="$H1" XDG_CONFIG_HOME="$XDG1" PATH="$MOCK_BIN:$PATH" "$REPO/bin/factory-pi-run" --agent factory-builder "hello world")
assert_contains "$PIRUN_OUT" "MOCK_PI_OK" "bin/factory-pi-run invokes mock pi headless"
assert_contains "$PIRUN_OUT" "agent=factory-builder" "bin/factory-pi-run sets FACTORY_PI_AGENT=factory-builder"
assert_contains "$PIRUN_OUT" "--mode json -p --no-session" "bin/factory-pi-run uses --mode json -p --no-session"

SUB_OUT=$(PATH="$MOCK_BIN:$PATH" node - "$REPO" "$XDG1/factory" "$TREPO" <<'MJS'
import path from "node:path";
const subMod = await import(path.join(process.argv[2], "pi", "extensions", "factory", "subagent.ts"));
const res = await subMod.runSubagent({ agent: "factory-builder", task: "ping", cwd: process.argv[4], cfgDir: process.argv[3], piBin: "pi" });
if (!res.ok || !res.output.includes("MOCK_PI_OK")) { console.error("BAD:", res); process.exit(1); }
console.log("SUBAGENT_SPAWN_OK");
MJS
)
assert_eq "$SUB_OUT" "SUBAGENT_SPAWN_OK" "subagent.ts spawns isolated child pi --mode json -p --no-session"

echo "=== 4. Installer --runtime both, Auto-Detect, 4.6 Upgrade, and Uninstall ==="
cat > "$MOCK_BIN/opencode" <<'EOF'
#!/bin/bash
echo "mock opencode"
EOF
chmod +x "$MOCK_BIN/opencode"

H2="$TMP/home2"
XDG2="$TMP/xdg2"
mkdir -p "$H2" "$XDG2/factory"
cp "$XDG1/factory/models.json" "$XDG2/factory/models.json"
HOME="$H2" XDG_CONFIG_HOME="$XDG2" PATH="$MOCK_BIN:$PATH" "$REPO/install" --yes --skip-lang-check >/dev/null
RT2=$(cat "$XDG2/factory/runtime.json" | tr -d ' \n')
assert_eq "$RT2" '{"default":"opencode","runtimes":["opencode","pi"]}' "auto-detect with both binaries configures both with default opencode"
test -L "$XDG2/opencode/agents/factory-orchestrator.md" && pass "auto-detect both links OpenCode agents" || fail "missing OpenCode agent symlink"
test -L "$H2/.pi/agent/extensions/factory" && pass "auto-detect both links Pi extension" || fail "missing Pi extension symlink"
HOME="$H2" XDG_CONFIG_HOME="$XDG2" PATH="$MOCK_BIN:$PATH" "$REPO/install" --check >/dev/null && pass "./install --check passes for --runtime both" || fail "./install --check failed for --runtime both"

HOME="$H2" XDG_CONFIG_HOME="$XDG2" "$REPO/install" --remove >/dev/null
test ! -e "$H2/.pi/agent/extensions/factory" && pass "./install --remove removes Pi extension symlink" || fail "Pi extension symlink remained"
test ! -e "$XDG2/opencode/agents/factory-orchestrator.md" && pass "./install --remove removes OpenCode agent symlink" || fail "OpenCode agent symlink remained"

P_OUT=$(FACTORY_RUNTIME=pi FACTORY_PARALLEL_OWNER_PID="$$" python3.14 - "$REPO/bin/factory-parallel" <<'PY'
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("fp", sys.argv[1])
spec = importlib.util.spec_from_loader("fp", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
pid, start, kind = mod.owner(os.getpid())
assert pid == int(os.environ["FACTORY_PARALLEL_OWNER_PID"])
assert kind == "pi"
print("PARALLEL_PI_OK")
PY
)
assert_eq "$P_OUT" "PARALLEL_PI_OK" "factory-parallel recognizes FACTORY_PARALLEL_OWNER_PID for Pi"


echo "=== 5. Anvil Round 1 Regression Tests (PI-SEC-1 through PI-BUG-6) ==="
REG_OUT=$(PATH="$MOCK_BIN:$PATH" node - "$REPO" "$XDG1/factory" "$TREPO" "$TMP" <<'MJS'
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const repo = process.argv[2];
const cfgDir = process.argv[3];
const targetRepo = process.argv[4];
const tmp = process.argv[5];
const extDir = path.join(repo, "pi", "extensions", "factory");

const policyMod = await import(path.join(extDir, "policy.ts"));
const pathGuardMod = await import(path.join(extDir, "path-guard.ts"));
const subMod = await import(path.join(extDir, "subagent.ts"));
const indexMod = await import(path.join(extDir, "index.ts"));
const pol = JSON.parse(fs.readFileSync(path.join(cfgDir, "rendered", "pi", "policy.json"), "utf8"));

// PI-SEC-1: cwd escape in tool_call & factory_subagent / runSubagent fails closed
process.env.XDG_CONFIG_HOME = path.dirname(cfgDir);
process.env.FACTORY_PI_AGENT = "factory-builder";
const handlers = {};
let subTool = null;
indexMod.default({
  on(evName, fn) { handlers[evName] = fn; },
  registerTool(t) { subTool = t; },
});
const outsideDir = path.join(tmp, "outside-non-factory");
fs.mkdirSync(outsideDir, { recursive: true });
const escRes = await handlers.tool_call({ toolName: "bash", input: { command: "id" } }, { cwd: outsideDir, hasUI: false });
assert.equal(escRes?.block, true, "PI-SEC-1: tool_call with non-factory cwd must block");
const subEsc = await subMod.runSubagent({ agent: "factory-builder", task: "ping", cwd: outsideDir, cfgDir, piBin: "pi" });
assert.equal(subEsc.ok, false, "PI-SEC-1: runSubagent with non-factory cwd must fail closed");
assert.ok(subEsc.output.includes("fail-closed"));
const toolEsc = await subTool.execute("tc1", { agent: "factory-builder", task: "ping", cwd: outsideDir }, undefined, undefined, { cwd: targetRepo, hasUI: false });
assert.equal(toolEsc.isError, true, "PI-SEC-1: factory_subagent tool with non-factory cwd must fail closed");

// PI-SEC-2: CLI option injection via opts.task guarded by "--" (and leading "@" guarded)
const capBin = path.join(tmp, "capbin");
fs.mkdirSync(capBin, { recursive: true });
const capScript = path.join(capBin, "pi");
fs.writeFileSync(capScript, "#!/bin/bash\nprintf '%s\n' \"$@\" > \"" + path.join(tmp, "captured-args.txt") + "\"\nprintf '{\"type\":\"assistant\",\"text\":\"CAP_OK\"}\n'\n");
fs.chmodSync(capScript, 0o755);
const injRes = await subMod.runSubagent({ agent: "factory-builder", task: "--no-extensions", cwd: targetRepo, cfgDir, piBin: capScript });
assert.equal(injRes.ok, true);
const capArgs = fs.readFileSync(path.join(tmp, "captured-args.txt"), "utf8").trim().split("\n");
const ddIdx = capArgs.indexOf("--");
assert.ok(ddIdx > 0, "PI-SEC-2: -- end-of-options separator must be present");
assert.equal(capArgs[ddIdx + 1], "--no-extensions", "PI-SEC-2: task must appear strictly after --");
const atRes = await subMod.runSubagent({ agent: "factory-builder", task: "@/etc/passwd", cwd: targetRepo, cfgDir, piBin: capScript });
assert.equal(atRes.ok, true);
const capArgsAt = fs.readFileSync(path.join(tmp, "captured-args.txt"), "utf8").trim().split("\n");
assert.equal(capArgsAt[capArgsAt.indexOf("--") + 1], " @/etc/passwd", "PI-SEC-2: leading @ guarded after --");

// PI-SEC-3: 2+ level symlink traversal inside non-existent subdir still resolves into .git and returns deny
const symRepo = path.join(tmp, "sym-repo");
fs.mkdirSync(path.join(symRepo, ".git"), { recursive: true });
fs.symlinkSync(path.join(symRepo, ".git"), path.join(symRepo, "link_to_git"));
const symEval = policyMod.evaluateToolCall(pol, "factory-builder", "write", { path: "link_to_git/nonexistent_subdir/deep/evil" }, symRepo);
assert.equal(symEval.decision, "deny", "PI-SEC-3: 2+ level symlink traversal into .git must be denied");

// PI-SEC-4: all-unsafe PATH with missing path.sh falls back to "/usr/bin:/bin"
const allUnsafe = pathGuardMod.sanitizeEnv({ PATH: ".:./bin:rel:" + path.join(symRepo, "evilbin") }, symRepo, path.join(tmp, "no-such-cfg"));
assert.equal(allUnsafe.PATH, "/usr/bin:/bin", "PI-SEC-4: all-unsafe PATH must fall back to /usr/bin:/bin");

// PI-SEC-5: case-insensitive blocked_tools and MCP/devtools prefixes
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "CodeMode", {}).decision, "deny", "PI-SEC-5: CodeMode mixed-case denied");
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "CODEMODE", {}).decision, "deny", "PI-SEC-5: CODEMODE uppercase denied");
assert.equal(policyMod.evaluateToolCall(pol, "factory-reviewer", "MCP__foo__bar", {}).decision, "deny", "PI-SEC-5: MCP__ mixed-case denied");
assert.equal(policyMod.evaluateToolCall(pol, "factory-reviewer", "Chrome-DevTools_click", {}).decision, "deny", "PI-SEC-5: Chrome-DevTools_ mixed-case denied");

// PI-SEC-3b: dangling symlinks, chained dangling symlinks, and symlink loops fail closed
fs.symlinkSync(".git/nonexistent_target", path.join(symRepo, "link_broken_git"));
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "write", { path: "link_broken_git" }, symRepo).decision, "deny", "PI-SEC-3b: direct dangling symlink to .git denied");
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "edit", { path: "link_broken_git" }, symRepo).decision, "deny", "PI-SEC-3b: direct dangling symlink edit denied");
fs.symlinkSync(".pi/settings.json", path.join(symRepo, "link2"));
fs.symlinkSync("link2", path.join(symRepo, "link1"));
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "write", { path: "link1" }, symRepo).decision, "deny", "PI-SEC-3b: chained dangling symlink to .pi/settings.json denied");
fs.symlinkSync("loop_b", path.join(symRepo, "loop_a"));
fs.symlinkSync("loop_a", path.join(symRepo, "loop_b"));
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "write", { path: "loop_a" }, symRepo).decision, "deny", "PI-SEC-3b: symlink loop fails closed without crashing");
assert.equal(policyMod.evaluateToolCall(pol, "factory-builder", "write", { path: "loop_a/sub/file" }, symRepo).decision, "deny", "PI-SEC-3b: symlink loop with missing child fails closed");

console.log("PI_REG_NODE_OK");
MJS
)
assert_eq "$REG_OUT" "PI_REG_NODE_OK" "PI-SEC-1 through PI-SEC-5 behavioral regressions all pass"

# PI-BUG-6: parse_pi_models_table preserves provider on slash-models and skips noise/footer lines
BUG6_OUT=$(python3.14 - "$REPO/bin/factory_models.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("fm", sys.argv[1])
spec = importlib.util.spec_from_loader("fm", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
sample = """
Warning: stale cache refreshed
provider     model                    context  max-out  thinking  images
-----------  -----------------------  -------  -------  --------  ------
openrouter   anthropic/claude-3.5     200K     8K       no        yes
google       gemini-4-hydrogen        1000000  65536    yes       yes
openai       openai/gpt-5.6-luna      400k     128k     yes       no
Total: 3 models
two words
"""
got = mod.parse_pi_models_table(sample)
want = ["openrouter/anthropic/claude-3.5", "google/gemini-4-hydrogen", "openai/gpt-5.6-luna"]
assert got == want, f"got {got}, want {want}"
print("PI_BUG_6_OK")
PY
)
assert_eq "$BUG6_OUT" "PI_BUG_6_OK" "PI-BUG-6: parse_pi_models_table preserves provider on slash-models and rejects noise"

echo ""
echo "test-pi-support.sh: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
