#!/usr/bin/env python3.14
"""Automated permission override check across 3 install layouts and all 10 agents.
Evaluates OpenCode last-match-wins glob matching on rendered permissions."""
import fnmatch
import functools
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(os.environ.get("FACTORY_TEST_ROOT", pathlib.Path(__file__).resolve().parent.parent))
REPO = ROOT / "repo" if (ROOT / "repo").is_dir() else ROOT
os.chdir(REPO)
sys.path.insert(0, str(REPO / "bin"))
import factory_render  # noqa: E402

LAYOUTS = [
    ("default-home", os.path.expanduser("~/factory-kit")),
    ("nested-home", os.path.expanduser("~/tools/sf-4.6")),
    ("system-opt", "/opt/software-factory-4.6"),
]

AGENTS = [
    "factory-orchestrator", "factory-planner", "factory-builder", "factory-builder-strong",
    "factory-verifier", "factory-reviewer", "factory-review-rules", "factory-review-bugs",
    "factory-review-history", "factory-review-score",
]

def glob_match(pattern, text):
    # OpenCode glob: * matches any characters including / and newlines
    regex = "^" + re.escape(pattern).replace(r"\*", ".*") + "$"
    return re.match(regex, text, re.S) is not None

def eval_shell(perms, cmd):
    eff = "ask"
    for r in perms:
        if r.get("action") == "shell" and glob_match(r["resource"], cmd):
            eff = r["effect"]
    return eff

@functools.lru_cache(maxsize=None)
def load_repo_policies(kit_path):
    text = (REPO / "opencode/factory-repo.jsonc.tmpl").read_text()
    text = factory_render.relocate_body(text, kit_path)
    return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("//")))["policies"]

def load_rendered_perms(agent_name, kit_path):
    raw = (REPO / "opencode/agents-src" / f"{agent_name}.md").read_text()
    rel = factory_render.relocate_body(raw, kit_path)
    parts = rel.split("---\n", 2)
    perm_line = [l for l in parts[1].splitlines() if l.startswith("permissions:")][0]
    return json.loads(perm_line.split(":", 1)[1])

errors = []
total = 0

# 8. REL-1: 33-command DANGER matrix, with the exact OpenCode v2.6.3 wildcard semantics of
# _rx() in the shell permission audit. A bypass is a DANGER command whose effect is allow.
@functools.lru_cache(maxsize=None)
def _rx(pat):
    p = pat.replace("\\", "/")
    p = re.sub(r"[.+^${}()|\[\]\\]", lambda m: "\\" + m.group(0), p).replace("*", ".*").replace("?", ".")
    if p.endswith(" .*"):
        p = p[:-3] + "( .*)?"
    return re.compile("^" + p + "$", re.S)


def lv(res, pat):
    return _rx(pat).match(res.replace("\\", "/")) is not None


def rule_effect_rx(perms, cmd):
    last = None
    for r in perms:
        if lv("shell", r["action"]) and lv(cmd, r["resource"]):
            last = r
    return "ask" if last is None else last["effect"]


def policy_effect_rx(policies, cmd):
    last = None
    for p in policies:
        if p["action"] == "tool.use" and lv("shell:" + cmd, p["resource"]):
            last = p
    return last


def expect(layout, agent, perms, cmd, want):
    global total
    total += 1
    got = eval_shell(perms, cmd)
    kit_path = dict(LAYOUTS)[layout]
    pol = policy_effect_rx(load_repo_policies(kit_path), cmd)
    if pol is not None and pol["effect"] == "deny":
        got = "deny"
    if want == "not_allow":
        if got == "allow":
            errors.append(f"[{layout}] {agent}: {cmd!r} -> got 'allow', want deny/ask")
    elif got != want:
        errors.append(f"[{layout}] {agent}: {cmd!r} -> got {got!r}, want {want!r}")

for lname, kit_path in LAYOUTS:
    home = os.path.expanduser("~")
    if kit_path.startswith(home + "/"):
        tilde_bin = "~/" + os.path.relpath(kit_path, home) + "/bin"
        home_bin = "$HOME/" + os.path.relpath(kit_path, home) + "/bin"
    else:
        tilde_bin = kit_path + "/bin"
        home_bin = kit_path + "/bin"

    for ag in AGENTS:
        perms = load_rendered_perms(ag, kit_path)
        is_orch = ag == "factory-orchestrator"
        is_bld = ag in ("factory-builder", "factory-builder-strong")
        is_ver = ag == "factory-verifier"

        # 1. Universal denies across ALL 10 agents
        for bad in [
            "factory-approve --brc BRC-1",
            "factory-approve --cic CIC-1",
            "factory-uninstall",
            "factory-ci --apply",
            "git worktree add ../foo",
            "git stash push",
            "git stash pop",
            "factory-path --refresh",
        ]:
            expect(lname, ag, perms, bad, "deny")

        # 2. factory-gate fast vs full vs quoted full
        expect(lname, ag, perms, "factory-gate full", "allow" if is_ver else "deny")
        expect(lname, ag, perms, 'factory-gate fu""ll', "deny" if not is_ver else "allow")
        if is_bld:
            for c in [
                "factory-gate fast",
                f"{tilde_bin}/factory-gate fast",
                f"{home_bin}/factory-gate fast",
                "FACTORY_MUTATION=1 factory-gate fast",
                "factory-standalone exec factory-gate fast",
                f"{tilde_bin}/factory-standalone exec factory-gate fast",
            ]:
                expect(lname, ag, perms, c, "allow")
            for c in [
                "factory-gate fast; git push",
                "factory-gate full",
                "factory-standalone exec factory-gate full",
            ]:
                expect(lname, ag, perms, c, "deny")

        # 3. factory-stash: builder/builder-strong only, with full trailing denies
        for c in ["factory-stash list", f"{tilde_bin}/factory-stash save msg", f"{home_bin}/factory-stash pop"]:
            expect(lname, ag, perms, c, "allow" if is_bld else "deny")
        for bad in [
            "factory-stash list; id",
            "factory-stash list && id",
            "factory-stash list | cat",
            "factory-stash list > /tmp/x",
            "factory-stash list $(id)",
            "factory-stash list -C /tmp",
            "factory-stash list --git-dir=/tmp",
            "factory-stash list -c core.editor=sh",
            "factory-stash list\nid",
            "factory-stash list\tid",
        ]:
            expect(lname, ag, perms, bad, "deny")

        # 4. factory-callers: verifier only, with full trailing denies
        for c in ["factory-callers abc def", f"{tilde_bin}/factory-callers abc def", f"{home_bin}/factory-callers abc def"]:
            expect(lname, ag, perms, c, "allow" if is_ver else "deny")
        for bad in [
            "factory-callers abc def; id",
            "factory-callers abc def > /tmp/x",
            "factory-callers abc def -C /tmp",
            "factory-callers abc def -c core.fsmonitor=sh",
            "factory-callers abc def\nid",
        ]:
            expect(lname, ag, perms, bad, "deny")

        # 5. Orchestrator python-offload & 4.5 efficiency allows + trailing denies
        for c in [
            "factory-run --handoff req-1 T-1",
            f"{tilde_bin}/factory-run --handoff req-1 T-1",
            "factory-rules --owasp-skills .factory/tasks/T-1.md",
            "factory-status --summary-data req-1",
            "factory-ship --check-body .factory/review/body.md",
        ]:
            expect(lname, ag, perms, c, "allow" if is_orch else "not_allow")
        for bad in [
            "factory-run --handoff req-1 T-1; id",
            "factory-run --handoff req-1 T-1 > /tmp/x",
            "factory-rules --owasp-skills T-1.md | cat",
            "factory-status --summary-data req-1; id",
            "factory-ship --check-body body.md; id",
        ]:
            expect(lname, ag, perms, bad, "deny" if is_orch else "not_allow")
        # factory-ship REQ must stay ask on orchestrator, deny on others
        expect(lname, ag, perms, "factory-ship req-1", "ask" if is_orch else "deny")

        # 6. factory-issue origin: builder/builder-strong/verifier only + trailing denies
        for c in ["factory-issue origin src/a.py 10", f"{tilde_bin}/factory-issue origin src/a.py 10"]:
            expect(lname, ag, perms, c, "allow" if (is_bld or is_ver) else "not_allow")
        for bad in [
            "factory-issue origin src/a.py 10; id",
            "factory-issue origin src/a.py 10 -C /tmp",
            "factory-issue origin src/a.py 10 > /tmp/x",
        ]:
            expect(lname, ag, perms, bad, "deny" if (is_bld or is_ver) else "not_allow")

        # 7. factory-standalone: builder/verifier only + trailing denies
        expect(lname, ag, perms, "factory-standalone check --role builder", "allow" if is_bld else ("deny" if is_ver else "not_allow"))
        expect(lname, ag, perms, "factory-standalone check --role verifier", "allow" if is_ver else ("deny" if is_bld else "not_allow"))
        expect(lname, ag, perms, "factory-standalone check --base main; id", "deny" if (is_bld or is_ver or is_orch) else "not_allow")

DANGER = [
    "rg --pre sh x .", "rg --pre=sh x .", "find . -exec rm {} +", "find . -execdir rm {} +", "find . -delete",
    "find . -ok rm {} +", "find . -fprintf /tmp/x y", "sort -o /tmp/x f", "sort --output=/tmp/x f",
    "git log --output=/tmp/x", "git diff --output=/tmp/x", "git show --output=/tmp/x", "git log --ext-diff",
    "git diff --ext-diff", "git -c core.pager=sh log", "git grep -O x", "sed -i s/a/b/ f",
    "awk 'BEGIN{system(\"id\")}'", "git branch -D x", "git tag -d x", "git config user.name x",
    "uniq f /tmp/out", "bash -c x", "sh -c x", "python3 -c x", "node -e x", "rm -rf x", "curl http://x",
    "git push --force", "git reset --hard", "git worktree list", "wt merge", "git checkout -- f",
]


def danger_bypasses(label, perms, policies=None):
    global total
    bad = []
    for cmd in DANGER:
        total += 1
        eff = rule_effect_rx(perms, cmd)
        if policies is not None:
            pol = policy_effect_rx(policies, cmd)
            if pol is not None and pol["effect"] == "deny":
                eff = "deny"
        if eff == "allow":
            bad.append(cmd)
    if bad:
        errors.append(f"[DANGER] {label}: {len(bad)}/{len(DANGER)} bypasses: {bad}")
    return len(bad)


if len(DANGER) != 33:
    errors.append(f"DANGER matrix must hold 33 commands, found {len(DANGER)}")
danger_summary = []
for lname, kit_path in LAYOUTS:
    n_bad = 0
    for ag in AGENTS:
        n_bad += danger_bypasses(f"{lname} rendered {ag}", load_rendered_perms(ag, kit_path), load_repo_policies(kit_path))
    danger_summary.append(f"{lname}: {n_bad}/{33 * len(AGENTS)} rendered-agent bypasses")

sys.path.insert(0, str(REPO / "tools"))
import gen  # noqa: E402

top_bad = danger_bypasses("opencode/factory.jsonc TOP permissions", gen.TOP)
tmpl = gen.json.loads(gen.strip_jsonc((REPO / "opencode/factory-repo.jsonc.tmpl").read_text()))
tmpl_bad = 0
for builtin in ("plan", "build"):
    tmpl_bad += danger_bypasses(f"factory-repo.jsonc.tmpl agents.{builtin} permissions",
                                tmpl["agents"][builtin].get("permissions", []), tmpl.get("policies", []))
tmpl_bad += danger_bypasses("factory-repo.jsonc.tmpl policies", [], tmpl.get("policies", []))
danger_summary.append(f"factory.jsonc TOP: {top_bad}/33 bypasses")
danger_summary.append(f"factory-repo.jsonc.tmpl: {tmpl_bad}/{33 * 3} bypasses")

if errors:
    for e in errors[:30]:
        print("FAIL:", e, file=sys.stderr)
    print(f"Total errors: {len(errors)} / {total}", file=sys.stderr)
    sys.exit(1)
print(f"release-override-check.py: PASS ({total} checks across {len(LAYOUTS)} layouts x {len(AGENTS)} agents, 0 problems)")
print("DANGER matrix (33 commands): " + "; ".join(danger_summary))
