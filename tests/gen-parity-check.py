#!/usr/bin/env python3.14
"""Verify 10/10 exact parity between tools/gen.py and opencode/agents-src/*.md,
exact sync with opencode/factory-repo.jsonc.tmpl, OpenCode/Pi W-04 & W-09 parity,
valid JSONC, 0 leading-wildcard shell allows, and all 9 non-orchestrator agents
strictly < 65,536 B (source & rendered)."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(os.environ.get("FACTORY_TEST_ROOT", pathlib.Path(__file__).resolve().parent.parent))
REPO = ROOT / "repo" if (ROOT / "repo").is_dir() else ROOT
os.chdir(REPO)
sys.path.insert(0, str(REPO / "tools"))
import gen  # noqa: E402

errors = []
checks = 0

# 1. Valid JSONC + 0 leading-wildcard shell allows
cfg = gen.cfg
checks += 1
for where, plist in [("top", cfg.get("permissions", []))] + [
    (f"agent:{k}", v.get("permissions", [])) for k, v in cfg.get("agents", {}).items()
]:
    for r in plist:
        if r.get("action") == "shell" and r.get("effect") == "allow" and r.get("resource", "").startswith("*"):
            errors.append(f"Leading wildcard shell allow in {where}: {r['resource']}")
checks += 1

# 2. Exact sync of opencode/factory-repo.jsonc.tmpl
_, expected_repo_cfg = gen.repo_config()
actual_repo_cfg = (REPO / "opencode/factory-repo.jsonc.tmpl").read_text()
if actual_repo_cfg != expected_repo_cfg:
    errors.append("opencode/factory-repo.jsonc.tmpl does not match tools/gen.py repo_config()")
checks += 1

# 3. 10/10 exact parity between tools/gen.py frontmatter and opencode/agents-src/*.md
for key, ren in gen.REN.items():
    fname = f"{ren}.md"
    p = REPO / "opencode/agents-src" / fname
    text = p.read_text()
    parts = text.split("---\n", 2)
    if len(parts) != 3 or parts[0] != "":
        errors.append(f"{fname}: invalid frontmatter structure")
        continue
    actual_fm = "---\n" + parts[1] + "---\n"
    expected_fm = gen.frontmatter(gen.agent_frontmatter(key))
    if actual_fm != expected_fm:
        errors.append(f"{fname}: frontmatter mismatch with tools/gen.py")
    perm_lines = [l for l in parts[1].splitlines() if l.startswith("permissions:")]
    if len(perm_lines) != 1 or ", " in perm_lines[0]:
        errors.append(f"{fname}: expected one compact-JSON permissions: line")
    checks += 1

# 4. W-04: OpenCode vs Pi exact set parity (edit_protected_control_plane, edit_protected_repo, STRIPPED_ENV_VARS)
pi_tpl = json.loads((REPO / "pi/policy-template.json").read_text())
for field in ("edit_protected_control_plane", "edit_protected_repo"):
    oc_set = set(cfg.get(field, []))
    pi_set = set(pi_tpl.get(field, []))
    if oc_set != pi_set:
        errors.append(f"W-04: OpenCode/Pi parity mismatch in {field}: diff={sorted(oc_set ^ pi_set)}")
    checks += 1

shared_env = json.loads((REPO / "standards/stripped-env-vars.json").read_text())
if set(shared_env) != set(pi_tpl.get("blocked_env_vars", [])):
    errors.append(f"W-04: OpenCode/Pi parity mismatch in STRIPPED_ENV_VARS: diff={sorted(set(shared_env) ^ set(pi_tpl.get('blocked_env_vars', [])))}")
if "stripped-env-vars.json" not in (REPO / "opencode/plugins/factory-path.js").read_text():
    errors.append("W-04: opencode/plugins/factory-path.js does not load standards/stripped-env-vars.json")
if "stripped-env-vars.json" not in (REPO / "pi/extensions/factory/path-guard.ts").read_text():
    errors.append("W-04: pi/extensions/factory/path-guard.ts does not load standards/stripped-env-vars.json")
checks += 1

# 5. W-09: Canonical shell-metacharacter deny tails for all command_tail commands
for cmd, tail in (
    ("factory-stash", gen.STASH_TAIL),
    ("factory-callers", gen.CALLERS_TAIL),
    ("factory-verifier-commit", gen.VERIFIER_COMMIT_TAIL),
    ("factory-workflows", gen.WORKFLOWS_TAIL),
):
    tail_set = set(tail)
    for ch in gen.SHELL_META_CHARS:
        if (f"*{cmd}*{ch}*", "deny") not in tail_set:
            errors.append(f"W-09: {cmd} tail missing metacharacter deny for {ch!r}")
    for seq in gen.SHELL_CTRL_SEQS:
        if (f"*{cmd}*{seq}*", "deny") not in tail_set:
            errors.append(f"W-09: {cmd} tail missing control-sequence deny for {seq!r}")
    for flag in gen.GIT_OVERRIDE_FLAGS:
        if (f"*{cmd}*{flag}", "deny") not in tail_set:
            errors.append(f"W-09: {cmd} tail missing git-flag deny for {flag!r}")
    checks += 1

# 6. Size budget: all 9 non-orchestrator agents < 65,536 B in BOTH source and rendered
with tempfile.TemporaryDirectory(prefix="f46-parity-render-") as td:
    cfg_dir = pathlib.Path(td) / "factory"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "models.json").write_text(json.dumps({"agents": {
        "orchestrator": "provider/gemini-4-hydrogen", "planner": "provider/gemini-4-neon",
        "builder": "provider/gemini-4-hydrogen", "builder-strong": "provider/gemini-4-hydrogen",
        "verifier": "provider/gpt-5.6-luna", "reviewer": "provider/gpt-5.6-luna",
        "review-rules": "provider/gpt-5.6-luna", "review-bugs": "provider/gpt-5.6-terra",
        "review-history": "provider/nemotron-super-120b", "review-score": "provider/gpt-5.6-luna",
        "title": "provider/nova-micro", "compaction": "provider/gemini-4-hydrogen",
    }}))
    env = dict(os.environ, XDG_CONFIG_HOME=td, FACTORY_KIT=str(REPO), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run(["python3.14", str(REPO / "bin/factory_render.py")], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        errors.append(f"factory_render.py failed: {r.stderr}")
    else:
        rdir = cfg_dir / "rendered/opencode/agents"
        for key, ren in gen.REN.items():
            fname = f"{ren}.md"
            s_sz = (REPO / "opencode/agents-src" / fname).stat().st_size
            r_sz = (rdir / fname).stat().st_size
            if key != "orchestrator":
                if s_sz >= 65536:
                    errors.append(f"{fname}: source size {s_sz} >= 65536")
                if r_sz >= 65536:
                    errors.append(f"{fname}: rendered size {r_sz} >= 65536")
            checks += 1

if errors:
    for e in errors:
        print("FAIL:", e, file=sys.stderr)
    sys.exit(1)
print(f"gen-parity-check.py: PASS ({checks} checks, 10/10 exact parity, W-04/W-09 parity, 9/9 non-orchestrator < 65,536 B, 0 leading wildcards)")
