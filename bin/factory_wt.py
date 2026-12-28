#!/usr/bin/env python3
"""factory_wt.py: configure Worktrunk to copy gitignored vendored dependencies into new worktrees.

Usage:
  factory_wt.py [--check] [DIR]

factory-init runs this in the main or master worktree of a project. The script finds
gitignored vendored dependency directories (for example node_modules, .venv, an ignored
vendor/) and then:
  1. adds each directory to .worktreeinclude (only missing lines, user lines stay);
  2. adds the project hook  copy-vendored = "wt step copy-ignored --require-include"
     to the pre-start hook in .config/wt.toml (the Worktrunk project config).
When no such directory exists, it writes nothing. It never removes or rewrites a user
line, never installs tools, and uses only the Python standard library (Python 3.14+).
--check prints what a run would change and writes nothing.
"""
import os
import re
import sys
import tomllib
import os as _fl_os, sys as _fl_sys
_fl_kb = _fl_os.path.dirname(_fl_os.path.realpath(__file__))
if _fl_kb not in _fl_sys.path:
    _fl_sys.path.insert(0, _fl_kb)
import factory_lock  # noqa: E402
import factory_git  # noqa: E402

if sys.version_info < (3, 14):
    sys.stderr.write("factory_wt.py: Python 3.14 or newer is required.\n")
    sys.exit(2)

WT_CONFIG = ".config/wt.toml"
INCLUDE = ".worktreeinclude"
HOOK_KEY = "copy-vendored"
HOOK_CMD = "wt step copy-ignored --require-include"
HOOK_LINE = f'{HOOK_KEY} = "{HOOK_CMD}"'
MARK_WT = "# factory-init: copy gitignored vendored dependencies into each new worktree."
MARK_INC = "# factory-init: gitignored vendored dependency directories for wt step copy-ignored."

JS_MARKERS = ("package.json", "pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lock", "bun.lockb")
PY_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "uv.lock", "poetry.lock")
VENDOR_MARKERS = ("go.mod", "composer.json", "Gemfile", "Cargo.toml", "composer.lock", "Gemfile.lock")

# Directories never entered while scanning (dependency trees, build output, VCS data).
PRUNE = {
    ".git", "node_modules", ".venv", "venv", "vendor", ".bundle", "deps", "_build",
    ".pnpm-store", ".yarn", "dist", "build", "target", ".next", "coverage", "__pycache__",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".factory", ".opencode",
    "Pods", ".gradle", ".idea", ".cache",
}
MAX_DEPTH = 6


def git(root, *args):
    p = factory_git.run_git(["-C", root, *args], text=True)
    return p.returncode, p.stdout


def ignored(root, rel):
    # A pattern such as "node_modules/" matches only a directory. When the directory is
    # not created yet, Git does not know it is a directory, so also ask with a slash.
    for cand in (rel, rel + "/"):
        rc, _ = git(root, "check-ignore", "-q", "--", cand)
        if rc == 0:
            return True
    return False


def tracked_under(root, rel):
    rc, out = git(root, "ls-files", "-z", "--", rel)
    return rc == 0 and out != ""


def tracked_file(root, rel):
    rc, out = git(root, "ls-files", "--", rel)
    return rc == 0 and out.strip() != ""


def has_marker(d, markers, req_glob=False):
    for m in markers:
        if os.path.isfile(os.path.join(d, m)):
            return True
    if req_glob:
        try:
            for n in os.listdir(d):
                if n.startswith("requirements") and n.endswith(".txt"):
                    return True
        except OSError:
            pass
    return False


def scan_dirs(root):
    """Yield (abs_dir, depth) for the root and its subdirectories, pruning dependency trees."""
    stack = [(root, 0)]
    while stack:
        d, depth = stack.pop()
        yield d, depth
        if depth >= MAX_DEPTH:
            continue
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            continue
        for e in entries:
            # Every vendored dependency directory name is pruned, also .bundle.
            if e.name in PRUNE:
                continue
            # Other hidden folders (.config, .github) are not project folders to scan.
            if e.name.startswith("."):
                continue
            try:
                if e.is_dir(follow_symlinks=False):
                    stack.append((e.path, depth + 1))
            except OSError:
                continue


def exists_dir(p):
    return os.path.isdir(p) and not os.path.islink(p)


def detect(root):
    """Return sorted .worktreeinclude patterns for gitignored vendored dependency directories."""
    found = set()

    def consider(parent, name, kind):
        full = os.path.join(parent, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        if os.path.lexists(full):
            if not exists_dir(full):
                return
        else:
            # Not created yet: only when the project declares it through a marker.
            if kind == "js" and not has_marker(parent, JS_MARKERS):
                return
            if kind == "py" and not has_marker(parent, PY_MARKERS, True):
                return
            if kind == "vendor" and not has_marker(parent, VENDOR_MARKERS):
                return
            if kind == "bundle" and not os.path.isfile(os.path.join(parent, "Gemfile")):
                return
            if kind == "deps" and not os.path.isfile(os.path.join(parent, "mix.exs")):
                return
            if kind == "pnpm" and not has_marker(parent, ("pnpm-lock.yaml",)):
                return
            if kind == "yarncache" and not has_marker(parent, ("yarn.lock",)):
                return
        if tracked_under(root, rel):
            return
        if not ignored(root, rel):
            return
        found.add("/" + escape_pattern(rel) + "/")

    for d, _depth in scan_dirs(root):
        consider(d, "node_modules", "js")
        consider(d, ".venv", "py")
        consider(d, "venv", "py")
        consider(d, "vendor", "vendor")
        consider(d, ".bundle", "bundle")
        consider(d, "deps", "deps")
        consider(d, ".pnpm-store", "pnpm")
        consider(d, ".yarn/cache", "yarncache")
    return sorted(found)


def escape_pattern(rel):
    out = []
    for ch in rel:
        if ch in "\\*?[]!# ":
            out.append("\\")
        out.append(ch)
    return "".join(out)


# ---------------- .worktreeinclude ----------------

def norm_pattern(line):
    """Return (anchored, path) for one .worktreeinclude or include pattern.

    A pattern is anchored to the repository root when it starts with "/" or has a
    "/" inside it (gitignore rules). "node_modules" and "node_modules/" are not
    anchored and match in every folder. "**/node_modules/" is not anchored either.
    A trailing "/" is removed."""
    t = line.strip()
    if t.endswith("/"):
        t = t[:-1]
    anchored = t.startswith("/")
    if anchored:
        t = t[1:]
    if t.startswith("**/"):
        t = t[3:]
    elif "/" in t:
        anchored = True
    return anchored, t


def covers(existing, detected):
    """True when an existing positive pattern already selects the detected path.

    detected is a generated pattern such as "/packages/web/node_modules/".
    An anchored existing pattern matches only the same path. An unanchored one
    matches that name in every folder."""
    anchored, core = norm_pattern(existing)
    _a, want = norm_pattern(detected)
    if core in ("*", "**"):
        return True
    if anchored:
        return core == want
    return want == core or want.endswith("/" + core)


def excludes(negated, detected):
    """True when a negated user pattern ("!...") excludes the detected path."""
    _a, want = norm_pattern(detected)
    for n in negated:
        _anch, core = norm_pattern(n)
        if want == core or want.endswith("/" + core):
            return True
    return False


def plan_include(root, patterns):
    """Return (new_text or None, notes, aborted).

    new_text is the full new content, or the old content when nothing is missing.
    aborted is True when .worktreeinclude cannot be used (not a regular file)."""
    path = os.path.join(root, INCLUDE)
    if os.path.islink(path) or (os.path.exists(path) and not os.path.isfile(path)):
        return None, [f"{INCLUDE} is not a regular file. Not changed."], True
    old = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    have = []
    negated = []
    for line in old.splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        if t.startswith("!"):
            negated.append(t[1:])
            continue
        have.append(t)
    missing = []
    notes = []
    for p in patterns:
        if any(covers(h, p) for h in have):
            continue
        if excludes(negated, p):
            notes.append(f"{INCLUDE} excludes {p} with a negation. Not added.")
            continue
        missing.append(p)
    if not missing:
        return old, notes, False
    new = old
    if new and not new.endswith("\n"):
        new += "\n"
    if MARK_INC not in new:
        new += MARK_INC + "\n"
    new += "".join(p + "\n" for p in missing)
    return new, notes + [f"{INCLUDE}: add " + ", ".join(missing)], False


# ---------------- .config/wt.toml ----------------

HEADER_RE = re.compile(r"^\s*\[\[?\s*(.*?)\s*\]\]?\s*(#.*)?$")


def split_header(line):
    m = HEADER_RE.match(line.rstrip("\n"))
    if not m:
        return None
    body = m.group(1).strip()
    is_array = line.lstrip().startswith("[[")
    parts = [p.strip().strip('"').strip("'") for p in body.split(".")]
    return parts, is_array


def contains_copy(obj):
    if isinstance(obj, str):
        return "copy-ignored" in obj
    if isinstance(obj, dict):
        return any(contains_copy(v) for v in obj.values())
    if isinstance(obj, list):
        return any(contains_copy(v) for v in obj)
    return False


def plan_wt(root):
    """Return (new_text or None, notes, existing_copy, aborted).

    new_text None means no change. existing_copy is True when a pre-start or
    post-start hook of the project already runs wt step copy-ignored. aborted is
    True when the file cannot be changed safely (invalid TOML, unknown form)."""
    path = os.path.join(root, WT_CONFIG)
    notes = []
    cfgdir = os.path.join(root, ".config")
    if os.path.islink(path) or (os.path.exists(path) and not os.path.isfile(path)):
        return None, [f"{WT_CONFIG} is not a regular file. Not changed."], False, True
    if os.path.exists(cfgdir) and not os.path.isdir(cfgdir):
        return None, [".config exists and is not a folder. Not changed."], False, True
    if not os.path.isfile(path):
        text = f"{MARK_WT}\n[pre-start]\n{HOOK_LINE}\n"
        tomllib.loads(text)
        return text, [f"{WT_CONFIG}: create with [pre-start] {HOOK_LINE}"], False, False
    with open(path, encoding="utf-8") as f:
        old = f.read()
    try:
        data = tomllib.loads(old)
    except tomllib.TOMLDecodeError as e:
        return None, [f"{WT_CONFIG} is not valid TOML ({e}). Not changed."], False, True
    for hook in ("pre-start", "post-start"):
        if contains_copy(data.get(hook)):
            return None, [f"{WT_CONFIG}: a {hook} hook already runs wt step copy-ignored. Not changed."], True, False
    lines = old.splitlines(keepends=True)
    pre = data.get("pre-start")
    nl = "\r\n" if "\r\n" in old else "\n"

    if pre is None:
        # Also no dotted key pre-start.x and no header.
        new = old
        if new and not new.endswith("\n"):
            new += nl
        if new and not new.endswith(nl + nl):
            new += nl
        new += f"{MARK_WT}{nl}[pre-start]{nl}{HOOK_LINE}{nl}"
        kind = "add [pre-start]"
    elif isinstance(pre, str):
        idx = None
        for i, line in enumerate(lines):
            if re.match(r"""^\s*(pre-start|"pre-start"|'pre-start')\s*=""", line):
                idx = i
                break
        if idx is None:
            return None, [f"{WT_CONFIG}: cannot find the pre-start line. Not changed."], False, True
        m = re.match(r"""^(\s*)(pre-start|"pre-start"|'pre-start')\s*=\s*(.*?)(\r?\n)?$""", lines[idx])
        rest = m.group(3)
        if rest.startswith('"""') or rest.startswith("'''"):
            return None, [f"{WT_CONFIG}: pre-start is a multi-line string. Add {HOOK_LINE} to [pre-start] by hand."], False, True
        vm = re.match(r"""^("(?:[^"\\]|\\.)*"|'[^']*')\s*(#.*)?$""", rest)
        if not vm:
            return None, [f"{WT_CONFIG}: cannot read the pre-start value. Add {HOOK_LINE} to [pre-start] by hand."], False, True
        comment = f"  {vm.group(2)}" if vm.group(2) else ""
        block = [
            f"{MARK_WT}{nl}",
            f"[pre-start]{nl}",
            f"existing = {vm.group(1)}{comment}{nl}",
            f"{HOOK_LINE}{nl}",
        ]
        # Remove the string line, then put the [pre-start] table after all
        # top-level keys: right before the first table header, or at the end.
        del lines[idx]
        at = len(lines)
        for i, line in enumerate(lines):
            if split_header(line):
                at = i
                break
        if at > 0 and not lines[at - 1].endswith("\n"):
            lines[at - 1] = lines[at - 1] + nl
        if at > 0 and lines[at - 1].strip() != "":
            block = [nl] + block
        if at < len(lines) and block[-1].strip() != "":
            block = block + [nl]
        lines[at:at] = block
        new = "".join(lines)
        kind = "change pre-start string to [pre-start] table (same command as existing)"
    elif isinstance(pre, dict):
        if HOOK_KEY in pre:
            return None, [f"{WT_CONFIG}: [pre-start] already has a key {HOOK_KEY}. Not changed."], False, True
        start = None
        for i, line in enumerate(lines):
            h = split_header(line)
            if h and not h[1] and h[0] == ["pre-start"]:
                start = i
                break
        if start is None:
            # dotted keys: pre-start.name = "..."
            last = None
            for i, line in enumerate(lines):
                if re.match(r"""^\s*(pre-start|"pre-start")\s*\.""", line):
                    last = i
            if last is None:
                return None, [f"{WT_CONFIG}: cannot find [pre-start]. Add {HOOK_LINE} by hand."], False, True
            lines.insert(last + 1, f"pre-start.{HOOK_KEY} = \"{HOOK_CMD}\"{nl}")
            new = "".join(lines)
        else:
            end = len(lines)
            for j in range(start + 1, len(lines)):
                if split_header(lines[j]):
                    end = j
                    break
            # Insert after the last non-blank line of the table.
            k = end
            while k - 1 > start and lines[k - 1].strip() == "":
                k -= 1
            if k > 0 and not lines[k - 1].endswith("\n"):
                lines[k - 1] += nl
            lines.insert(k, f"{HOOK_LINE}{nl}")
            new = "".join(lines)
        kind = f"add {HOOK_KEY} to [pre-start]"
    elif isinstance(pre, list):
        if HOOK_KEY in {k for step in pre if isinstance(step, dict) for k in step}:
            return None, [f"{WT_CONFIG}: [[pre-start]] already has a key {HOOK_KEY}. Not changed."], False, True
        # A failing step stops the rest of a pipeline, so the copy goes first.
        first = None
        for i, line in enumerate(lines):
            h = split_header(line)
            if h and h[1] and h[0] == ["pre-start"]:
                first = i
                break
        if first is None:
            return None, [f"{WT_CONFIG}: cannot find [[pre-start]]. Add {HOOK_LINE} by hand."], False, True
        block = [f"{MARK_WT}{nl}", f"[[pre-start]]{nl}", f"{HOOK_LINE}{nl}", nl]
        lines[first:first] = block
        new = "".join(lines)
        kind = f"add [[pre-start]] step {HOOK_KEY} before the first step"
    else:
        return None, [f"{WT_CONFIG}: pre-start has an unknown form. Not changed."], False, True

    try:
        after = tomllib.loads(new)
    except tomllib.TOMLDecodeError as e:
        return None, [f"{WT_CONFIG}: the merged file would not be valid TOML ({e}). Not changed."], False, True
    # Every existing key stays, except the string pre-start that becomes a table.
    for k, v in data.items():
        if k == "pre-start":
            continue
        if after.get(k) != v:
            return None, [f"{WT_CONFIG}: merge would change {k}. Not changed."], False, True
    ap = after.get("pre-start")
    cmds_before = hook_cmds(pre)
    cmds_after = hook_cmds(ap)
    if not cmds_before <= cmds_after or HOOK_CMD not in cmds_after:
        return None, [f"{WT_CONFIG}: merge check failed. Not changed."], False, True
    return new, [f"{WT_CONFIG}: {kind}"], False, False


def hook_cmds(v):
    if v is None:
        return set()
    if isinstance(v, str):
        return {v}
    if isinstance(v, dict):
        return {x for x in v.values() if isinstance(x, str)}
    if isinstance(v, list):
        s = set()
        for x in v:
            s |= hook_cmds(x)
        return s
    return set()


def write_atomic(path, text, root=None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".factory-tmp"
    with factory_lock.safe_open_write(tmp, "w", encoding="utf-8", newline="", root=root) as f:
        f.write(text)
    if os.path.exists(path):
        os.chmod(tmp, os.stat(path).st_mode & 0o777)
    os.replace(tmp, path)


def include_list(data):
    step = data.get("step")
    ci = step.get("copy-ignored") if isinstance(step, dict) else None
    if not isinstance(ci, dict) or "include" not in ci:
        return None
    return ci["include"]


def comment_start(line):
    """Index of the "#" that starts a trailing comment outside quotes, or len(line)."""
    in_str = None
    k = 0
    while k < len(line):
        c = line[k]
        if in_str:
            if c == "\\" and in_str == '"':
                k += 1
            elif c == in_str:
                in_str = None
        elif c in ('"', "'"):
            in_str = c
        elif c == "#":
            return k
        k += 1
    return len(line)


def plan_include_list(text, patterns):
    """Newer Worktrunk reads [step.copy-ignored] include in place of .worktreeinclude.

    When the project config has that list, add the missing patterns to it too.
    include = [] means "copy nothing" and stays as it is.
    Return (new_text or None, notes)."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None, []
    inc = include_list(data)
    if inc is None:
        return None, []
    if not isinstance(inc, list) or not all(isinstance(x, str) for x in inc):
        return None, [f"{WT_CONFIG}: step.copy-ignored.include is not a list of strings. Not changed."]
    if not inc:
        return None, [f"{WT_CONFIG}: step.copy-ignored.include = [] copies nothing. Not changed."]
    have = [x for x in inc if not x.startswith("!")]
    neg = [x[1:] for x in inc if x.startswith("!")]
    missing = []
    for p in patterns:
        if any(covers(h, p) for h in have):
            continue
        if excludes(neg, p):
            continue
        missing.append(p)
    if not missing:
        return None, []
    lines = text.splitlines(keepends=True)
    in_tbl = False
    start = None
    for i, line in enumerate(lines):
        h = split_header(line)
        if h:
            in_tbl = (not h[1]) and h[0] == ["step", "copy-ignored"]
            continue
        if in_tbl and re.match(r"""^\s*(include|"include")\s*=""", line):
            start = i
            break
    manual = f"{WT_CONFIG}: cannot edit step.copy-ignored.include safely. Add {', '.join(missing)} by hand."
    if start is None:
        return None, [manual]
    text_from = "".join(lines[start:])
    eq = text_from.index("=")
    try:
        j = text_from.index("[", eq)
    except ValueError:
        return None, [manual]
    depth = 0
    end = None
    k = j
    in_str = None
    while k < len(text_from):
        c = text_from[k]
        if in_str:
            if c == "\\" and in_str == '"':
                k += 1
            elif c == in_str:
                in_str = None
        elif c in ('"', "'"):
            in_str = c
        elif c == "#" and depth > 0:
            nx = text_from.find("\n", k)

            k = len(text_from) if nx < 0 else nx
            continue
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                end = k
                break
        k += 1
    if end is None:
        return None, [manual]
    inner = text_from[j + 1:end]
    add = ", ".join(toml_str(p) for p in missing)
    if inner.strip() == "":
        new_inner = add
    else:
        stripped = inner.rstrip()
        if stripped.endswith(","):
            sep = " "
        else:
            sep = ", "
        if "\n" in inner:
            # Put the new items on their own line before the closing bracket.
            last_nl = inner.rfind("\n")
            tail = inner[last_nl:]
            body = inner[:last_nl]
            cut = comment_start(body)
            code = body[:cut].rstrip()
            comment = body[cut:]
            if not code.endswith(","):
                code += ","
            # The comma goes before a trailing "# ..." comment.
            body = code + ("  " + comment.lstrip() if comment else "")
            new_inner = body + "\n  " + add + "," + tail
        else:
            new_inner = stripped + sep + add + inner[len(stripped):]
    new = "".join(lines[:start]) + text_from[:j + 1] + new_inner + text_from[end:]
    try:
        after = tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        return None, [manual]
    got = include_list(after)
    if got is None or got[:len(inc)] != inc or got[len(inc):] != missing:
        return None, [manual]
    for kk, v in data.items():
        if kk != "step" and after.get(kk) != v:
            return None, [manual]
    return new, [f"{WT_CONFIG}: add {', '.join(missing)} to step.copy-ignored.include"]


def toml_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main(argv):
    check = False
    target = "."
    for a in argv:
        if a == "--check":
            check = True
        elif a in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        elif a.startswith("-"):
            sys.stderr.write(f"factory_wt.py: unknown option {a}\n")
            return 2
        else:
            target = a
    rc, top = git(target, "rev-parse", "--show-toplevel")
    if rc != 0 or not top.strip():
        sys.stderr.write(f"factory_wt.py: {target} is not inside a Git work tree.\n")
        return 1
    root = os.path.realpath(top.strip())
    pats = detect(root)
    if not pats:
        print("wt-copy-ignored: no gitignored vendored dependency directory found. Nothing to configure.")
        return 0
    print("wt-copy-ignored: gitignored vendored dependencies: " + ", ".join(pats))
    wt_path = os.path.join(root, WT_CONFIG)
    inc_path = os.path.join(root, INCLUDE)
    notes = []
    wt_new, wt_notes, existing_copy, wt_aborted = plan_wt(root)
    notes += wt_notes

    # The project config text after the hook edit.
    if wt_new is not None:
        cfg_text = wt_new
    elif os.path.isfile(wt_path) and not os.path.islink(wt_path):
        with open(wt_path, encoding="utf-8") as f:
            cfg_text = f.read()
    else:
        cfg_text = None
    cfg_data = None
    if cfg_text is not None:
        try:
            cfg_data = tomllib.loads(cfg_text)
        except tomllib.TOMLDecodeError:
            cfg_data = None
    inc_list = include_list(cfg_data) if cfg_data is not None else None

    if existing_copy and not os.path.lexists(inc_path) and inc_list is None:
        # The user hook copies all gitignored files without --require-include or .worktreeinclude.
        # Warn clearly because .env, private keys, and .factory/ files may be copied into every new worktree.
        inc_new, inc_notes, inc_aborted = None, [
            f"WARN: existing wt step copy-ignored hook lacks --require-include and {INCLUDE}; "
            f"gitignored secrets (.env, keys, .factory/) may be copied into new worktrees. "
            f"Fix: add --require-include to {WT_CONFIG} and create {INCLUDE} listing only safe paths."
        ], False
    else:
        inc_new, inc_notes, inc_aborted = plan_include(root, pats)
    notes += inc_notes
    lst_new, lst_notes = (None, [])
    if cfg_text is not None and inc_list is not None:
        lst_new, lst_notes = plan_include_list(cfg_text, pats)
    notes += lst_notes
    for n in notes:
        print("wt-copy-ignored: " + n)

    # All or nothing: when one file cannot be planned safely, write neither file.
    blocked = wt_aborted or (inc_aborted and not existing_copy)
    if blocked:
        print("wt-copy-ignored: nothing written, because one file cannot be changed safely.")
        return 1

    changed = []
    if inc_new is not None:
        old = None
        if os.path.isfile(inc_path):
            with open(inc_path, encoding="utf-8") as f:
                old = f.read()
        if inc_new != old:
            changed.append(INCLUDE)
            if not check:
                write_atomic(inc_path, inc_new, root=root)
    final_cfg = lst_new if lst_new is not None else wt_new
    if final_cfg is not None:
        changed.append(WT_CONFIG)
        if not check:
            write_atomic(wt_path, final_cfg, root=root)
    if check:
        print("wt-copy-ignored: check only. Would change: " + (", ".join(changed) if changed else "nothing"))
        return 0
    if changed:
        tr = [c for c in changed if tracked_file(root, c)]
        print("wt-copy-ignored: changed " + ", ".join(changed) + ". Review and commit these project files.")
        if tr:
            print("wt-copy-ignored: Git tracks " + ", ".join(tr) + ". Commit the change to share it.")
        if wt_new is not None:
            print("wt-copy-ignored: Worktrunk asks for approval of a new project hook once. Run: wt config approvals add")
    else:
        print("wt-copy-ignored: already configured. Nothing changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
