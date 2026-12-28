#!/usr/bin/env python3
"""~/factory-kit/bin/factory_tool_cache.py: the canonical list of tool cache and vendored dependency paths (version 4.6).

factory-init (exclude patterns), factory-integrity (pre-commit and gate) and
factory-verifier-commit all use this one list, so they stay consistent.

Usage:
  factory_tool_cache.py patterns            Print the git exclude patterns (one per line).
  factory_tool_cache.py list                Print the canonical names (dirs, dir suffixes, files).
  factory_tool_cache.py match [-z] [PATH...]  Print each PATH (or stdin line) that is a tool cache
                                            or dependency path. Exit 1 when one or more match.
  factory_tool_cache.py added [--cached | --snapshot TREEISH | --commit TREEISH]
                                            Print newly added, copied, or renamed-to paths (from the
                                            staged index, a tree, or a commit against its first parent)
                                            that are tool cache or dependency paths. Exit 1 on a hit.
"""
import sys

if sys.version_info < (3, 14):
    sys.stderr.write("factory_tool_cache.py: Python 3.14 or newer is necessary.\n")
    sys.exit(2)

import fnmatch
import re
import os as _fg_os, sys as _fg_sys
_fg_kb = _fg_os.path.dirname(_fg_os.path.realpath(__file__))
if _fg_kb not in _fg_sys.path:
    _fg_sys.path.insert(0, _fg_kb)
import functools
import factory_git  # noqa: E402

# Directory names (any depth). Never list config or source folders such as .cargo, .github,
# .gitlab, .vscode, .mvn, .yarn, build, dist, or out.
CACHE_DIRS = (
    # Python
    "__pycache__", ".ruff_cache", ".mypy_cache", ".pytest_cache",
    ".pyright", ".pyright_cache", ".complexipy_cache", ".hypothesis",
    ".tox", ".nox", ".ty", ".ty_cache", ".mutmut-cache", "htmlcov",
    ".venv", "venv",
    # JS / TS and web UI
    "node_modules", ".next", ".nuxt", ".svelte-kit", ".turbo", ".vite",
    ".parcel-cache", ".cache", ".pnpm-store", ".playwright", "playwright-report",
    "blob-report", "test-results", ".nyc_output", ".stryker-tmp",
    # Rust, Go, Java / Kotlin
    "mutants.out", "mutants.out.old", ".gradle", ".kotlin",
    # Security and UI tools
    ".semgrep", ".semgrep_cache", ".trivy", ".trivycache",
    # Infrastructure, Dart, and uv caches (SF46-L3)
    ".terraform", ".terragrunt-cache", ".dart_tool", ".uv-cache",
)
# Directory name suffixes.
CACHE_DIR_SUFFIXES = (".egg-info",)
# File names (exact) and file name globs.
CACHE_FILES = (".coverage", ".eslintcache", ".stylelintcache", ".tsbuildinfo", ".dmypy.json")
CACHE_FILE_GLOBS = (".coverage.*", "*.tsbuildinfo", "*.pyc", "*.pyo")


def normalize_component(part):
    """Drop trailing whitespace (including NBSP and other Unicode whitespace) and dots, then case-fold."""
    prev = None
    s = part
    while s != prev:
        prev = s
        s = s.rstrip().rstrip(".")
    return s.casefold()


def exclude_patterns():
    out = []
    for d in CACHE_DIRS:
        out.append(d + "/")
    for s in CACHE_DIR_SUFFIXES:
        out.append("*" + s + "/")
    for f in CACHE_FILES:
        if f not in out:
            out.append(f)
    for g in CACHE_FILE_GLOBS:
        out.append(g)
    return out


def is_tool_cache(path):
    """True when PATH is, or is inside, a tool cache or vendored dependency path."""
    parts = [normalize_component(p) for p in path.replace("\\", "/").split("/")]
    parts = [p for p in parts if p not in ("", ".")]
    if not parts:
        return False
    dirs = set(CACHE_DIRS)
    # TCG-1: directory names match directory components only, never the file basename.
    for comp in parts[:-1]:
        if comp in dirs:
            return True
        if any(comp.endswith(s) and comp != s for s in CACHE_DIR_SUFFIXES):
            return True
    last = parts[-1]
    if last in CACHE_FILES:
        return True
    return any(fnmatch.fnmatchcase(last, g) for g in CACHE_FILE_GLOBS)


# TCG-2: keep the git routing variables, so the hook sees the index that git commit uses
# (GIT_INDEX_FILE for an alternate index or for "git commit --only"). Strip every other GIT_* variable.
GIT_ROUTING_VARS = frozenset((
    "GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX",
))


clean_env = functools.partial(factory_git.clean_git_env, keep_routing=True)


def git(args):
    return factory_git.run_git(args, keep_routing=True, text=False)


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


def resolve_tree(ref):
    """TCG-4: resolve REF to a tree SHA. Reject an option-like or invalid ref (exit 2)."""
    if not ref or ref.startswith("-"):
        sys.stderr.write("factory_tool_cache.py: invalid ref %r\n" % (ref,))
        sys.exit(2)
    p = git(["rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{tree}"])
    sha = p.stdout.decode(errors="replace").strip()
    if p.returncode != 0 or not SHA_RE.match(sha):
        sys.stderr.write("factory_tool_cache.py: cannot resolve ref %r to a tree\n" % (ref,))
        sys.exit(2)
    return sha


def parent_tree(commit_ref):
    if not commit_ref or commit_ref.startswith("-"):
        sys.stderr.write("factory_tool_cache.py: invalid ref %r\n" % (commit_ref,))
        sys.exit(2)
    p = git(["rev-parse", "--verify", "--quiet", "--end-of-options", commit_ref + "^{commit}"])
    sha = p.stdout.decode(errors="replace").strip()
    if p.returncode != 0 or not SHA_RE.match(sha):
        # A tree (a merge result written by factory-integrity) has no parent: compare it like a snapshot.
        return None
    p = git(["rev-parse", "--verify", "--quiet", "--end-of-options", sha + "^1^{tree}"])
    par = p.stdout.decode(errors="replace").strip()
    if p.returncode == 0 and SHA_RE.match(par):
        return par
    return EMPTY_TREE


def head_tree():
    p = git(["rev-parse", "--verify", "--quiet", "--end-of-options", "HEAD^{tree}"])
    sha = p.stdout.decode(errors="replace").strip()
    return sha if p.returncode == 0 and SHA_RE.match(sha) else EMPTY_TREE


def added_paths(mode, arg=None, base=None):
    """Return added, copied, or renamed-to paths.

    cached: the index (GIT_INDEX_FILE when git sets it) against base or HEAD.
    snapshot: the tree ARG against base or HEAD.
    commit: the commit ARG against base, or against its first parent when no base is given.
    TCG-3: factory-integrity passes the merge base as base for non-hook checks.
    """
    # --no-renames: a rename into a cache folder counts as an addition there.
    diff = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--diff-filter=AC", "--name-only", "-z"]
    base_sha = resolve_tree(base) if base is not None else None
    if mode == "cached":
        left = base_sha or head_tree()
        args = diff + ["--cached", left, "--"]
    elif mode == "snapshot":
        right = resolve_tree(arg)
        left = base_sha or head_tree()
        args = diff + [left, right, "--"]
    elif mode == "commit":
        commit_ref = arg or "HEAD"
        if base_sha is not None:
            right = resolve_tree(commit_ref)
            left = base_sha
        else:
            par = parent_tree(commit_ref)
            right = resolve_tree(commit_ref)
            left = par if par is not None else head_tree()
        args = diff + [left, right, "--"]
    else:
        raise ValueError(mode)
    p = git(args)
    if p.returncode != 0:
        sys.stderr.write("factory_tool_cache.py: git diff failed: %s\n" % p.stderr.decode(errors="replace").strip())
        sys.exit(2)
    return [x.decode("utf-8", errors="surrogateescape") for x in p.stdout.split(b"\0") if x]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd = argv[0]
    if cmd == "patterns":
        print("\n".join(exclude_patterns()))
        return 0
    if cmd == "list":
        for d in CACHE_DIRS:
            print("dir " + d)
        for s in CACHE_DIR_SUFFIXES:
            print("dirsuffix " + s)
        for f in CACHE_FILES:
            print("file " + f)
        for g in CACHE_FILE_GLOBS:
            print("glob " + g)
        return 0
    if cmd == "match":
        rest = argv[1:]
        zero = "-z" in rest
        paths = [a for a in rest if a != "-z"]
        if not paths:
            raw = sys.stdin.buffer.read().decode("utf-8", errors="surrogateescape")
            paths = [x for x in raw.split("\0" if zero else "\n") if x]
        hits = [p for p in paths if is_tool_cache(p)]
        for h in hits:
            sys.stdout.write(h + ("\0" if zero else "\n"))
        return 1 if hits else 0
    if cmd == "added":
        rest = list(argv[1:])
        base = None
        if "--base" in rest:
            i = rest.index("--base")
            if i + 1 >= len(rest):
                sys.stderr.write("factory_tool_cache.py: --base needs a ref\n")
                return 2
            base = rest[i + 1]
            del rest[i:i + 2]
        if not rest or rest == ["--cached"]:
            paths = added_paths("cached", None, base)
        elif rest[0] == "--snapshot" and len(rest) == 2:
            paths = added_paths("snapshot", rest[1], base)
        elif rest[0] == "--commit" and len(rest) in (1, 2):
            paths = added_paths("commit", rest[1] if len(rest) == 2 else "HEAD", base)
        else:
            sys.stderr.write("factory_tool_cache.py: bad added arguments\n")
            return 2
        hits = [q for q in paths if is_tool_cache(q)]
        for h in hits:
            print(h)
        return 1 if hits else 0
    sys.stderr.write("factory_tool_cache.py: unknown command %s\n" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
