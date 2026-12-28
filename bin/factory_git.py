#!/usr/bin/env python3
"""Canonical Git execution wrapper for Software Factory 4.7.

Strips GIT_* environment variables (optionally preserving hook routing variables),
injects safe config flags and --no-ext-diff --no-textconv on diff/show/log, and
validates Git refs against option injection.
"""
import os
import subprocess

GIT_ROUTING_VARS = frozenset({
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
})

_DIFF_SUBCOMMANDS = frozenset({"diff", "show", "log"})


def clean_git_env(keep_routing=False, extra=None, base_env=None):
    """Return a sanitized copy of the environment with GIT_* variables stripped."""
    src = os.environ if base_env is None else base_env
    env = {}
    for k, v in src.items():
        if k == "PAGER":
            continue
        if k.startswith("GIT_"):
            if keep_routing and k in GIT_ROUTING_VARS:
                env[k] = v
            continue
        env[k] = v
    if extra:
        env.update(extra)
    return env


def validate_ref(ref):
    """Validate a Git revision/ref string to prevent option injection."""
    if not isinstance(ref, str) or not ref:
        raise ValueError("empty git ref")
    if ref.startswith("-"):
        raise ValueError(f"git ref must not start with '-': {ref!r}")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in ref):
        raise ValueError(f"git ref contains whitespace or control character: {ref!r}")
    return ref


def _prepare_git_cmd(args):
    """Build git argv with safe -c options and --no-ext-diff --no-textconv where needed."""
    arg_list = [str(a) for a in args]
    idx = 0
    n = len(arg_list)
    while idx < n and arg_list[idx].startswith("-"):
        opt = arg_list[idx]
        if opt in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            idx += 2
        else:
            idx += 1
    sub = arg_list[idx] if idx < n else ""
    if sub in _DIFF_SUBCOMMANDS:
        rest = arg_list[idx + 1:]
        inject = []
        if "--no-ext-diff" not in rest:
            inject.append("--no-ext-diff")
        if "--no-textconv" not in rest:
            inject.append("--no-textconv")
        arg_list = arg_list[:idx + 1] + inject + rest
    return ["git", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false"] + arg_list


def run_git(
    args,
    *,
    cwd=None,
    keep_routing=False,
    extra_env=None,
    base_env=None,
    check=False,
    text=True,
    errors=None,
    input=None,
    timeout=None,
    capture_output=True,
    stdin=None,
    stdout=None,
    stderr=None,
):
    """Execute git with a sanitized environment and safe diff flags."""
    cmd = _prepare_git_cmd(args)
    env = clean_git_env(keep_routing=keep_routing, extra=extra_env, base_env=base_env)
    kwargs = {
        "cwd": cwd,
        "env": env,
        "check": check,
        "text": text,
        "timeout": timeout,
    }
    if errors is not None and text:
        kwargs["errors"] = errors
    if input is not None:
        kwargs["input"] = input
    elif stdin is not None:
        kwargs["stdin"] = stdin
    else:
        kwargs["stdin"] = subprocess.DEVNULL
    kwargs["stdout"] = stdout if stdout is not None else (subprocess.PIPE if capture_output else None)
    kwargs["stderr"] = stderr if stderr is not None else (subprocess.PIPE if capture_output else None)
    return subprocess.run(cmd, **kwargs)


def resolve_commit(ref, *, cwd=None, keep_routing=False, timeout=None):
    """Validate ref and resolve it to a full commit SHA, or return None."""
    try:
        validate_ref(ref)
    except ValueError:
        return None
    try:
        p = run_git(
            ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}"],
            cwd=cwd,
            keep_routing=keep_routing,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    out = (p.stdout or "").strip()
    return out or None


def merge_base(ref_a, ref_b="HEAD", *, cwd=None, keep_routing=False, timeout=None):
    """Validate refs and return git merge-base commit SHA, or None."""
    try:
        validate_ref(ref_a)
        validate_ref(ref_b)
    except ValueError:
        return None
    try:
        p = run_git(
            ["merge-base", "--end-of-options", ref_a, ref_b],
            cwd=cwd,
            keep_routing=keep_routing,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    out = (p.stdout or "").strip()
    return out or None
