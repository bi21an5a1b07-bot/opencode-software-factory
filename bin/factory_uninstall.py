#!/usr/bin/env python3
"""factory-uninstall: remove the Software Factory from this machine.

Usage:
  factory-uninstall             Show the planned actions, then ask for confirmation.
  factory-uninstall --dry-run   Print every planned action. Change nothing on disk.
  factory-uninstall --yes       Remove without a question (for a non-interactive run).
  factory-uninstall --help      Print this help text.

What it does:
  - Removes the global factory links in the OpenCode config folder (agents, commands,
    skills, plugins).
  - Removes the factory links in ~/.local/bin.
  - Removes only the factory PATH block or factory PATH lines from shell rc files.
  - Restores the original global OpenCode config from the pre-install backup, or
    strips only the factory entries when the backup is missing or the user changed
    settings that are not factory settings.
  - Removes the machine-local factory folder (~/.config/factory).
  - Never changes the factory repository (kit) folder.
  - Never changes per-repo .factory/ folders.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import os as _fl_os, sys as _fl_sys
_fl_kb = _fl_os.path.dirname(_fl_os.path.realpath(__file__))
if _fl_kb not in _fl_sys.path:
    _fl_sys.path.insert(0, _fl_kb)
import factory_lock  # noqa: E402

if sys.version_info < (3, 14):
    sys.stderr.write("factory-uninstall: Python 3.14 or newer is required.\n")
    sys.exit(1)

BACKUP_DIRNAME = "uninstall-backup"
MANIFEST_NAME = "uninstall-manifest.json"
META_NAME = "meta.json"
OC_CONFIG_NAMES = ("opencode.json", "opencode.jsonc", "config.json")
RC_FILES = (
    ".zshrc", ".zprofile", ".zshenv", ".zlogin",
    ".bashrc", ".bash_profile", ".bash_login", ".profile",
    os.path.join(".config", "fish", "config.fish"),
)
BLOCK_BEGIN = "# >>> software-factory >>>"
BLOCK_END = "# <<< software-factory <<<"
AGENT_PREFIX = "factory-"
HOME = os.path.expanduser("~")


def xdg_config():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")


def factory_cfg_dir():
    return os.path.join(xdg_config(), "factory")


def opencode_cfg_dir():
    return os.path.join(xdg_config(), "opencode")


def local_bin_dir():
    return os.path.join(HOME, ".local", "bin")


def kit_root():
    return os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))


def read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    raw = read_bytes(path)
    if raw is None:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def atomic_write_bytes(path, data, mode=None, root=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with factory_lock.safe_open_write(tmp, "wb", root=root) as f:
        f.write(data)
    if mode is not None:
        os.chmod(tmp, mode)
    os.replace(tmp, path)


def backup_dir():
    return os.path.join(factory_cfg_dir(), BACKUP_DIRNAME)


def manifest_path():
    return os.path.join(factory_cfg_dir(), MANIFEST_NAME)


def oc_config_paths():
    d = opencode_cfg_dir()
    return [os.path.join(d, n) for n in OC_CONFIG_NAMES]


# ---------------------------------------------------------------------------
# Installer side: pre-install backup and manifest (called by ./install)
# ---------------------------------------------------------------------------

def _oc_snapshot():
    snap = {}
    for p in oc_config_paths():
        data = read_bytes(p) if os.path.isfile(p) else None
        if data is None:
            snap[os.path.basename(p)] = {"existed": False}
        else:
            snap[os.path.basename(p)] = {
                "existed": True,
                "sha256": sha256_bytes(data),
                "mode": stat.S_IMODE(os.stat(p).st_mode),
            }
    return snap


def save_preinstall_backup(dry_run, out):
    """Save the original global OpenCode config one time. Never overwrite it."""
    bdir = backup_dir()
    meta_path = os.path.join(bdir, META_NAME)
    if os.path.isfile(meta_path):
        out.write(f"KEEP     pre-install OpenCode backup ({bdir})\n")
        return 0
    snap = _oc_snapshot()
    if dry_run:
        out.write(f"PLAN     save pre-install OpenCode backup to {bdir}\n")
        return 1
    os.makedirs(bdir, exist_ok=True)
    for p in oc_config_paths():
        name = os.path.basename(p)
        if snap[name]["existed"]:
            shutil.copy2(p, os.path.join(bdir, name))
    meta = {"version": 1, "original": snap, "post_install": None}
    atomic_write_bytes(meta_path, (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode("utf-8"), root=factory_cfg_dir())
    names = [n for n in OC_CONFIG_NAMES if snap[n]["existed"]]
    if names:
        out.write(f"DONE     saved pre-install OpenCode backup ({', '.join(names)}) to {bdir}\n")
    else:
        out.write(f"DONE     saved pre-install OpenCode backup (no global OpenCode config existed) to {bdir}\n")
    return 1


def local_bin_link_path():
    return os.path.join(local_bin_dir(), "factory-uninstall")


def _is_kit_link(path, kit):
    if not os.path.islink(path):
        return False
    tgt = os.readlink(path)
    if not os.path.isabs(tgt):
        tgt = os.path.join(os.path.dirname(path), tgt)
    real = os.path.realpath(tgt)
    return real == os.path.join(kit, "bin", "factory-uninstall") or tgt.endswith("/bin/factory-uninstall")


def link_local_bin(kit, dry_run, out):
    """Link ~/.local/bin/factory-uninstall to <kit>/bin/factory-uninstall."""
    link = local_bin_link_path()
    src = os.path.join(kit, "bin", "factory-uninstall")
    if os.path.islink(link) and os.readlink(link) == src:
        out.write(f"KEEP     link {link}\n")
        return 0
    if os.path.lexists(link) and not _is_kit_link(link, kit):
        out.write(f"WARN     {link} exists and is not a factory link. Left unchanged.\n")
        return 0
    if dry_run:
        out.write(f"PLAN     link {link} -> {src}\n")
        return 1
    os.makedirs(os.path.dirname(link), exist_ok=True)
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink(src, link)
    out.write(f"DONE     link {link} -> {src}\n")
    return 1


def record_post_install(kit, out):
    """Record the post-install OpenCode config hashes and the install manifest."""
    bdir = backup_dir()
    meta_path = os.path.join(bdir, META_NAME)
    meta = read_json(meta_path)
    # FU-1: record the post-install snapshot only one time (first install). A re-install
    # never overwrites it, so user edits made after the first install stay detectable.
    if isinstance(meta, dict) and meta.get("post_install") is None:
        meta["post_install"] = _oc_snapshot()
        atomic_write_bytes(meta_path, (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode("utf-8"), root=factory_cfg_dir())
    cfg = factory_cfg_dir()
    links = []
    state = read_json(os.path.join(cfg, "install-state.json"))
    if isinstance(state, dict):
        links = [i for i in state.get("links", []) if isinstance(i, dict)]
    manifest = {
        "version": 1,
        "kit": kit,
        "opencode_links": links,
        "local_bin_links": [local_bin_link_path()] if _is_kit_link(local_bin_link_path(), kit) else [],
        "rc_files_edited_by_install": [],
        "factory_dirs": [cfg],
        "note": "./install never edits shell rc files and never edits the global OpenCode config.",
    }
    atomic_write_bytes(manifest_path(), (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"), root=factory_cfg_dir())


# ---------------------------------------------------------------------------
# JSONC helpers: find top-level members and remove members without a rewrite
# ---------------------------------------------------------------------------

def _skip_ws_comments(t, i):
    n = len(t)
    while i < n:
        c = t[i]
        if c in " \t\r\n":
            i += 1
        elif t.startswith("//", i):
            j = t.find("\n", i)
            i = n if j < 0 else j + 1
        elif t.startswith("/*", i):
            j = t.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            break
    return i


def _scan_string(t, i):
    n = len(t)
    i += 1
    while i < n:
        if t[i] == "\\":
            i += 2
            continue
        if t[i] == '"':
            return i + 1
        i += 1
    raise ValueError("unterminated string")


def _scan_value(t, i):
    n = len(t)
    if t[i] == '"':
        return _scan_string(t, i)
    if t[i] in "{[":
        depth = 0
        while i < n:
            c = t[i]
            if c == '"':
                i = _scan_string(t, i)
                continue
            if t.startswith("//", i) or t.startswith("/*", i):
                i = _skip_ws_comments(t, i)
                continue
            if c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        raise ValueError("unterminated container")
    j = i
    while j < n and t[j] not in ",}] \t\r\n" and not t.startswith("//", j) and not t.startswith("/*", j):
        j += 1
    if j == i:
        raise ValueError("empty value")
    return j


def top_level_members(t):
    """Return (open_index, close_index, members). Each member: dict(key, start, key_start, value_start, end)."""
    i = _skip_ws_comments(t, 0)
    if i >= len(t) or t[i] != "{":
        raise ValueError("top level is not an object")
    open_i = i
    i += 1
    members = []
    while True:
        i = _skip_ws_comments(t, i)
        if i >= len(t):
            raise ValueError("unterminated object")
        if t[i] == "}":
            return open_i, i, members
        start = i
        if t[i] != '"':
            raise ValueError("expected key")
        kend = _scan_string(t, i)
        key = json.loads(t[i:kend])
        j = _skip_ws_comments(t, kend)
        if j >= len(t) or t[j] != ":":
            raise ValueError("expected colon")
        vs = _skip_ws_comments(t, j + 1)
        ve = _scan_value(t, vs)
        members.append({"key": key, "start": start, "value_start": vs, "end": ve})
        i = _skip_ws_comments(t, ve)
        if i < len(t) and t[i] == ",":
            i += 1
        elif i < len(t) and t[i] == "}":
            return open_i, i, members
        else:
            raise ValueError("expected comma or end of object")


def parse_jsonc(t):
    """Parse JSONC text to Python data (comments and trailing commas removed)."""
    out = []
    i = 0
    n = len(t)
    while i < n:
        c = t[i]
        if c == '"':
            j = _scan_string(t, i)
            out.append(t[i:j])
            i = j
            continue
        if t.startswith("//", i):
            j = t.find("\n", i)
            i = n if j < 0 else j
            continue
        if t.startswith("/*", i):
            j = t.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c == ",":
            k = _skip_ws_comments(t, i + 1)
            if k < n and t[k] in "}]":
                i += 1
                continue
        out.append(c)
        i += 1
    return json.loads("".join(out))


def remove_member_spans(t, members, drop_idx):
    """Remove members by index. Text outside the removed members stays byte-for-byte.

    Adjacent dropped members are removed as one run, so the spans never overlap.
    A run followed by a kept member takes the separators after it. A trailing run
    takes the separators before it. If every member is dropped, only the member
    text is removed and the braces stay.
    """
    drop = sorted(set(drop_idx))
    if not drop:
        return t
    n = len(members)
    runs = []
    for k in drop:
        if runs and k == runs[-1][1] + 1:
            runs[-1][1] = k
        else:
            runs.append([k, k])
    spans = []
    for i, j in runs:
        if i == 0 and j == n - 1:
            spans.append((members[0]["start"], members[n - 1]["end"]))
        elif j + 1 < n:
            spans.append((members[i]["start"], members[j + 1]["start"]))
        else:
            spans.append((members[i - 1]["end"], members[j]["end"]))
    for x in range(1, len(spans)):
        if spans[x][0] < spans[x - 1][1]:
            raise ValueError("overlapping removal spans")
    res = t
    for a, b in sorted(spans, reverse=True):
        res = res[:a] + res[b:]
    return res


def object_is_empty(text_value):
    try:
        v = parse_jsonc(text_value)
    except ValueError:
        return False
    return isinstance(v, dict) and not v


# ---------------------------------------------------------------------------
# Factory ownership tests for the global OpenCode config
# ---------------------------------------------------------------------------

def _factory_name(k):
    return isinstance(k, str) and (k == "factory" or k.startswith("factory-"))


def _plugin_path(v):
    if isinstance(v, str):
        return v
    if isinstance(v, list) and v and isinstance(v[0], str):
        return v[0]
    return None


def _is_factory_plugin(v):
    """True only for the factory plugin file (factory-path.js) or a path inside the kit or ~/.config/factory."""
    path = _plugin_path(v)
    if path is None:
        return False
    p = path.strip()
    if p.startswith("file://"):
        p = p[len("file://"):]
    base = os.path.basename(p.rstrip("/"))
    if base == "factory-path.js":
        return True
    expanded = p
    if expanded.startswith("~/"):
        expanded = os.path.join(HOME, expanded[2:])
    roots = [kit_root(), factory_cfg_dir(), os.path.join(factory_cfg_dir(), "rendered")]
    man = read_json(manifest_path())
    if isinstance(man, dict) and isinstance(man.get("kit"), str):
        roots.append(man["kit"])
    kp = read_bytes(os.path.join(factory_cfg_dir(), "kit-path"))
    if kp and kp.strip():
        roots.append(kp.decode("utf-8", "replace").strip())
    if os.path.isabs(expanded):
        for r in roots:
            r = r.rstrip("/")
            if r and (expanded == r or expanded.startswith(r + "/")):
                return True
    return False


def factory_owned_top_key(key, value):
    """True when a whole top-level key belongs to the factory."""
    if key == "default_agent" and isinstance(value, str) and value.startswith(AGENT_PREFIX):
        return True
    if key == "instructions" and isinstance(value, list) and value and all(
        isinstance(x, str) and ("factory-kit" in x or x == ".factory/notes.md") for x in value
    ):
        return True
    if key in ("plugin", "plugins") and isinstance(value, list) and value and all(
        _is_factory_plugin(x) for x in value
    ):
        return True
    return False


def strip_factory_entries(text):
    """Remove only factory-owned entries from a global OpenCode config text.

    Returns (new_text, removed_descriptions, ok). Other bytes stay unchanged.
    """
    removed = []
    try:
        _, _, members = top_level_members(text)
    except ValueError:
        return text, removed, False
    drop = []
    replacements = {}
    for idx, m in enumerate(members):
        key = m["key"]
        vtext = text[m["value_start"]:m["end"]]
        try:
            value = parse_jsonc(vtext)
        except ValueError:
            return text, removed, False
        if factory_owned_top_key(key, value):
            drop.append(idx)
            removed.append(key)
            continue
        if key in ("agent", "agents", "command", "commands", "mode", "modes") and isinstance(value, dict):
            try:
                _, _, sub = top_level_members(vtext)
            except ValueError:
                return text, removed, False
            sub_drop = [j for j, sm in enumerate(sub) if _factory_name(sm["key"])]
            if sub_drop:
                new_v = remove_member_spans(vtext, sub, sub_drop)
                for j in sub_drop:
                    removed.append(f"{key}.{sub[j]['key']}")
                if object_is_empty(new_v):
                    drop.append(idx)
                    removed.append(key)
                else:
                    replacements[idx] = new_v
        elif key in ("plugin", "plugins") and isinstance(value, list):
            kept = [x for x in value if not _is_factory_plugin(x)]
            if len(kept) != len(value):
                removed.append(f"{key} (factory plugin entries)")
                if kept:
                    replacements[idx] = json.dumps(kept)
                else:
                    drop.append(idx)
                    removed.append(key)
        elif key == "instructions" and isinstance(value, list):
            kept = [x for x in value if not (isinstance(x, str) and ("factory-kit" in x or x == ".factory/notes.md"))]
            if len(kept) != len(value):
                removed.append("instructions (factory entries)")
                if kept:
                    replacements[idx] = json.dumps(kept)
                else:
                    drop.append(idx)
                    removed.append("instructions")
    # Apply replacements first (they do not change member positions outside the value).
    new_text = text
    for idx in sorted(replacements, reverse=True):
        m = members[idx]
        new_text = new_text[:m["value_start"]] + replacements[idx] + new_text[m["end"]:]
    if drop:
        try:
            _, _, members2 = top_level_members(new_text)
        except ValueError:
            return text, removed, False
        drop2 = [j for j in drop if j < len(members2) and members2[j]["key"] == members[j]["key"]]
        if len(drop2) != len(drop) or len(members2) != len(members):
            return text, removed, False
        try:
            new_text = remove_member_spans(new_text, members2, drop2)
        except ValueError:
            return text, removed, False
    if removed:
        try:
            parse_jsonc(new_text)
        except ValueError:
            # Never write a result that does not parse.
            return text, removed, False
    return new_text, removed, True


# ---------------------------------------------------------------------------
# Uninstall planning
# ---------------------------------------------------------------------------

class Plan:
    def __init__(self):
        self.items = []   # (kind, path, detail, payload)
        self.notes = []

    def add(self, kind, path, detail="", payload=None):
        self.items.append((kind, path, detail, payload))


def _known_kits(kit):
    kits = [kit]
    kp = read_bytes(os.path.join(factory_cfg_dir(), "kit-path"))
    if kp:
        p = kp.decode("utf-8", "replace").strip()
        if p:
            kits.append(os.path.realpath(p))
            kits.append(p)
    st = read_json(os.path.join(factory_cfg_dir(), "install-state.json"))
    if isinstance(st, dict) and isinstance(st.get("repo"), str):
        kits.append(st["repo"])
    man = read_json(manifest_path())
    if isinstance(man, dict) and isinstance(man.get("kit"), str):
        kits.append(man["kit"])
    out = []
    for k in kits:
        k = k.rstrip("/")
        if k and k not in out:
            out.append(k)
    return out


def _link_target_abs(path):
    tgt = os.readlink(path)
    if not os.path.isabs(tgt):
        tgt = os.path.normpath(os.path.join(os.path.dirname(path), tgt))
    return tgt


def _under(path, roots):
    for r in roots:
        if path == r or path.startswith(r.rstrip("/") + "/"):
            return True
    return False


def _factory_roots(kits):
    roots = list(kits)
    roots.append(os.path.join(factory_cfg_dir(), "rendered"))
    roots.append(factory_cfg_dir())
    return roots


def plan_opencode_links(plan, kits):
    oc = opencode_cfg_dir()
    roots = _factory_roots(kits)
    found = []
    state = read_json(os.path.join(factory_cfg_dir(), "install-state.json"))
    recorded = {}
    if isinstance(state, dict):
        for i in state.get("links", []):
            if isinstance(i, dict) and "link" in i and "target" in i:
                recorded[i["link"]] = i["target"]
    man = read_json(manifest_path())
    if isinstance(man, dict):
        for i in man.get("opencode_links", []):
            if isinstance(i, dict) and "link" in i and "target" in i:
                recorded.setdefault(i["link"], i["target"])
    for link, target in sorted(recorded.items()):
        if os.path.islink(link) and os.readlink(link) == target:
            found.append(link)
    # Known factory names, also when no manifest or state exists.
    for sub, pat in (("agents", r"factory-.*\.md"), ("commands", r"factory.*\.md"), ("plugins", r"factory.*\.js")):
        d = os.path.join(oc, sub)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if re.fullmatch(pat, fn) and os.path.islink(p) and _under(_link_target_abs(p), roots):
                if p not in found:
                    found.append(p)
    d = os.path.join(oc, "skills")
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if os.path.islink(p) and _under(_link_target_abs(p), roots) and p not in found:
                found.append(p)
    for sub in ("agents", "commands", "plugins", "skills"):
        d = os.path.join(oc, sub)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if os.path.islink(p) and p not in found and _under(_link_target_abs(p), roots):
                found.append(p)
    for p in found:
        plan.add("unlink", p, "factory link in the OpenCode config folder")
    return found


def _verified_kit_bins(kits):
    """bin/ folders of verified factory kits: this kit, and recorded kits that contain install and bin/factory-uninstall."""
    out = []
    root = kit_root()
    for k in kits:
        k = k.rstrip("/")
        if not k:
            continue
        if os.path.realpath(k) == root or (
            os.path.isfile(os.path.join(k, "install")) and os.path.isfile(os.path.join(k, "bin", "factory-uninstall"))
        ):
            for b in (os.path.join(k, "bin"), os.path.realpath(os.path.join(k, "bin"))):
                if b not in out:
                    out.append(b)
    for b in (os.path.join(root, "bin"), os.path.realpath(os.path.join(root, "bin"))):
        if b not in out:
            out.append(b)
    return out


def plan_local_bin(plan, kits):
    d = local_bin_dir()
    found = []
    if not os.path.isdir(d):
        return found
    kit_bins = _verified_kit_bins(kits)
    recorded = set()
    man = read_json(manifest_path())
    if isinstance(man, dict):
        for x in man.get("local_bin_links", []):
            if isinstance(x, str):
                recorded.add(x)

    def in_kit_bin(target):
        for b in kit_bins:
            if target.startswith(b.rstrip("/") + "/"):
                return True
        return False

    for fn in sorted(os.listdir(d)):
        p = os.path.join(d, fn)
        if not os.path.islink(p):
            continue
        tgt = _link_target_abs(p)
        real = os.path.realpath(tgt)
        points_into_kit = in_kit_bin(tgt) or in_kit_bin(real)
        if not points_into_kit:
            continue
        base = os.path.basename(tgt)
        if not (base == "factory" or base.startswith("factory-") or base.startswith("factory_")):
            continue
        # Target is inside a verified kit bin/. A recorded link must also still point there (checked above).
        if p in recorded or points_into_kit:
            found.append(p)
    for p in found:
        plan.add("unlink", p, "factory link in ~/.local/bin (the target in the kit folder stays)")
    return found


def _rc_paths():
    out = []
    for rel in RC_FILES:
        p = os.path.join(HOME, rel)
        if os.path.isfile(p):
            real = os.path.realpath(p)
            if real not in out:
                out.append(real)
    return out


def factory_install_markers_present():
    """True when ./install ran on this machine (manifest, backup, kit-path, or install state exists)."""
    cfg = factory_cfg_dir()
    for p in (
        manifest_path(),
        os.path.join(backup_dir(), META_NAME),
        os.path.join(cfg, "kit-path"),
        os.path.join(cfg, "install-state.json"),
    ):
        if os.path.isfile(p):
            return True
    return False


def clean_rc_text(text, kits, remove_lines=True):
    """Return (new_text, removed_count). Removes factory blocks and, when remove_lines is true, factory PATH lines."""
    lines = text.splitlines(keepends=True)
    kit_bins = []
    for k in kits:
        kit_bins.extend([k + "/bin", k.replace(HOME, "~", 1) + "/bin" if k.startswith(HOME) else k + "/bin",
                         k.replace(HOME, "$HOME", 1) + "/bin" if k.startswith(HOME) else k + "/bin"])
    out = []
    removed = 0
    in_block = False
    for ln in lines:
        s = ln.strip()
        if s == BLOCK_BEGIN:
            in_block = True
            removed += 1
            continue
        if in_block:
            removed += 1
            if s == BLOCK_END:
                in_block = False
            continue
        if s.startswith("#"):
            out.append(ln)
            continue
        is_factory = False
        if ("PATH" in s or s.startswith(".") or s.startswith("source")) and (
            any(b in s for b in kit_bins) or ".config/factory/path.sh" in s or "/factory/path.sh" in s
        ):
            if re.match(r"^(export\s+PATH=|set\s+-gx\s+PATH|fish_add_path\b|\.|source\b|PATH=)", s):
                is_factory = True
        if is_factory and remove_lines:
            removed += 1
            continue
        out.append(ln)
    if in_block:
        # Block without end marker: keep the file unchanged for safety.
        return text, 0
    return "".join(out), removed


def plan_rc(plan, kits):
    for p in _rc_paths():
        data = read_bytes(p)
        if data is None:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        new, n = clean_rc_text(text, kits, remove_lines=factory_install_markers_present())
        if n and new != text:
            plan.add("rewrite", p, f"remove {n} factory line(s) from the shell rc file", new.encode("utf-8"))


def plan_opencode_config(plan):
    """Decide restore or strip for each global OpenCode config file."""
    meta = read_json(os.path.join(backup_dir(), META_NAME))
    have_backup = isinstance(meta, dict) and isinstance(meta.get("original"), dict)
    for p in oc_config_paths():
        name = os.path.basename(p)
        cur = read_bytes(p) if os.path.isfile(p) and not os.path.islink(p) else None
        if os.path.islink(p):
            plan.notes.append(f"KEEP     {p} is a symlink. Left unchanged.")
            continue
        if not have_backup:
            if cur is None:
                continue
            text = cur.decode("utf-8", "replace")
            new, removed, ok = strip_factory_entries(text)
            if not ok:
                plan.notes.append(f"KEEP     {p}: cannot parse it safely. Left unchanged.")
            elif removed:
                plan.add("rewrite", p, "STRIPPED factory entries (no pre-install backup): " + ", ".join(removed),
                         new.encode("utf-8"))
            else:
                plan.notes.append(f"KEEP     {p}: no factory entries (no pre-install backup).")
            continue
        orig = meta["original"].get(name, {"existed": False})
        post = (meta.get("post_install") or {}).get(name)
        bfile = os.path.join(backup_dir(), name)
        if orig.get("existed"):
            ob = read_bytes(bfile)
            if ob is None:
                # Backup file lost: fall back to strip.
                if cur is None:
                    continue
                new, removed, ok = strip_factory_entries(cur.decode("utf-8", "replace"))
                if ok and removed:
                    plan.add("rewrite", p, "STRIPPED factory entries (backup file missing): " + ", ".join(removed),
                             new.encode("utf-8"))
                continue
            if cur is not None and cur == ob:
                plan.notes.append(f"RESTORED {p}: already the original OpenCode config (byte-for-byte).")
                continue
            unchanged = False
            if post is not None:
                if not post.get("existed"):
                    unchanged = cur is None
                elif cur is not None and sha256_bytes(cur) == post.get("sha256"):
                    unchanged = True
            if cur is None:
                # FU-5: the user deleted the config after install. Do not restore the old backup.
                plan.notes.append(f"KEEP     {p}: absent now (deleted after install). The pre-install backup is not restored.")
                continue
            if unchanged:
                plan.add("restore", p, f"RESTORED original OpenCode config byte-for-byte from {bfile}",
                         (ob, orig.get("mode")))
                continue
            new, removed, ok = strip_factory_entries(cur.decode("utf-8", "replace"))
            if not ok:
                plan.notes.append(f"KEEP     {p}: changed after install and cannot be parsed safely. Left unchanged.")
            elif removed:
                plan.add("rewrite", p, "STRIPPED factory entries (the file changed after install, so the backup "
                         "is not restored over your changes): " + ", ".join(removed), new.encode("utf-8"))
            else:
                plan.notes.append(f"KEEP     {p}: changed after install and has no factory entries. Left unchanged.")
        else:
            if cur is None:
                plan.notes.append(f"KEEP     {p}: absent before install and absent now.")
                continue
            unchanged = post is not None and post.get("existed") and sha256_bytes(cur) == post.get("sha256")
            text = cur.decode("utf-8", "replace")
            if unchanged:
                plan.add("delete", p, "REMOVED factory-created OpenCode config (none existed before install)")
                continue
            new, removed, ok = strip_factory_entries(text)
            if not ok:
                plan.notes.append(f"KEEP     {p}: cannot parse it safely. Left unchanged.")
            elif removed:
                if not new.strip() or object_is_empty(new):
                    plan.add("delete", p, "REMOVED factory-created OpenCode config (none existed before install; "
                             "only factory entries were in it)")
                else:
                    plan.add("rewrite", p, "STRIPPED factory entries (the file changed after install): "
                             + ", ".join(removed), new.encode("utf-8"))
            else:
                plan.notes.append(f"KEEP     {p}: created after install and has no factory entries. Left unchanged.")


def plan_factory_dir(plan):
    cfg = factory_cfg_dir()
    if os.path.lexists(cfg):
        plan.add("rmtree", cfg, "machine-local factory folder (after the restore)")


def build_plan():
    kit = kit_root()
    kits = _known_kits(kit)
    plan = Plan()
    plan_opencode_links(plan, kits)
    plan_local_bin(plan, kits)
    plan_rc(plan, kits)
    plan_opencode_config(plan)
    plan_factory_dir(plan)
    return plan


def describe(kind, path, detail, dry):
    verb = {
        "unlink": "remove link",
        "rewrite": "rewrite",
        "restore": "restore",
        "delete": "remove file",
        "rmtree": "remove folder",
    }[kind]
    tag = "PLAN    " if dry else "DONE    "
    return f"{tag} {verb} {path}" + (f" ({detail})" if detail else "")


def apply_item(kind, path, payload):
    if kind == "unlink":
        if os.path.islink(path):
            os.unlink(path)
    elif kind == "rewrite":
        mode = stat.S_IMODE(os.stat(path).st_mode)
        atomic_write_bytes(path, payload, mode, root=factory_lock.write_root(path))
    elif kind == "restore":
        data, mode = payload
        atomic_write_bytes(path, data, mode, root=factory_lock.write_root(path))
    elif kind == "delete":
        if os.path.isfile(path):
            os.remove(path)
    elif kind == "rmtree":
        if os.path.islink(path):
            os.unlink(path)
        elif os.path.isdir(path):
            shutil.rmtree(path)


def remove_empty_dirs():
    oc = opencode_cfg_dir()
    removed = []
    for sub in ("agents", "commands", "skills", "plugins"):
        d = os.path.join(oc, sub)
        try:
            if os.path.isdir(d) and not os.path.islink(d) and not os.listdir(d):
                os.rmdir(d)
                removed.append(d)
        except OSError:
            pass
    d = local_bin_dir()
    try:
        if os.path.isdir(d) and not os.path.islink(d) and not os.listdir(d):
            os.rmdir(d)
            removed.append(d)
    except OSError:
        pass
    return removed


HELP = __doc__.strip()


def main(argv):
    out = sys.stdout
    dry = False
    yes = False
    for a in argv:
        if a in ("-h", "--help"):
            out.write(HELP + "\n")
            return 0
        if a == "--dry-run":
            dry = True
        elif a in ("--yes", "-y"):
            yes = True
        else:
            sys.stderr.write(f"factory-uninstall: unknown option {a}\n")
            return 2

    kit = kit_root()
    out.write(f"Software Factory uninstall (kit folder kept unchanged: {kit})\n")
    plan = build_plan()
    if not plan.items:
        for n in plan.notes:
            out.write(n + "\n")
        out.write("Nothing to remove. The Software Factory is already uninstalled.\n")
        out.write("Note: per-repo .factory/ folders are left alone.\n")
        return 0

    for kind, path, detail, _ in plan.items:
        out.write(describe(kind, path, detail, True) + "\n")
    for n in plan.notes:
        out.write(n + "\n")

    if dry:
        out.write(f"\n{len(plan.items)} planned actions. Dry run: nothing was changed.\n")
        out.write("Note: per-repo .factory/ folders are left alone.\n")
        return 0

    if not yes:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            sys.stderr.write("factory-uninstall: not interactive. Nothing was changed. Run factory-uninstall --yes to continue.\n")
            return 1
        out.write("Remove the Software Factory from this machine and restore the OpenCode settings? [y/N]: ")
        out.flush()
        ans = (sys.stdin.readline() or "").strip().lower()
        if ans not in ("y", "yes"):
            out.write("factory-uninstall: stopped. Nothing was changed.\n")
            return 1

    done = 0
    for kind, path, detail, payload in plan.items:
        try:
            apply_item(kind, path, payload)
            out.write(describe(kind, path, detail, False) + "\n")
            done += 1
        except OSError as e:
            sys.stderr.write(f"FAIL     {path}: {e}\n")
    for d in remove_empty_dirs():
        out.write(f"DONE     removed empty folder {d}\n")
    out.write(f"\n{done} actions\n")
    out.write(f"The kit folder {kit} was not changed.\n")
    out.write("Note: per-repo .factory/ folders are left alone.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
