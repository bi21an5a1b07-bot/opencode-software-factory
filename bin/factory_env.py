#!/usr/bin/env python3
"""~/factory-kit/bin/factory_env.py: Layer 1 PATH loader for factory Python helpers.

Compatible with Python 3.8+ (macOS system python3) and Python 3.14+.
Reads ~/.config/factory/path.sh (static file, no shell init) and updates os.environ["PATH"]
before the Python 3.14 re-exec check and before any tool lookup.
Rejects empty, relative, ".", "..", and repo-internal directories.
"""
import os
import sys

SYSTEM_DIRS = ("/usr/bin", "/bin", "/usr/sbin", "/sbin")


def _config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "factory", "path.sh")


def _known_dirs():
    home = os.path.expanduser("~")
    common = [
        "/usr/local/bin",
        os.path.join(home, ".local", "bin"),
        os.path.join(home, "bin"),
        os.path.join(home, ".cargo", "bin"),
        os.path.join(home, "go", "bin"),
        os.path.join(home, ".pyenv", "shims"),
        os.path.join(home, ".local", "share", "mise", "shims"),
        os.path.join(home, ".asdf", "shims"),
        os.path.join(home, ".rbenv", "shims"),
        os.path.join(home, ".volta", "bin"),
        os.path.join(home, ".nix-profile", "bin"),
        "/nix/var/nix/profiles/default/bin",
        "/run/current-system/sw/bin",
    ]
    if sys.platform == "darwin":
        return ["/opt/homebrew/bin", "/opt/homebrew/sbin"] + common
    return common + ["/home/linuxbrew/.linuxbrew/bin", "/snap/bin"]


def _is_inside(path, root):
    if not root:
        return False
    return path == root or path.startswith(root + "/")


def _find_repo_root(start_dir, kit_real):
    if not start_dir:
        return ""
    # Physical path, so a symlinked PWD (cd -L through a link to a repo) still finds the repo.
    try:
        cur = os.path.realpath(start_dir)
    except OSError:
        cur = os.path.abspath(start_dir)
    while cur and cur != "/":
        if os.path.exists(os.path.join(cur, ".git")):
            real = os.path.realpath(cur)
            if kit_real and real == kit_real:
                return ""
            return real
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""


def is_safe_dir(raw, repo_root="", kit_real=""):
    if not raw or not isinstance(raw, str):
        return None
    d = raw.strip()
    if not d or not d.startswith("/"):
        return None
    parts = d.split("/")
    if "." in parts or ".." in parts:
        return None
    while d != "/" and d.endswith("/"):
        d = d[:-1]
    if repo_root:
        if _is_inside(d, repo_root) and not _is_inside(d, kit_real):
            return None
        # realpath resolves the directory and every parent symlink (also for a missing leaf).
        try:
            real = os.path.realpath(d)
        except OSError:
            real = d
        if _is_inside(real, repo_root) and not _is_inside(real, kit_real):
            return None
    return d


def apply_path(script_path=None):
    # Keep the PATH from before the first factory loader, for factory-path --refresh.
    if "_FACTORY_PATH_ORIG_PATH" not in os.environ:
        os.environ["_FACTORY_PATH_ORIG_PATH"] = os.environ.get("PATH", "")
    kit_bin = ""
    kit_real = ""
    if script_path:
        try:
            kit_bin = os.path.dirname(os.path.realpath(script_path))
            if os.path.basename(kit_bin) == "bin":
                kit_real = os.path.realpath(os.path.dirname(kit_bin))
        except OSError:
            kit_bin = ""

    saved = []
    cfg = _config_path()
    if os.path.isfile(cfg):
        try:
            with open(cfg, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.rstrip("\r\n")
                    if line.startswith("kit=/") and not kit_real:
                        try:
                            kit_real = os.path.realpath(line[4:])
                        except OSError:
                            pass
                    elif line.startswith("dir=/"):
                        saved.append(line[4:])
        except OSError:
            saved = []

    try:
        cwd = os.getcwd()
    except OSError:
        cwd = ""
    repo_root = _find_repo_root(cwd, kit_real)

    out = []
    seen = set()

    def add(raw):
        cleaned = is_safe_dir(raw, repo_root=repo_root, kit_real=kit_real)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)

    if saved:
        for d in saved:
            add(d)
    else:
        if kit_bin:
            add(kit_bin)
        home_bin = os.path.join(os.path.expanduser("~"), "bin")
        if os.path.isdir(home_bin):
            add(home_bin)

    # The inherited PATH keeps its precedence over the fallback known directories.
    for seg in os.environ.get("PATH", "").split(os.pathsep):
        add(seg)

    if not saved:
        for d in _known_dirs():
            if os.path.isdir(d):
                add(d)

    for d in SYSTEM_DIRS:
        if os.path.isdir(d):
            add(d)

    if out:
        os.environ["PATH"] = os.pathsep.join(out)
    return out
