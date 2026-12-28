#!/usr/bin/env python3
"""Software Factory 4.6 single idempotent installer, upgrader, and 4.5 migrator.

Usage:
  ./install                       Install, upgrade, or repair.
  ./install --check               Verify installation and tracked files (exit 1 on FAIL).
  ./install --dry-run             Print planned actions without changing files.
  ./install --reconfigure-models  Run the model selection wizard again.
  ./install --from-45 DIR         Migrate state from an existing 4.5 kit folder.
  ./install --yes                 Accept safe defaults in a non-interactive run (never replaces clashing user files).
  ./install --languages LIST      Select supported languages (comma list, all, or none) and check missing tools.
  ./install --skip-lang-check     Skip the interactive language selection and missing-tool check.
  ./install --remove [--purge]    Remove links and files made by ./install.
                                  To remove the whole factory, run factory-uninstall.
  ./install --help                Print this help text.
"""
import filecmp
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

_KB = os.path.dirname(os.path.realpath(__file__))
if _KB not in sys.path:
    sys.path.insert(0, _KB)
try:
    import factory_env as _fenv
    _fenv.apply_path(__file__)
except Exception:
    pass

if sys.version_info < (3, 14):
    sys.stderr.write("factory_install.py: Python 3.14 or newer is required.\n")
    sys.exit(1)

import factory_lang_check
import factory_models
import factory_render
import factory_constants  # noqa: E402
import factory_lock  # noqa: E402

HOME = os.path.expanduser("~")
AGENT_NAMES = [
    "factory-orchestrator",
    "factory-planner",
    "factory-builder",
    "factory-builder-strong",
    "factory-verifier",
    "factory-reviewer",
    "factory-review-rules",
    "factory-review-bugs",
    "factory-review-history",
    "factory-review-score",
]


def xdg_config():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")


def factory_cfg_dir():
    return os.path.join(xdg_config(), "factory")


def opencode_cfg_dir():
    return os.path.join(xdg_config(), "opencode")



def pi_agent_dir():
    env = os.environ.get("PI_CODING_AGENT_DIR", "").strip()
    if env:
        return os.path.realpath(os.path.expanduser(env))
    return os.path.join(os.path.expanduser("~"), ".pi", "agent")


def load_runtime_config(cfg_dir):
    raw = read_text(os.path.join(cfg_dir, "runtime.json"))
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("runtimes"), list):
            return data
    except ValueError:
        pass
    return None


def resolve_runtimes(runtime_arg, default_runtime_arg, cfg_dir, interactive, out, is_upgrade=False):
    """Return (runtimes_list, default_runtime) per Software Factory 4.7 Option A rules."""
    existing = load_runtime_config(cfg_dir) or {}
    existing_def = existing.get("default") if existing.get("default") in ("opencode", "pi") else None

    if runtime_arg == "opencode":
        return ["opencode"], "opencode"
    if runtime_arg == "pi":
        return ["pi"], "pi"
    if runtime_arg == "both":
        def_rt = default_runtime_arg or existing_def or "opencode"
        return ["opencode", "pi"], def_rt

    has_oc = bool(shutil.which("opencode"))
    has_pi = bool(shutil.which("pi"))
    if has_oc and has_pi:
        if default_runtime_arg:
            return ["opencode", "pi"], default_runtime_arg
        if interactive:
            default_choice = "opencode" if is_upgrade else (existing_def or "opencode")
            out.write(
                f"Both opencode and pi are installed. Default runtime for 'factory' [opencode/pi] [{default_choice}]: "
            )
            out.flush()
            ans = (sys.stdin.readline() or "").strip().lower()
            chosen = ans if ans in ("opencode", "pi") else default_choice
            return ["opencode", "pi"], chosen
        return ["opencode", "pi"], (existing_def or "opencode")
    if has_pi and not has_oc:
        return ["pi"], "pi"
    return ["opencode"], "opencode"


def build_pi_link_plan(repo, cfg_dir, pi_dir, owned_prefixes):
    """Build desired global Pi symlink plan under ~/.pi/agent/ and detect any clashes."""
    plan = []
    clashes = []
    notes = []

    # 1. Global factory extension: <repo>/pi/extensions/factory -> ~/.pi/agent/extensions/factory
    ext_src = os.path.join(repo, "pi", "extensions", "factory")
    if os.path.isdir(ext_src):
        dst = os.path.join(pi_dir, "extensions", "factory")
        if os.path.lexists(dst) and not is_owned_link(dst, owned_prefixes):
            clashes.append((dst, f"name clash: {dst} exists and is not a factory link."))
        plan.append((ext_src, dst))

    # 2. Prompt templates: rendered/pi/prompts/factory*.md -> ~/.pi/agent/prompts/
    cmd_src = os.path.join(repo, "opencode", "commands")
    r_prompts = os.path.join(cfg_dir, "rendered", "pi", "prompts")
    if os.path.isdir(cmd_src):
        for fn in sorted(os.listdir(cmd_src)):
            if not (fn.startswith("factory") and fn.endswith(".md")):
                continue
            src = os.path.join(r_prompts, fn)
            dst = os.path.join(pi_dir, "prompts", fn)
            if os.path.lexists(dst) and not is_owned_link(dst, owned_prefixes):
                clashes.append((dst, f"name clash: {dst} exists and is not a factory link."))
            plan.append((src, dst))

    # 3. Shared skills: <repo>/skills/<sid> -> ~/.pi/agent/skills/<sid>
    skills_dir = os.path.join(repo, "skills")
    if os.path.isdir(skills_dir):
        for sid in sorted(os.listdir(skills_dir)):
            src = os.path.join(skills_dir, sid)
            if not os.path.isdir(src) or not os.path.isfile(os.path.join(src, "SKILL.md")):
                continue
            dst = os.path.join(pi_dir, "skills", sid)
            if os.path.lexists(dst) and not is_owned_link(dst, owned_prefixes):
                if same_skill_content(src, dst):
                    notes.append(f"KEEP     {dst} (existing skill with same content; left untouched)")
                    continue
                clashes.append((dst, f"name clash: {dst} exists and is not a factory link."))
            plan.append((src, dst))

    return plan, clashes, notes

def repo_root():
    return os.path.realpath(os.path.join(_KB, ".."))


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()





def read_version(kit):
    v = read_text(os.path.join(kit, "VERSION"))
    if v:
        return v.strip().splitlines()[0].strip()
    # Older 4.x kits without VERSION file: check factory_setup.py VERSION constant
    fs = read_text(os.path.join(kit, "bin", "factory_setup.py")) or ""
    m = re.search(r'(?m)^VERSION\s*=\s*"([^"]+)"', fs)
    if m:
        return m.group(1).strip()
    return None


def parse_version_tuple(ver):
    if not ver:
        return None
    m = re.match(r"^(\d+)\.(\d+)", ver.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)))


def check_prereqs(out):
    """Check external prerequisites. Prints NEED/OPTIONAL lines with install commands. Never installs."""
    missing_req = []
    # Required tools (opencode is checked separately for model discovery)
    req_tools = [
        ("git", "Install Git (macOS: xcode-select --install  |  Debian/Ubuntu: sudo apt install git)"),
    ]
    opt_tools = [
        ("wt", "Install Worktrunk: brew install worktrunk  (or: cargo install worktrunk)"),
        ("jq", "Install jq: brew install jq  (or: sudo apt install jq)"),
        ("opencode", "Install OpenCode: https://opencode.ai/docs/"),
    ]
    for tool, cmd in req_tools:
        if not shutil.which(tool):
            out.write(f"NEED     {tool} is missing. {cmd}\n")
            missing_req.append(tool)
    for tool, cmd in opt_tools:
        if not shutil.which(tool):
            out.write(f"OPTIONAL {tool} is not on PATH. {cmd}\n")
    return missing_req


def detect_old_kit(repo, cfg_dir, explicit_from_45=None):
    """Return (old_kit_path, version_str) or (None, None)."""
    candidates = []
    if explicit_from_45:
        candidates.append(os.path.realpath(os.path.expanduser(explicit_from_45)))
    else:
        kp = read_text(os.path.join(cfg_dir, "kit-path"))
        if kp and kp.strip():
            candidates.append(os.path.realpath(kp.strip().splitlines()[0]))
        candidates.append(os.path.realpath(os.path.join(HOME, "factory-kit")))

    seen = set()
    for c in candidates:
        if not c or c in seen or c == repo:
            continue
        seen.add(c)
        if not os.path.isdir(c):
            if explicit_from_45:
                return (c, "MISSING")
            continue
        if not os.path.isfile(os.path.join(c, "bin", "factory-init")):
            if explicit_from_45:
                return (c, "NOT_A_KIT")
            continue
        ver = read_version(c) or "unknown"
        return (c, ver)
    return (None, None)


def same_skill_content(src_dir, other_path):
    if os.path.isdir(other_path):
        cmp = filecmp.dircmp(src_dir, other_path)
        if not cmp.left_only and not cmp.right_only and not cmp.diff_files:
            return True
        s1 = read_text(os.path.join(src_dir, "SKILL.md"))
        s2 = read_text(os.path.join(other_path, "SKILL.md"))
        return s1 is not None and s1 == s2
    return False


def is_owned_link(link_path, owned_prefixes):
    if not os.path.islink(link_path):
        return False
    target = os.readlink(link_path)
    for pfx in owned_prefixes:
        if pfx and (target == pfx or target.startswith(pfx.rstrip(os.sep) + os.sep)):
            return True
    return False


def build_link_plan(repo, cfg_dir, oc_dir, owned_prefixes):
    """Build desired global OpenCode symlink plan and detect any clashes."""
    plan = []      # list of (src, dst)
    clashes = []   # list of (dst, reason)
    notes = []     # list of informational lines

    # Check old OpenCode 1 folder names
    for old in ("agent", "command", "skill"):
        p = os.path.join(oc_dir, old)
        if os.path.isdir(p):
            notes.append(f"WARN     {p} exists (OpenCode 1 folder name). Move or delete it if unused.")

    # Check global opencode.json / opencode.jsonc for agent name clashes
    for fn in ("opencode.json", "opencode.jsonc"):
        p = os.path.join(oc_dir, fn)
        txt = read_text(p)
        if not txt:
            continue
        for name in AGENT_NAMES:
            if re.search(rf'"?{re.escape(name)}"?\s*:', txt):
                clashes.append((p, f"global config {p} defines {name}. Remove it from {p} first."))

    # Agents: rendered -> ~/.config/opencode/agents/
    r_agents = os.path.join(cfg_dir, "rendered", "opencode", "agents")
    agents_src = os.path.join(repo, "opencode", "agents-src")
    if os.path.isdir(agents_src):
        for fn in sorted(os.listdir(agents_src)):
            if not (fn.startswith("factory-") and fn.endswith(".md")):
                continue
            src = os.path.join(r_agents, fn)
            dst = os.path.join(oc_dir, "agents", fn)
            if os.path.lexists(dst) and not is_owned_link(dst, owned_prefixes):
                clashes.append((dst, f"name clash: {dst} exists and is not a factory link."))
            plan.append((src, dst))

    # Commands: static -> ~/.config/opencode/commands/
    cmd_dir = os.path.join(repo, "opencode", "commands")
    if os.path.isdir(cmd_dir):
        for fn in sorted(os.listdir(cmd_dir)):
            if not (fn.startswith("factory") and fn.endswith(".md")):
                continue
            src = os.path.join(cmd_dir, fn)
            dst = os.path.join(oc_dir, "commands", fn)
            if os.path.lexists(dst) and not is_owned_link(dst, owned_prefixes):
                clashes.append((dst, f"name clash: {dst} exists and is not a factory link."))
            plan.append((src, dst))

    # Skills: static -> ~/.config/opencode/skills/
    skills_dir = os.path.join(repo, "skills")
    if os.path.isdir(skills_dir):
        for sid in sorted(os.listdir(skills_dir)):
            src = os.path.join(skills_dir, sid)
            if not os.path.isdir(src) or not os.path.isfile(os.path.join(src, "SKILL.md")):
                continue
            dst = os.path.join(oc_dir, "skills", sid)
            same = False
            for check_p in (
                dst,
                os.path.join(HOME, ".claude", "skills", sid),
                os.path.join(HOME, ".agents", "skills", sid),
            ):
                if not os.path.lexists(check_p):
                    continue
                if is_owned_link(check_p, owned_prefixes):
                    continue
                if same_skill_content(src, check_p):
                    notes.append(f"KEEP     skill {sid}: {check_p} has the same text. Using yours.")
                    same = True
                else:
                    clashes.append((check_p, f"name clash: skill {sid} exists at {check_p} with other text."))
            if not same:
                plan.append((src, dst))

    # Plugins: static -> ~/.config/opencode/plugins/
    plug_dir = os.path.join(repo, "opencode", "plugins")
    if os.path.isdir(plug_dir):
        for fn in sorted(os.listdir(plug_dir)):
            if not fn.endswith(".js"):
                continue
            src = os.path.join(plug_dir, fn)
            dst = os.path.join(oc_dir, "plugins", fn)
            if os.path.lexists(dst) and not is_owned_link(dst, owned_prefixes):
                clashes.append((dst, f"name clash: {dst} exists and is not a factory link."))
            plan.append((src, dst))

    return plan, clashes, notes


def backup_path(path, backup_dir=None):
    if backup_dir is None:
        ts = time.strftime("%Y%m%d-%H%M%S")
        backup_dir = os.path.join(HOME, f"factory-backup-{ts}")
    os.makedirs(backup_dir, exist_ok=True)
    base = os.path.basename(path)
    dst = os.path.join(backup_dir, base)
    if os.path.lexists(dst):
        dst = os.path.join(backup_dir, f"{base}.{os.getpid()}")
    if os.path.islink(path):
        os.symlink(os.readlink(path), dst)
        os.unlink(path)
    elif os.path.isdir(path):
        shutil.move(path, dst)
    else:
        shutil.move(path, dst)
    return backup_dir, dst


def migrate_from_45(old_kit, cfg_dir, dry_run, out):
    """Migrate models.json, allowed-models.txt, extra-permissions.json, and state/ from a 4.5 kit."""
    actions = 0
    os.makedirs(cfg_dir, exist_ok=True) if not dry_run else None

    # 1. models.json and allowed-models.txt
    dst_models = os.path.join(cfg_dir, "models.json")
    dst_allowed = os.path.join(cfg_dir, "allowed-models.txt")
    src_models = os.path.join(old_kit, "models", "models.json")
    src_allowed = os.path.join(old_kit, "models", "allowed-models.txt")

    if not os.path.isfile(dst_models):
        if os.path.isfile(src_models):
            if dry_run:
                out.write(f"PLAN     copy {src_models} -> {dst_models}\n")
            else:
                shutil.copy2(src_models, dst_models)
                out.write(f"DONE     migrated {dst_models} from 4.5 kit\n")
            actions += 1
        else:
            # Extract real models from 4.5 opencode/agents/ and opencode/factory-repo.jsonc
            found = {}
            repo_txt = read_text(os.path.join(old_kit, "opencode", "factory-repo.jsonc")) or ""
            for a in factory_models.AGENTS:
                if a in factory_models.CONFIG_ONLY:
                    m = re.search(r'"%s": \{\s*"model": "([^"]+)"' % a, repo_txt)
                else:
                    t = read_text(os.path.join(old_kit, "opencode", "agents", f"factory-{a}.md")) or ""
                    m = factory_constants.MODEL_LINE_RE.search( t)
                if m:
                    found[a] = m.group(1).strip()
            if len(found) == len(factory_models.AGENTS) and all(
                not factory_models.is_placeholder(found[a]) for a in factory_models.AGENTS
            ):
                selected = sorted(set(found.values()))
                providers = sorted(set(factory_models.provider_of(m) for m in selected if factory_models.provider_of(m)))
                tiers = {
                    m: (factory_models.classify_tier(m) if factory_models.classify_tier(m) in factory_models.VALID_TIERS else "regular")
                    for m in selected
                }
                cfg_obj = {
                    "version": 1,
                    "providers": providers,
                    "selected_models": selected,
                    "tiers": tiers,
                    "agents": found,
                }
                if dry_run:
                    out.write(f"PLAN     extract models from 4.5 agents -> {dst_models}\n")
                else:
                    factory_models.save_config(old_kit, cfg_obj)
                    out.write(f"DONE     extracted models from 4.5 kit into {dst_models}\n")
                actions += 1

    if not os.path.isfile(dst_allowed) and os.path.isfile(src_allowed):
        if dry_run:
            out.write(f"PLAN     copy {src_allowed} -> {dst_allowed}\n")
        else:
            shutil.copy2(src_allowed, dst_allowed)
            out.write(f"DONE     migrated {dst_allowed} from 4.5 kit\n")
        actions += 1

    # 2. extra-permissions.json
    src_extra = os.path.join(old_kit, "extra-permissions.json")
    dst_extra = os.path.join(cfg_dir, "extra-permissions.json")
    if os.path.isfile(src_extra) and not os.path.isfile(dst_extra):
        if dry_run:
            out.write(f"PLAN     copy {src_extra} -> {dst_extra}\n")
        else:
            shutil.copy2(src_extra, dst_extra)
            out.write(f"DONE     migrated {dst_extra} from 4.5 kit\n")
        actions += 1

    # 3. state/
    src_state = os.path.join(old_kit, "state")
    dst_state = os.path.join(cfg_dir, "state")
    if os.path.isdir(src_state):
        for fn in sorted(os.listdir(src_state)):
            sp = os.path.join(src_state, fn)
            dp = os.path.join(dst_state, fn)
            if os.path.isfile(sp) and not os.path.exists(dp):
                if dry_run:
                    out.write(f"PLAN     copy {sp} -> {dp}\n")
                else:
                    os.makedirs(dst_state, exist_ok=True)
                    shutil.copy2(sp, dp)
                    out.write(f"DONE     migrated state file {fn}\n")
                actions += 1

    return actions


def verify_manifest(repo):
    """Verify tracked files against MANIFEST.sha256. Returns list of FAIL messages."""
    mpath = os.path.join(repo, "MANIFEST.sha256")
    raw = read_text(mpath)
    if not raw:
        return ["MANIFEST.sha256 is missing."]
    fails = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2:
            fails.append(f"invalid MANIFEST.sha256 line: {line}")
            continue
        want, rel = parts
        p = os.path.join(repo, rel)
        if not os.path.isfile(p):
            fails.append(f"tracked file missing: {rel}")
            continue
        got = sha256_file(p)
        if got != want:
            fails.append(f"tracked file differs from MANIFEST.sha256: {rel}")
    return fails


def cmd_check(repo, cfg_dir, oc_dir, out):
    fails = 0

    def fail(msg):
        nonlocal fails
        out.write(f"FAIL     {msg}\n")
        fails += 1

    # 1. kit-path
    kp = (read_text(os.path.join(cfg_dir, "kit-path")) or "").strip()
    if kp == repo:
        out.write(f"OK       kit-path -> {kp}\n")
    else:
        fail(f"kit-path is '{kp}', expected '{repo}'. Run ./install.")

    # 2. MANIFEST.sha256
    mfails = verify_manifest(repo)
    if mfails:
        for m in mfails:
            fail(m)
    else:
        out.write("OK       MANIFEST.sha256 verified\n")

    # 3. models.json
    if factory_models.load_saved_config(repo):
        out.write(f"OK       models.json valid ({os.path.join(cfg_dir, 'models.json')})\n")
    else:
        fail(f"models.json missing or invalid in {cfg_dir}. Run ./install.")

    # 4. Rendered files
    r_repo = os.path.join(cfg_dir, "rendered", "opencode", "factory-repo.jsonc")
    if os.path.isfile(r_repo):
        out.write(f"OK       rendered repo config ({r_repo})\n")
    else:
        fail(f"rendered repo config missing at {r_repo}. Run ./install.")

    # 5. Global symlinks (per configured runtime in runtime.json)
    rt_cfg = load_runtime_config(cfg_dir) or {"runtimes": ["opencode"], "default": "opencode"}
    runtimes = rt_cfg.get("runtimes") or ["opencode"]
    out.write(f"OK       runtimes={','.join(runtimes)} default={rt_cfg.get('default', runtimes[0])}\n")
    owned = [repo, os.path.join(cfg_dir, "rendered")]
    if "opencode" in runtimes:
        plan, clashes, notes = build_link_plan(repo, cfg_dir, oc_dir, owned)
        for n in notes:
            out.write(n + "\n")
        for _, reason in clashes:
            fail(reason)
        linked_ok = 0
        for src, dst in plan:
            if os.path.islink(dst) and os.readlink(dst) == src and os.path.exists(src):
                linked_ok += 1
            else:
                fail(f"link missing or wrong: {dst} -> {src}")
        if linked_ok:
            out.write(f"OK       {linked_ok} global OpenCode links verified\n")
    if "pi" in runtimes:
        pi_pol = os.path.join(cfg_dir, "rendered", "pi", "policy.json")
        if os.path.isfile(pi_pol):
            out.write(f"OK       rendered Pi policy ({pi_pol})\n")
        else:
            fail(f"rendered Pi policy missing at {pi_pol}. Run ./install --runtime pi.")
        pi_plan, pi_clashes, pi_notes = build_pi_link_plan(repo, cfg_dir, pi_agent_dir(), owned)
        for n in pi_notes:
            out.write(n + "\n")
        for _, reason in pi_clashes:
            fail(reason)
        pi_ok = 0
        for src, dst in pi_plan:
            if os.path.islink(dst) and os.readlink(dst) == src and os.path.exists(src):
                pi_ok += 1
            else:
                fail(f"Pi link missing or wrong: {dst} -> {src}")
        if pi_ok:
            out.write(f"OK       {pi_ok} global Pi links verified\n")

    # 6. path.sh
    psh = os.path.join(cfg_dir, "path.sh")
    if os.path.isfile(psh):
        out.write(f"OK       saved PATH file ({psh})\n")
    else:
        fail(f"saved PATH file missing at {psh}. Run factory-path --refresh.")

    if fails:
        out.write(f"FAIL     {fails} check(s) failed.\n")
        return 1
    out.write("OK       all checks passed.\n")
    return 0


def cmd_remove(cfg_dir, purge, out):
    state_path = os.path.join(cfg_dir, "install-state.json")
    raw = read_text(state_path)
    if not raw:
        out.write(f"KEEP     no install-state.json at {state_path}; nothing to remove.\n")
        return 0
    try:
        state = json.loads(raw)
    except ValueError:
        out.write(f"FAIL     invalid install-state.json at {state_path}\n")
        return 1
    removed = 0
    for item in state.get("links", []):
        dst = item.get("link")
        src = item.get("target")
        if dst and os.path.islink(dst) and os.readlink(dst) == src:
            os.unlink(dst)
            out.write(f"DONE     removed link {dst}\n")
            removed += 1
    rdir = os.path.join(cfg_dir, "rendered")
    if os.path.isdir(rdir):
        shutil.rmtree(rdir)
        out.write(f"DONE     removed {rdir}\n")
        removed += 1
    for fn in ("kit-path", "path.sh", "install-state.json"):
        p = os.path.join(cfg_dir, fn)
        if os.path.isfile(p):
            os.remove(p)
            out.write(f"DONE     removed {p}\n")
            removed += 1
    if purge:
        for fn in ("models.json", "allowed-models.txt", "extra-permissions.json", "path.local", "languages.json"):
            p = os.path.join(cfg_dir, fn)
            if os.path.isfile(p):
                os.remove(p)
                out.write(f"DONE     purged {p}\n")
                removed += 1
    else:
        out.write(f"KEEP     models.json and extra-permissions.json kept in {cfg_dir} (pass --purge to remove)\n")
    out.write(f"{removed} actions\n")
    return 0


def print_manual_steps(repo, out, old_kit=None):
    out.write("\nManual steps (printed only; ./install never edits your shell or tool configs):\n")
    out.write(f'  1. Shell PATH (~/.zshrc or ~/.bashrc):\n     export PATH="{repo}/bin:$HOME/bin:$PATH"\n')
    out.write('  2. Worktrunk pre-start hook (~/.config/worktrunk/config.toml, merge do not replace):\n     pre-start = "factory-init --hook {{ worktree_path }}"\n')
    out.write('  3. OpenCode service PATH (if you run opencode service):\n     factory-path --print   # then run opencode service set env PATH ... and opencode service restart\n')
    out.write(f'  4. Optional Ghostty config:\n     config-file = {repo}/templates/factory.ghostty\n')
    if old_kit:
        out.write(f'  5. Old 4.5 kit folder was kept at {old_kit}. Remove it later if no longer needed:\n     rm -rf "{old_kit}"\n')


def main(argv):
    out = sys.stdout
    err = sys.stderr

    check_only = False
    dry_run = False
    reconfigure = False
    yes = False
    remove = False
    purge = False
    from_45 = None
    languages_arg = None
    skip_lang_check = False
    runtime_arg = None
    default_runtime_arg = None

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            out.write(__doc__.strip() + "\n")
            return 0
        elif a == "--check":
            check_only = True
        elif a == "--dry-run":
            dry_run = True
        elif a == "--reconfigure-models":
            reconfigure = True
        elif a == "--yes":
            yes = True
        elif a == "--remove":
            remove = True
        elif a == "--purge":
            purge = True
        elif a == "--from-45" and i + 1 < len(argv):
            i += 1
            from_45 = argv[i]
        elif a == "--languages" and i + 1 < len(argv):
            i += 1
            languages_arg = argv[i]
        elif a.startswith("--languages="):
            languages_arg = a.split("=", 1)[1]
        elif a == "--skip-lang-check":
            skip_lang_check = True
        elif a == "--runtime" and i + 1 < len(argv):
            i += 1
            runtime_arg = argv[i].strip().lower()
            if runtime_arg not in ("opencode", "pi", "both"):
                err.write("install: --runtime must be opencode, pi, or both.\n")
                return 2
        elif a.startswith("--runtime="):
            runtime_arg = a.split("=", 1)[1].strip().lower()
            if runtime_arg not in ("opencode", "pi", "both"):
                err.write("install: --runtime must be opencode, pi, or both.\n")
                return 2
        elif a == "--default-runtime" and i + 1 < len(argv):
            i += 1
            default_runtime_arg = argv[i].strip().lower()
            if default_runtime_arg not in ("opencode", "pi"):
                err.write("install: --default-runtime must be opencode or pi.\n")
                return 2
        elif a.startswith("--default-runtime="):
            default_runtime_arg = a.split("=", 1)[1].strip().lower()
            if default_runtime_arg not in ("opencode", "pi"):
                err.write("install: --default-runtime must be opencode or pi.\n")
                return 2
        else:
            err.write(f"install: unknown option {a}\n")
            return 2
        i += 1

    repo = repo_root()
    cfg_dir = factory_cfg_dir()
    oc_dir = opencode_cfg_dir()
    ver = read_version(repo) or "4.7"

    if remove:
        return cmd_remove(cfg_dir, purge, out)

    if check_only:
        return cmd_check(repo, cfg_dir, oc_dir, out)

    out.write(f"Software Factory {ver} install ({repo})\n")

    # Step 2: Prerequisites
    missing_req = check_prereqs(out)
    if missing_req:
        err.write(f"install: missing required tool(s): {', '.join(missing_req)}. Install them and run ./install again.\n")
        return 1

    actions = 0
    backup_dir = None
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not yes
    lang_interactive = interactive or (os.environ.get("FACTORY_FORCE_INTERACTIVE") == "1" and not yes)

    # Step 2b: Interactive language selection and missing-software check (never auto-installs)
    if not skip_lang_check:
        try:
            _, _, lang_changed = factory_lang_check.run_check(
                cfg_dir=cfg_dir,
                out=out,
                inp=sys.stdin,
                languages_arg=languages_arg,
                interactive=lang_interactive,
                dry_run=dry_run,
                version=ver,
            )
            actions += lang_changed
        except ValueError as exc:
            err.write(f"install: {exc}\n")
            return 2

    # Step 3: Detect old kit (4.5 migration or pre-4.5 refusal D4)
    old_kit, old_ver = detect_old_kit(repo, cfg_dir, explicit_from_45=from_45)
    migrated_from = None
    if old_kit:
        if old_ver == "MISSING":
            err.write(f"install: --from-45 folder does not exist: {old_kit}\n")
            return 1
        if old_ver == "NOT_A_KIT":
            err.write(f"install: --from-45 folder is not a Software Factory kit: {old_kit}\n")
            return 1
        vt = parse_version_tuple(old_ver)
        if vt is None or vt < (4, 5):
            err.write(
                f"install: found a version {old_ver} kit at {old_kit}. "
                "Kits older than 4.5 must upgrade to 4.5 first, then migrate to 4.6.\n"
            )
            return 1
        if vt == (4, 5):
            migrated_from = old_kit
            out.write(f"INFO     detected 4.5 kit at {old_kit}\n")
            actions += migrate_from_45(old_kit, cfg_dir, dry_run, out)
        elif vt == (4, 6):
            migrated_from = old_kit
            out.write(f"INFO     detected 4.6 kit at {old_kit} (in-place upgrade to {ver})\n")

    # Step 3b: Pre-install backup of the original global OpenCode config (one time only).
    # factory-uninstall restores it. A re-install never overwrites an existing backup.
    try:
        import factory_uninstall
        actions += factory_uninstall.save_preinstall_backup(dry_run, out)
    except ImportError:
        err.write("WARN     factory_uninstall.py is missing; no pre-install backup was saved.\n")
        factory_uninstall = None

    # Step 4: Clash check for global OpenCode links
    owned_prefixes = [repo, os.path.join(cfg_dir, "rendered")]
    if migrated_from:
        owned_prefixes.append(migrated_from)
    prev_kp = (read_text(os.path.join(cfg_dir, "kit-path")) or "").strip()
    if prev_kp:
        owned_prefixes.append(prev_kp)

    is_upgrade = bool(migrated_from or read_text(os.path.join(cfg_dir, "models.json")))
    runtimes, default_rt = resolve_runtimes(
        runtime_arg, default_runtime_arg, cfg_dir, interactive, out, is_upgrade=is_upgrade
    )
    pi_dir = pi_agent_dir()
    out.write(f"INFO     runtimes: {', '.join(runtimes)} (default: {default_rt})\n")

    plan, clashes, notes = [], [], []
    if "opencode" in runtimes:
        oc_plan, oc_clashes, oc_notes = build_link_plan(repo, cfg_dir, oc_dir, owned_prefixes)
        plan.extend(oc_plan)
        clashes.extend(oc_clashes)
        notes.extend(oc_notes)
    if "pi" in runtimes:
        pi_plan, pi_clashes, pi_notes = build_pi_link_plan(repo, cfg_dir, pi_dir, owned_prefixes)
        plan.extend(pi_plan)
        clashes.extend(pi_clashes)
        notes.extend(pi_notes)
    for n in notes:
        out.write(n + "\n")

    if clashes:
        for dst, reason in clashes:
            err.write(f"CLASH    {reason}\n")
        if dry_run:
            err.write("install: dry-run found clash(es). Resolve them before running ./install.\n")
            return 1
        if not interactive:
            err.write("install: stopped because of name clash(es). Nothing was changed.\n")
            return 1
        # Interactive prompt for each file/dir clash (never edit global opencode.json automatically)
        for dst, reason in clashes:
            if os.path.basename(dst) in ("opencode.json", "opencode.jsonc"):
                err.write(f"install: cannot auto-edit {dst}. Remove the conflicting agent entry and run ./install again.\n")
                return 1
            out.write(f"Back up {dst} to ~/factory-backup-<timestamp>/ and replace with factory link? [y/N]: ")
            out.flush()
            ans = (sys.stdin.readline() or "").strip().lower()
            if ans != "y":
                err.write("install: stopped by user. Nothing was changed.\n")
                return 1
        for dst, _ in clashes:
            backup_dir, bdst = backup_path(dst, backup_dir)
            out.write(f"DONE     backed up {dst} -> {bdst}\n")
            actions += 1

    # Step 5: Write kit-path
    kp_path = os.path.join(cfg_dir, "kit-path")
    want_kp = repo + "\n"
    cur_kp = read_text(kp_path)
    if cur_kp == want_kp:
        out.write(f"KEEP     kit-path ({repo})\n")
    elif dry_run:
        out.write(f"PLAN     write {kp_path} -> {repo}\n")
        actions += 1
    else:
        factory_lock.safe_atomic_write(kp_path, want_kp, root=cfg_dir)
        out.write(f"DONE     wrote {kp_path} -> {repo}\n")
        actions += 1

    # Step 5b: Write runtime.json
    rt_path = os.path.join(cfg_dir, "runtime.json")
    want_rt = json.dumps({"runtimes": runtimes, "default": default_rt}, indent=2, sort_keys=True) + "\n"
    if read_text(rt_path) == want_rt:
        out.write(f"KEEP     runtime.json ({', '.join(runtimes)}; default {default_rt})\n")
    elif dry_run:
        out.write(f"PLAN     write {rt_path}\n")
        actions += 1
    else:
        factory_lock.safe_atomic_write(rt_path, want_rt, root=cfg_dir)
        out.write(f"DONE     wrote {rt_path}\n")
        actions += 1

    # Step 6: Models
    saved_models = factory_models.load_saved_config(repo)
    if saved_models and not reconfigure:
        out.write(f"KEEP     models.json ({len(saved_models.get('agents', {}))} agents configured)\n")
    elif dry_run:
        out.write("PLAN     run factory-models setup\n")
        actions += 1
    else:
        rt_for_models = "both" if len(runtimes) == 2 else runtimes[0]
        m_args = [os.path.join(repo, "bin", "factory-python"), os.path.join(repo, "bin", "factory_models.py"), "setup", "--runtime", rt_for_models, "--kit", repo]
        if reconfigure:
            m_args.append("--reconfigure")
        if yes:
            m_args.append("--yes")
        r = subprocess.run(m_args)
        if r.returncode != 0:
            err.write("install: model setup failed. No broken config was written.\n")
            return r.returncode
        saved_models = factory_models.load_saved_config(repo)
        if not saved_models:
            err.write("install: models.json is still missing after model setup.\n")
            return 1
        actions += 1

    # Step 7: Render agents and repo config
    if saved_models:
        try:
            rres = factory_render.render_all(
                kit=repo,
                cfg=cfg_dir,
                models=saved_models.get("agents"),
                dry_run=dry_run,
                interactive=interactive,
                yes=yes,
                backup_dir=backup_dir,
            )
            backup_dir = rres["backup_dir"]
            for tag, rel, msg in rres["actions"]:
                out.write(f"{tag:8s} rendered/{rel} ({msg})\n")
            actions += rres["changed"]
        except RuntimeError as e:
            err.write(f"install: {e}\n")
            return 1

    # Step 8: Create/update global OpenCode symlinks and prune obsolete links
    state_path = os.path.join(cfg_dir, "install-state.json")
    prev_state = {}
    raw_state = read_text(state_path)
    if raw_state:
        try:
            prev_state = json.loads(raw_state)
        except ValueError:
            prev_state = {}
    prev_links = {item["link"]: item["target"] for item in prev_state.get("links", []) if "link" in item and "target" in item}
    desired_links = {dst: src for src, dst in plan}

    for src, dst in plan:
        if os.path.islink(dst) and os.readlink(dst) == src:
            out.write(f"KEEP     link {dst}\n")
        elif dry_run:
            out.write(f"PLAN     link {dst} -> {src}\n")
            actions += 1
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.lexists(dst):
                os.unlink(dst)
            os.symlink(src, dst)
            out.write(f"DONE     link {dst} -> {src}\n")
            actions += 1

    # Prune links previously made by ./install that are no longer in the plan
    for old_dst, old_src in sorted(prev_links.items()):
        if old_dst not in desired_links and os.path.islink(old_dst) and os.readlink(old_dst) == old_src:
            if dry_run:
                out.write(f"PLAN     remove obsolete link {old_dst}\n")
            else:
                os.unlink(old_dst)
                out.write(f"DONE     removed obsolete link {old_dst}\n")
            actions += 1

    # Step 8b: Link ~/.local/bin/factory-uninstall before the PATH refresh, so path.sh is stable on repeat runs.
    if factory_uninstall is not None:
        actions += factory_uninstall.link_local_bin(repo, dry_run, out)

    # Step 9: Refresh saved PATH (factory-path --refresh)
    psh = os.path.join(cfg_dir, "path.sh")
    old_psh = read_text(psh)
    if dry_run:
        if old_psh is None:
            out.write(f"PLAN     run factory-path --refresh ({psh})\n")
            actions += 1
        else:
            out.write(f"KEEP     {psh} (dry-run; would check via factory-path --refresh)\n")
    else:
        pr = subprocess.run(
            [os.path.join(repo, "bin", "factory-python"), os.path.join(repo, "bin", "factory-path"), "--refresh"],
            capture_output=True,
            text=True,
        )
        new_psh = read_text(psh)
        if pr.returncode != 0:
            err.write(f"WARN     factory-path --refresh failed: {pr.stderr.strip()}\n")
        elif new_psh != old_psh:
            out.write(f"DONE     updated {psh}\n")
            actions += 1
        else:
            out.write(f"KEEP     {psh} (unchanged)\n")

    # Step 10: Record install-state.json
    new_state = {
        "version": ver,
        "repo": repo,
        "links": [{"link": dst, "target": src} for src, dst in plan],
    }
    if not dry_run:
        new_state_txt = json.dumps(new_state, indent=2, sort_keys=True) + "\n"
        if read_text(state_path) != new_state_txt:
            factory_lock.safe_atomic_write(state_path, new_state_txt, root=cfg_dir)

    # Step 10b: Record the install manifest and the post-install OpenCode config hashes.
    if factory_uninstall is not None and not dry_run:
        factory_uninstall.record_post_install(repo, out)

    # Step 11: Print manual steps and action count
    print_manual_steps(repo, out, old_kit=migrated_from)
    out.write(f"\n{actions} actions\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
