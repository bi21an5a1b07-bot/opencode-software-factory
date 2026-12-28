#!/usr/bin/env python3
"""Render Software Factory OpenCode agents and repo config into machine-local state.

All generated files live under ${XDG_CONFIG_HOME:-$HOME/.config}/factory/rendered/
so the cloned Git repository stays clean.
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import sys
import time
import factory_constants  # noqa: E402
import factory_lock  # noqa: E402

_KB = os.path.dirname(os.path.realpath(__file__))
if _KB not in sys.path:
    sys.path.insert(0, _KB)
try:
    import factory_env as _fenv
    _fenv.apply_path(__file__)
except Exception:
    pass

if sys.version_info < (3, 14):
    sys.stderr.write("factory_render.py: Python 3.14 or newer is required.\n")
    sys.exit(1)

CONFIG_ONLY = ("title", "compaction")


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "factory")


def rendered_dir(cfg=None):
    return os.path.join(cfg or config_dir(), "rendered")


def manifest_path(cfg=None):
    return os.path.join(rendered_dir(cfg), "manifest.json")


def kit_dir():
    env = os.environ.get("FACTORY_KIT", "").strip()
    if env:
        return os.path.realpath(env)
    return os.path.realpath(os.path.join(_KB, ".."))


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None





def relocate_body(body, kit):
    """Replace ~/factory-kit and $HOME/factory-kit placeholders with the real repo path."""
    home = os.path.expanduser("~")
    real = os.path.realpath(kit)
    if real == home or real.startswith(home + os.sep):
        rel = os.path.relpath(real, home)
        tilde = "~" if rel == "." else "~/" + rel
        home_form = "$HOME" if rel == "." else "$HOME/" + rel
    else:
        tilde = real
        home_form = real
    b = factory_constants.KIT_PATH_TILDE_RE.sub( lambda _: tilde, body)
    b = factory_constants.KIT_PATH_HOME_RE.sub( lambda _: home_form, b)
    return b


def apply_models(rel, body, models):
    """Substitute configured model IDs into an agent template or repo config template."""
    m = factory_constants.AGENT_REL_RE.match( rel)
    if m and models.get(m.group(1)):
        return re.sub(
            r"(?m)^model: .*$",
            lambda _: 'model: "%s"' % models[m.group(1)],
            body,
            count=1,
        )
    if rel == "opencode/factory-repo.jsonc":
        if models.get("orchestrator"):
            body = factory_constants.JSON_MODEL_LINE_RE.sub(
                lambda x: x.group(1) + '"%s"' % models["orchestrator"],
                body,
                count=1,
            )
        for a in CONFIG_ONLY:
            if models.get(a):
                body = re.sub(
                    r'("%s": \{\s*"model": )"[^"]*"' % a,
                    lambda x, a=a: x.group(1) + '"%s"' % models[a],
                    body,
                    count=1,
                )
    return body


def rule_key(r):
    return (r.get("action"), r.get("resource"), r.get("effect"))


def load_extra_permissions(cfg):
    raw = read_text(os.path.join(cfg, "extra-permissions.json"))
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def load_permission_tail(kit):
    raw = read_text(os.path.join(kit, "opencode", "permission-merge.json"))
    if not raw:
        return 0
    try:
        data = json.loads(raw)
        return int(data.get("tail", 0))
    except (ValueError, TypeError):
        return 0


def load_agent_permission_tails(kit):
    raw = read_text(os.path.join(kit, "opencode", "permission-merge.json"))
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return {k: int(v) for k, v in data.get("opencode_agent_tails", {}).items()}
    except (ValueError, TypeError, AttributeError):
        return {}


def merge_extra_permissions(rel, body, extra, tail):
    """Merge extra-permissions.json rules before the policy tail in an agent frontmatter."""
    if not rel.startswith("opencode/agents/") or not extra:
        return body
    name = os.path.basename(rel)
    stem = name[:-3] if name.endswith(".md") else name
    rules = list(extra.get(name, [])) + list(extra.get(stem, []))
    if not rules:
        return body
    m = re.search(r"(?m)^permissions:\s*(\[.*\])\s*$", body)
    if not m:
        return body
    try:
        existing = json.loads(m.group(1))
    except ValueError:
        return body
    if not isinstance(existing, list) or not existing:
        return body
    seen = {rule_key(r) for r in existing if isinstance(r, dict)}
    to_add = [r for r in rules if isinstance(r, dict) and rule_key(r) not in seen]
    if not to_add:
        return body
    cut = max(0, len(existing) - tail) if tail > 0 else len(existing)
    merged = existing[:cut] + to_add + existing[cut:]
    replacement = "permissions: " + json.dumps(merged, separators=(",", ":"))
    return body[:m.start()] + replacement + body[m.end():]

def load_models_config(cfg):
    raw = read_text(os.path.join(cfg, "models.json"))
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    agents = data.get("agents") if isinstance(data, dict) else None
    if not isinstance(agents, dict) or not agents:
        return None
    return agents



def load_pi_models_config(cfg, base_models):
    """Return resolved Pi model map: shared models.json plus optional models-pi.json override."""
    merged = dict(base_models or {})
    raw = read_text(os.path.join(cfg, "models-pi.json"))
    if not raw:
        return merged
    try:
        data = json.loads(raw)
    except ValueError:
        return merged
    override = data.get("agents") if isinstance(data, dict) and isinstance(data.get("agents"), dict) else data
    if isinstance(override, dict):
        for k, v in override.items():
            if isinstance(v, str) and v.strip():
                merged[k] = v.strip()
    return merged


def strip_frontmatter(text):
    """Strip leading YAML frontmatter block (--- ... ---) from an agent or command template."""
    if not text.startswith("---\n"):
        return text
    parts = text.split("---\n", 2)
    if len(parts) == 3:
        return parts[2].lstrip("\n")
    return text


def render_pi_prompt(text, kit):
    """Convert an OpenCode command template into a Pi prompt template with relocated kit paths."""
    relocated = relocate_body(text, kit)
    desc = ""
    body = relocated
    if relocated.startswith("---\n"):
        parts = relocated.split("---\n", 2)
        if len(parts) == 3:
            m = re.search(r'(?m)^description:\s*(.+)$', parts[1])
            if m:
                desc = m.group(1).strip()
            body = parts[2].lstrip("\n")
    if desc:
        return f"---\ndescription: {desc}\n---\n{body}"
    return body


def merge_pi_extra_permissions(policy_obj, extra, tail):
    """Merge extra-permissions.json rules into Pi per-agent permissions without weakening hard policies."""
    if not extra or not isinstance(policy_obj, dict):
        return policy_obj
    agents = policy_obj.get("agents")
    if not isinstance(agents, dict):
        return policy_obj
    for ren_name, agent_obj in agents.items():
        if not isinstance(agent_obj, dict):
            continue
        rules = list(extra.get(f"{ren_name}.md", [])) + list(extra.get(ren_name, []))
        if not rules:
            continue
        existing = agent_obj.get("permissions", [])
        if not isinstance(existing, list):
            continue
        seen = {rule_key(r) for r in existing if isinstance(r, dict)}
        to_add = [r for r in rules if isinstance(r, dict) and rule_key(r) not in seen]
        if not to_add:
            continue
        cut = max(0, len(existing) - tail) if tail > 0 else len(existing)
        agent_obj["permissions"] = existing[:cut] + to_add + existing[cut:]
    return policy_obj


def compute_pi_extension_manifest(kit):
    ext_dir = os.path.join(kit, "pi", "extensions", "factory")
    if not os.path.isdir(ext_dir):
        return ""
    lines = []
    for fn in sorted(os.listdir(ext_dir)):
        if not fn.endswith(".ts"):
            continue
        body = read_text(os.path.join(ext_dir, fn))
        if body is not None:
            lines.append(f"{sha256_text(body)}  pi/extensions/factory/{fn}")
    return "\n".join(lines) + ("\n" if lines else "")

def load_manifest(cfg):
    raw = read_text(manifest_path(cfg))
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def save_manifest(cfg, manifest):
    factory_lock.safe_atomic_write(manifest_path(cfg), json.dumps(manifest, indent=2, sort_keys=True) + "\n", root=cfg or config_dir())


def compute_rendered_files(kit, cfg, models):
    """Return dict of {rel: rendered_content} without writing anything."""
    extra = load_extra_permissions(cfg)
    tail = load_permission_tail(kit)
    agent_tails = load_agent_permission_tails(kit)
    out = {}

    agents_src = os.path.join(kit, "opencode", "agents-src")
    if os.path.isdir(agents_src):
        for fn in sorted(os.listdir(agents_src)):
            if not fn.endswith(".md"):
                continue
            rel = f"opencode/agents/{fn}"
            body = read_text(os.path.join(agents_src, fn)) or ""
            body = relocate_body(body, kit)
            body = apply_models(rel, body, models)
            body = merge_extra_permissions(rel, body, extra, agent_tails.get(fn, tail))
            if fn != "factory-orchestrator.md":
                sz = len(body.encode("utf-8"))
                if sz >= 65536:
                    raise ValueError(
                        f"{rel}: rendered size {sz} bytes reaches or exceeds the 65536-byte limit "
                        f"(reduce by {sz - 65535} bytes or move rules to repo policies)"
                    )
            out[rel] = body

    repo_tmpl = os.path.join(kit, "opencode", "factory-repo.jsonc.tmpl")
    if os.path.isfile(repo_tmpl):
        rel = "opencode/factory-repo.jsonc"
        body = read_text(repo_tmpl) or ""
        body = relocate_body(body, kit)
        body = apply_models(rel, body, models)
        out[rel] = body

    # Pi runtime rendered artifacts (out-of-tree under rendered/pi/)
    pi_tpl_path = os.path.join(kit, "pi", "policy-template.json")
    if os.path.isfile(pi_tpl_path):
        pi_raw = relocate_body(read_text(pi_tpl_path) or "{}", kit)
        try:
            pi_pol = json.loads(pi_raw)
        except ValueError:
            pi_pol = {}
        pi_pol = merge_pi_extra_permissions(pi_pol, extra, tail)
        out["pi/policy.json"] = json.dumps(pi_pol, indent=2, sort_keys=False) + "\n"

        pi_models = load_pi_models_config(cfg, models)
        out["pi/models.json"] = json.dumps({"agents": pi_models}, indent=2, sort_keys=True) + "\n"

        if os.path.isdir(agents_src):
            for fn in sorted(os.listdir(agents_src)):
                if not fn.endswith(".md"):
                    continue
                body = read_text(os.path.join(agents_src, fn)) or ""
                body = relocate_body(strip_frontmatter(body), kit)
                out[f"pi/agents/{fn}"] = body

        cmd_src = os.path.join(kit, "opencode", "commands")
        if os.path.isdir(cmd_src):
            for fn in sorted(os.listdir(cmd_src)):
                if not fn.endswith(".md"):
                    continue
                body = read_text(os.path.join(cmd_src, fn)) or ""
                out[f"pi/prompts/{fn}"] = render_pi_prompt(body, kit)

        ext_mf = compute_pi_extension_manifest(kit)
        if ext_mf:
            out["pi/extension-sha256.txt"] = ext_mf

    return out


def make_backup(path, backup_dir=None):
    if backup_dir is None:
        ts = time.strftime("%Y%m%d-%H%M%S")
        backup_dir = os.path.join(os.path.expanduser("~"), f"factory-backup-{ts}")
    rel = os.path.basename(path)
    dst = os.path.join(backup_dir, rel)
    os.makedirs(backup_dir, exist_ok=True)
    if os.path.exists(dst):
        dst = os.path.join(backup_dir, f"{rel}.{os.getpid()}")
    shutil.copy2(path, dst)
    return backup_dir, dst


def render_all(
    kit=None,
    cfg=None,
    models=None,
    dry_run=False,
    interactive=False,
    yes=False,
    backup_dir=None,
    inp=None,
    out=None,
):
    """Render all templates into <cfg>/rendered/.

    Returns dict with keys: actions (list of (tag, rel, msg)), changed (int),
    hand_kept (int), backup_dir (str or None).
    """
    kit = os.path.realpath(kit or kit_dir())
    cfg = cfg or config_dir()
    inp = inp or sys.stdin
    out = out or sys.stdout

    if models is None:
        models = load_models_config(cfg)
    if not models:
        raise RuntimeError(
            f"No valid models.json found in {cfg}. Run factory-models setup first."
        )

    desired = compute_rendered_files(kit, cfg, models)
    manifest = load_manifest(cfg)
    rdir = rendered_dir(cfg)
    actions = []
    changed = 0
    hand_kept = 0
    used_backup = backup_dir

    for rel, new_body in sorted(desired.items()):
        dst = os.path.join(rdir, rel)
        new_sha = sha256_text(new_body)
        old_body = read_text(dst)
        old_sha = sha256_text(old_body) if old_body is not None else None
        recorded_sha = manifest.get(rel)

        # Hand-edit detection: file exists, was rendered before, and differs from manifest
        if old_body is not None and recorded_sha and old_sha != recorded_sha:
            if old_sha == new_sha:
                manifest[rel] = new_sha
                actions.append(("KEEP", rel, "matches new render"))
                continue
            if dry_run:
                actions.append(("HAND", rel, "modified since last render; would prompt"))
                hand_kept += 1
                continue
            if interactive and not yes:
                diff = "".join(
                    difflib.unified_diff(
                        old_body.splitlines(keepends=True),
                        new_body.splitlines(keepends=True),
                        fromfile=f"current/{rel}",
                        tofile=f"new/{rel}",
                    )
                )
                out.write(f"\nHand edit detected in {dst}:\n{diff}\n")
                out.write("Choose: [k]eep your edit, [r]eplace with new render (backup first) [k]: ")
                out.flush()
                ans = (inp.readline() or "").strip().lower()
                if ans == "r":
                    used_backup, bdst = make_backup(dst, used_backup)
                    factory_lock.safe_atomic_write(dst, new_body, root=cfg)
                    manifest[rel] = new_sha
                    actions.append(("DONE", rel, f"replaced after backup to {bdst}"))
                    changed += 1
                else:
                    actions.append(("HAND", rel, "kept hand edit"))
                    hand_kept += 1
            else:
                actions.append(("HAND", rel, "kept hand edit (non-interactive)"))
                hand_kept += 1
            continue

        if old_body == new_body:
            if manifest.get(rel) != new_sha and not dry_run:
                manifest[rel] = new_sha
            actions.append(("KEEP", rel, "unchanged"))
            continue

        if dry_run:
            actions.append(("PLAN", rel, "would render"))
            changed += 1
        else:
            factory_lock.safe_atomic_write(dst, new_body, root=cfg)
            manifest[rel] = new_sha
            actions.append(("DONE", rel, "rendered"))
            changed += 1

    # Remove stale rendered agent files no longer in templates
    agents_out = os.path.join(rdir, "opencode", "agents")
    if os.path.isdir(agents_out):
        for fn in sorted(os.listdir(agents_out)):
            rel = f"opencode/agents/{fn}"
            if rel not in desired:
                dst = os.path.join(agents_out, fn)
                if dry_run:
                    actions.append(("PLAN", rel, "would remove obsolete rendered file"))
                    changed += 1
                else:
                    try:
                        os.remove(dst)
                    except OSError:
                        pass
                    manifest.pop(rel, None)
                    actions.append(("DONE", rel, "removed obsolete rendered file"))
                    changed += 1

    if not dry_run:
        save_manifest(cfg, manifest)

    return {
        "actions": actions,
        "changed": changed,
        "hand_kept": hand_kept,
        "backup_dir": used_backup,
        "rendered_files": sorted(desired.keys()),
    }


def main(argv):
    dry_run = "--dry-run" in argv
    yes = "--yes" in argv
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not yes
    try:
        res = render_all(dry_run=dry_run, interactive=interactive, yes=yes)
    except RuntimeError as e:
        sys.stderr.write(f"factory_render.py: {e}\n")
        return 1
    for tag, rel, msg in res["actions"]:
        print(f"{tag:8s} {rel} ({msg})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
