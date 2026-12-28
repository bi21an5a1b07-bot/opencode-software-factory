#!/usr/bin/env python3
"""Compile pi/policy-template.json from opencode/factory.jsonc via tools/gen.py.

Single source of truth: every policy rule, protected path, shell metacharacter deny,
secret read deny, and per-agent permission tail is compiled deterministically from
opencode/factory.jsonc so OpenCode and Pi enforce the exact same security matrix.
"""
import json
import os
import sys

READ_ONLY_AGENTS = frozenset(
    ("reviewer", "review-rules", "review-bugs", "review-history", "review-score")
)

# Explicit Pi built-in tool lists per role (codemode is never enabled by default).
AGENT_TOOLS = {
    "orchestrator": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "planner": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "builder": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "builder-strong": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "verifier": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "reviewer": ["read", "bash", "grep", "find", "ls"],
    "review-rules": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "review-bugs": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "review-history": ["read", "bash", "edit", "write", "grep", "find", "ls"],
    "review-score": ["read", "bash", "edit", "write", "grep", "find", "ls"],
}

ROLE_CLASSES = {
    "orchestrator": "orchestrator",
    "planner": "planner",
    "builder": "builder",
    "builder-strong": "builder",
    "verifier": "verifier",
    "reviewer": "reviewer",
    "review-rules": "review",
    "review-bugs": "review",
    "review-history": "review",
    "review-score": "review",
}

def _load_blocked_env_vars():
    p = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "standards", "stripped-env-vars.json")
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list) or not data:
        raise ValueError("standards/stripped-env-vars.json must be a non-empty JSON list")
    return [str(x) for x in data]


BLOCKED_ENV_VARS = _load_blocked_env_vars()

TERMINAL_ONLY_COMMANDS = [
    "factory-approve",
    "factory-checks --approve-checks",
    "factory-gate --approve-hygiene",
]


def _split_policies(cfg):
    """Extract all hard deny rules from cfg['policies'] grouped by action kind."""
    grouped = {"shell": [], "edit": [], "read": [], "other": []}
    for p in cfg.get("policies", []):
        if p.get("action") != "tool.use" or p.get("effect") != "deny":
            continue
        res = p.get("resource", "")
        if ":" not in res:
            continue
        kind, pattern = res.split(":", 1)
        if kind in grouped:
            if pattern not in grouped[kind]:
                grouped[kind].append(pattern)
        else:
            grouped["other"].append({"action": kind, "resource": pattern, "effect": "deny"})
    return grouped


def build_policy_template(cfg, agent_frontmatter_fn, ren_map):
    """Build the deterministic Pi policy template dict from opencode/factory.jsonc."""
    hard_policies = _split_policies(cfg)
    cp_paths = list(cfg.get("edit_protected_control_plane", []))
    repo_paths = list(cfg.get("edit_protected_repo", []))

    agents_out = {}
    for key, ren_name in ren_map.items():
        fm = agent_frontmatter_fn(key)
        is_ro = key in READ_ONLY_AGENTS
        agents_out[ren_name] = {
            "key": key,
            "name": ren_name,
            "description": fm.get("description", ""),
            "mode": fm.get("mode", "subagent"),
            "role_class": ROLE_CLASSES.get(key, "worker"),
            "read_only": is_ro,
            "allow_mcp": not is_ro,
            "require_confirm_spawn": key == "builder-strong",
            "tools": list(AGENT_TOOLS.get(key, ["read", "bash", "grep", "find", "ls"])),
            "permissions": fm.get("permissions", []),
        }

    return {
        "schema_version": 1,
        "factory_version": "4.7",
        "blocked_tools": ["codemode"],
        "blocked_env_vars": list(BLOCKED_ENV_VARS),
        "terminal_only_commands": list(TERMINAL_ONLY_COMMANDS),
        "edit_protected_control_plane": cp_paths,
        "edit_protected_repo": repo_paths,
        "hard_policies": hard_policies,
        "agents": agents_out,
    }


def write_policy_template(cfg, agent_frontmatter_fn, ren_map, out_path="pi/policy-template.json"):
    tpl = build_policy_template(cfg, agent_frontmatter_fn, ren_map)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    text = json.dumps(tpl, indent=2, sort_keys=False) + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return out_path


if __name__ == "__main__":
    tools_dir = os.path.dirname(os.path.realpath(__file__))
    repo_dir = os.path.dirname(tools_dir)
    os.chdir(repo_dir)
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import gen
    p = write_policy_template(gen.cfg, gen.full_agent_frontmatter, gen.REN)
    print(f"Wrote {p}")
