#!/usr/bin/env python3
"""Deterministic diff classifier for diff-aware factory-gate full (Software Factory 4.7).

Pure Python 3.14+ standard library. Zero AI tokens, zero network calls.
Fail closed to full-fallback on every ambiguity, config, contract, symlink,
submodule, mode change, binary outside static-assets, empty diff, or Git error.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import os as _fc_os, sys as _fc_sys
_fc_kb = _fc_os.path.dirname(_fc_os.path.realpath(__file__))
if _fc_kb not in _fc_sys.path:
    _fc_sys.path.insert(0, _fc_kb)
import factory_constants  # noqa: E402
import factory_git  # noqa: E402

if sys.version_info < (3, 14):
    sys.stderr.write("factory_diff_classify.py: Python 3.14 or newer is required.\n")
    sys.exit(2)

SHA40_RE = re.compile(r"^[0-9a-f]{40}$")

# Outputs of the factory in .factory/: gitignored outputs, not inputs.
FACTORY_OUT = {
    "gate", "checks", "verify", "load", "events", "review", "handoff",
    "issues", "feedback", "stories", "docs", "wayfinder", "questionnaires",
    "locks", "decisions", "later.db", "later.db-journal", "ACTIVE", "runs.md",
    "security-findings.log", "config-fixes.tsv", "config-fixes.tsv.tmp",
    "spin", "walkthrough-cache", "__pycache__", "claims", "runs", "backup",
    "layout",
}

ALL_STEPS = (
    "integrity",
    "static.gradle",
    "static.maven",
    "static.python",
    "static.js-ts",
    "static.rust",
    "static.go",
    "static.complexity",
    "static.hygiene",
    "static.helm",
    "static.docker",
    "static.trivy",
    "static.k8s",
    "tests.linked-rules",
    "tests.gradle",
    "tests.maven",
    "tests.python",
    "tests.js-ts",
    "tests.rust",
    "tests.go",
    "fuzz",
    "properties",
    "ui.bombadil",
    "mutation",
    "load",
)

STACK_STATIC_STEPS = {
    "java": ("static.gradle", "static.maven"),
    "python": ("static.python",),
    "js-ts": ("static.js-ts",),
    "rust": ("static.rust",),
    "go": ("static.go",),
}

STACK_TEST_STEPS = {
    "java": ("tests.gradle", "tests.maven"),
    "python": ("tests.python",),
    "js-ts": ("tests.js-ts",),
    "rust": ("tests.rust",),
    "go": ("tests.go",),
}

DOC_EXTS = factory_constants.DOC_EXTS
DOC_DIRS = {"docs", "doc", "documentation"}
DOC_PREFIXES = (
    "LICENSE", "NOTICE", "CHANGELOG", "AUTHORS",
    "CODE_OF_CONDUCT", "CONTRIBUTING",
)

STATIC_ASSET_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf",
    ".woff", ".woff2", ".ttf", ".otf", ".mp4", ".mp3", ".wav",
}

TEST_FIXTURE_DIRS = {
    "test", "tests", "fixtures", "fixture", "testdata",
    "snapshots", "__snapshots__", "golden",
}

CONTRACT_DIRS = {
    "proto", "openapi", "swagger", "schema", "schemas",
    "graphql", "sql", "migrations", "db", "contracts",
}
CONTRACT_EXTS = {".proto", ".sql", ".graphql", ".gql", ".avsc", ".thrift", ".fbs"}

PY_EXTS = {".py", ".pyi"}
JAVA_EXTS = {".java", ".kt", ".kts", ".groovy"}
JS_TS_EXTS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".css", ".scss", ".sass", ".less", ".html",
    ".vue", ".svelte", ".astro",
}
RUST_EXTS = {".rs"}
GO_EXTS = {".go"}

# Pure lockfiles / dep lists that run full static + tests for their stack.
LOCKFILE_STACK = {
    "uv.lock": "python",
    "poetry.lock": "python",
    "package-lock.json": "js-ts",
    "pnpm-lock.yaml": "js-ts",
    "yarn.lock": "js-ts",
    "bun.lock": "js-ts",
    "bun.lockb": "js-ts",
    "Cargo.lock": "rust",
    "go.mod": "go",
    "go.sum": "go",
    "gradle.lockfile": "java",
    "libs.versions.toml": "java",
}

# Root/project manifests that can alter build, lint, test, or tool config -> full-fallback.
ROOT_MANIFEST_FILES = {
    "pyproject.toml", "package.json", "Cargo.toml", "pom.xml",
    "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts",
}

TOOL_CONFIG_EXACT = {
    ".gitlab-ci.yml", "Jenkinsfile", ".pre-commit-config.yaml",
    "ruff.toml", ".ruff.toml", "mypy.ini", ".mypy.ini",
    "pyrightconfig.json", "ty.toml", "clippy.toml", ".clippy.toml",
    "rustfmt.toml", ".rustfmt.toml", "deny.toml", "conftest.py",
    "pytest.ini", "setup.cfg", "tox.ini", "Makefile", "GNUmakefile",
    "justfile", "CMakeLists.txt", "Procfile",
}

TOOL_CONFIG_DIRS = {".gitlab", ".github", ".circleci", ".husky", ".githooks"}

WEB_UI_PKGS = {
    "react", "react-dom", "vue", "svelte", "next", "nuxt",
    "vite", "astro", "@angular/core", "solid-js", "preact",
    "playwright", "@playwright/test", "cypress",
}


def _git_bytes(args: list[str], cwd: str) -> tuple[int, bytes]:
    try:
        p = factory_git.run_git(["-c", "diff.external="] + args, cwd=cwd, text=False, stderr=subprocess.DEVNULL)
        return p.returncode, p.stdout
    except OSError:
        return 1, b""


def _git_text(args: list[str], cwd: str) -> tuple[int, str]:
    rc, out = _git_bytes(args, cwd)
    return rc, out.decode("utf-8", "replace").strip()


def _safe_ref_arg(ref: str) -> bool:
    if not ref or ref.startswith("-"):
        return False
    for ch in ref:
        o = ord(ch)
        if o < 32 or o == 127 or ch in " \t\r\n":
            return False
    return True


def resolve_commit(cwd: str, ref: str) -> str | None:
    if not _safe_ref_arg(ref):
        return None
    rc, out = _git_text(["rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}"], cwd)
    if rc != 0 or not SHA40_RE.match(out):
        return None
    return out


def resolve_scope_base(repo_root: str, explicit_base: str | None = None, trusted_home_req: str | None = None) -> tuple[str | None, str | None]:
    """Resolve SCOPE_BASE matching bin/factory-gate lines 82-90.

    Returns (base_sha, error_reason).
    """
    if explicit_base is not None:
        sha = resolve_commit(repo_root, explicit_base)
        if not sha:
            return None, "invalid-base-ref"
        return sha, None

    base_ref = ""
    if trusted_home_req and os.path.isfile(trusted_home_req) and not os.path.islink(trusted_home_req):
        try:
            for line in open(trusted_home_req, encoding="utf-8", errors="replace"):
                if line.startswith("upstream="):
                    base_ref = line.split("=", 1)[1].strip()
                    break
        except OSError:
            pass
    if not base_ref:
        bfile = os.path.join(repo_root, ".factory", "BASE")
        if os.path.isfile(bfile) and not os.path.islink(bfile):
            try:
                base_ref = open(bfile, encoding="utf-8", errors="replace").read().strip()
            except OSError:
                pass
    if not base_ref:
        rc, dbr = _git_text(["config", "--get", "factory.defaultBranch"], repo_root)
        if rc == 0 and dbr:
            base_ref = dbr
    if not base_ref or not _safe_ref_arg(base_ref):
        return None, "git-state-error"

    base_commit = resolve_commit(repo_root, base_ref)
    if not base_commit:
        return None, "git-state-error"
    rc, mb = _git_text(["merge-base", base_commit, "HEAD"], repo_root)
    if rc != 0 or not SHA40_RE.match(mb):
        return None, "git-state-error"
    scope_base = mb

    rb = ""
    req_src = trusted_home_req if trusted_home_req else os.path.join(repo_root, ".factory", "REQUEST")
    if req_src and os.path.isfile(req_src) and not os.path.islink(req_src):
        try:
            for line in open(req_src, encoding="utf-8", errors="replace"):
                if line.startswith("request_base="):
                    rb = line.split("=", 1)[1].strip()
                    break
        except OSError:
            pass
    if rb and _safe_ref_arg(rb):
        rb_sha = resolve_commit(repo_root, rb)
        if rb_sha:
            rc_anc, _ = _git_text(["merge-base", "--is-ancestor", rb_sha, "HEAD"], repo_root)
            if rc_anc == 0:
                scope_base = rb_sha

    return scope_base, None


def _parse_name_status_z(data: bytes) -> list[tuple[str, str, str | None]]:
    """Parse git diff --name-status -M -z output into [(status, path, new_path_or_None)]."""
    if not data:
        return []
    tokens = data.split(b"\x00")
    if tokens and tokens[-1] == b"":
        tokens.pop()
    out: list[tuple[str, str, str | None]] = []
    i = 0
    n = len(tokens)
    while i < n:
        status = tokens[i].decode("utf-8", "replace")
        i += 1
        if not status:
            continue
        code = status[0]
        if code in ("R", "C"):
            if i + 1 >= n:
                break
            old_p = tokens[i].decode("utf-8", "replace")
            new_p = tokens[i + 1].decode("utf-8", "replace")
            i += 2
            out.append((status, old_p, new_p))
        else:
            if i >= n:
                break
            p = tokens[i].decode("utf-8", "replace")
            i += 1
            out.append((status, p, None))
    return out


def _parse_raw_z(data: bytes) -> list[tuple[str, str, str, str, str | None]]:
    """Parse git diff --raw -M -z into [(old_mode, new_mode, status, path, new_path_or_None)]."""
    if not data:
        return []
    tokens = data.split(b"\x00")
    if tokens and tokens[-1] == b"":
        tokens.pop()
    out: list[tuple[str, str, str, str, str | None]] = []
    i = 0
    n = len(tokens)
    while i < n:
        meta = tokens[i].decode("utf-8", "replace")
        i += 1
        if not meta.startswith(":"):
            continue
        parts = meta[1:].split()
        if len(parts) < 5:
            continue
        old_mode, new_mode, status = parts[0], parts[1], parts[4]
        code = status[0]
        if code in ("R", "C"):
            if i + 1 >= n:
                break
            old_p = tokens[i].decode("utf-8", "replace")
            new_p = tokens[i + 1].decode("utf-8", "replace")
            i += 2
            out.append((old_mode, new_mode, status, old_p, new_p))
        else:
            if i >= n:
                break
            p = tokens[i].decode("utf-8", "replace")
            i += 1
            out.append((old_mode, new_mode, status, p, None))
    return out


def _parse_numstat_z(data: bytes) -> set[str]:
    """Parse git diff --numstat -M -z and return paths Git marked as binary (-\t-)."""
    binary_paths: set[str] = set()
    if not data:
        return binary_paths
    tokens = data.split(b"\x00")
    if tokens and tokens[-1] == b"":
        tokens.pop()
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i].decode("utf-8", "replace")
        i += 1
        if "\t" not in tok:
            continue
        parts = tok.split("\t", 2)
        if len(parts) < 3:
            continue
        added, deleted, rest = parts[0], parts[1], parts[2]
        is_bin = (added == "-" and deleted == "-")
        if rest == "":
            # Rename in -z mode: next two NUL tokens are old and new paths.
            if i + 1 < n:
                old_p = tokens[i].decode("utf-8", "replace")
                new_p = tokens[i + 1].decode("utf-8", "replace")
                i += 2
                if is_bin:
                    binary_paths.add(_norm(old_p))
                    binary_paths.add(_norm(new_p))
        else:
            if is_bin:
                binary_paths.add(_norm(rest))
    return binary_paths


def _norm(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def _hash_entries(entries: list[str]) -> str:
    joined = "\x00".join(sorted(set(entries)))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def compute_changed_files_hash(repo_root: str, base_sha: str, target_ref: str = "HEAD", include_worktree: bool = False) -> str | None:
    """Compute canonical changed_files_hash for base_sha..target_ref (plus worktree if requested)."""
    if not SHA40_RE.match(base_sha) or not _safe_ref_arg(target_ref):
        return None
    entries: list[str] = []
    rc1, out1 = _git_bytes(["diff", "--no-ext-diff", "--name-status", "-M", "-z", f"{base_sha}..{target_ref}"], repo_root)
    if rc1 != 0:
        return None
    for st, p1, p2 in _parse_name_status_z(out1):
        entries.append(f"{st}\t{_norm(p1)}\t{_norm(p2)}" if p2 is not None else f"{st}\t{_norm(p1)}")

    if include_worktree:
        for extra_args in (
            ["diff", "--no-ext-diff", "--cached", "--name-status", "-M", "-z"],
            ["diff", "--no-ext-diff", "--name-status", "-M", "-z"],
        ):
            rc, out = _git_bytes(extra_args, repo_root)
            if rc != 0:
                return None
            for st, p1, p2 in _parse_name_status_z(out):
                entries.append(f"{st}\t{_norm(p1)}\t{_norm(p2)}" if p2 is not None else f"{st}\t{_norm(p1)}")
        rc4, out4 = _git_bytes(["ls-files", "--others", "--exclude-standard", "-z"], repo_root)
        if rc4 != 0:
            return None
        for tok in out4.split(b"\x00"):
            if not tok:
                continue
            p = _norm(tok.decode("utf-8", "replace"))
            parts = p.split("/")
            if parts[0] == ".factory" and len(parts) > 1 and parts[1] in FACTORY_OUT:
                continue
            entries.append(f"?\t{p}")

    return _hash_entries(entries)


def _has_web_ui_pkg(repo_root: str) -> bool:
    pkg = os.path.join(repo_root, "package.json")
    if os.path.isfile(pkg) and not os.path.islink(pkg):
        try:
            data = json.loads(open(pkg, encoding="utf-8", errors="replace").read())
            deps: set[str] = set()
            for key in ("dependencies", "devDependencies", "peerDependencies"):
                block = data.get(key)
                if isinstance(block, dict):
                    deps.update(block.keys())
            if deps & WEB_UI_PKGS:
                return True
        except (OSError, ValueError):
            pass
    for root_dir, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv", "venv", "target", "dist", "build", ".factory")]
        for fn in files:
            if fn.endswith((".tsx", ".jsx", ".vue", ".svelte", ".astro")):
                return True
    return False


def _has_python_doctest_config(repo_root: str) -> bool:
    markers = ("--doctest-glob", "doctest_optionflags", "--doctest-modules")
    for name in ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini"):
        p = os.path.join(repo_root, name)
        if os.path.isfile(p) and not os.path.islink(p):
            try:
                txt = open(p, encoding="utf-8", errors="replace").read()
                if any(m in txt for m in markers):
                    return True
            except OSError:
                pass
    return False


def _has_doc_build_config(repo_root: str) -> bool:
    exact = ("mkdocs.yml", "mkdocs.yaml", "conf.py", "docs/conf.py", "doc/conf.py", "typedoc.json")
    for rel in exact:
        p = os.path.join(repo_root, rel)
        if os.path.isfile(p) and not os.path.islink(p):
            return True
    try:
        for fn in os.listdir(repo_root):
            if fn.startswith("docusaurus.config."):
                return True
    except OSError:
        pass
    return False


def _rust_includes_doc(repo_root: str, doc_rel: str) -> bool:
    cargo = os.path.join(repo_root, "Cargo.toml")
    if not os.path.isfile(cargo):
        return False
    if os.path.isfile(os.path.join(repo_root, "book.toml")):
        return True
    base = os.path.basename(doc_rel)
    pat = re.compile(r"include_str!\s*\([^)]*" + re.escape(base))
    src_dir = os.path.join(repo_root, "src")
    if not os.path.isdir(src_dir):
        return False
    for dp, dirs, files in os.walk(src_dir):
        dirs[:] = [d for d in dirs if d not in ("target", ".git")]
        for fn in files:
            if not fn.endswith(".rs"):
                continue
            try:
                txt = open(os.path.join(dp, fn), encoding="utf-8", errors="replace").read()
                if pat.search(txt):
                    return True
            except OSError:
                pass
    return False


def _is_tool_config(path: str) -> bool:
    parts = path.split("/")
    base = parts[-1]
    if parts[0] in TOOL_CONFIG_DIRS:
        return True
    if base in TOOL_CONFIG_EXACT:
        return True
    if base.startswith(("azure-pipelines", "lefthook", "tsconfig", "eslint", ".eslintrc", "biome.json", ".golangci.", "vitest.config.", "jest.config.", "playwright.config.", "docker-compose", "Taskfile")):
        return True
    if re.match(r"^compose\.ya?ml$", base):
        return True
    if base.endswith((".tf", ".tfvars")):
        return True
    if len(parts) >= 3 and parts[0] == "config" and parts[1] in ("pmd", "checkstyle"):
        return True
    return False


def _is_contract_path(path: str) -> bool:
    parts = path.split("/")
    if any(seg.lower() in CONTRACT_DIRS for seg in parts[:-1]):
        return True
    _, ext = os.path.splitext(parts[-1].lower())
    return ext in CONTRACT_EXTS


def _is_helm_chart_member(repo_root: str, path: str, base_sha: str) -> bool:
    parts = path.split("/")
    for i in range(len(parts) - 1, -1, -1):
        prefix = "/".join(parts[:i])
        chart_rel = f"{prefix}/Chart.yaml" if prefix else "Chart.yaml"
        if os.path.isfile(os.path.join(repo_root, chart_rel)):
            return True
        rc, _ = _git_bytes(["cat-file", "-e", f"{base_sha}:{chart_rel}"], repo_root)
        if rc == 0:
            return True
    return False


def _is_k8s_manifest(repo_root: str, path: str, base_sha: str) -> bool:
    parts = path.split("/")
    if parts[0] in (".github", ".gitlab"):
        return False
    lower = path.lower()
    if not lower.endswith((".yaml", ".yml")):
        return False
    full = os.path.join(repo_root, path)
    text = ""
    if os.path.isfile(full) and not os.path.islink(full):
        try:
            text = open(full, encoding="utf-8", errors="replace").read(65536)
        except OSError:
            return False
    else:
        rc, raw = _git_bytes(["show", f"{base_sha}:{path}"], repo_root)
        if rc == 0:
            text = raw[:65536].decode("utf-8", "replace")
    return bool(re.search(r"(?m)^apiVersion:", text) and re.search(r"(?m)^kind:", text))


def _is_container_file(base: str) -> bool:
    return (
        base in ("Dockerfile", "Containerfile", ".dockerignore")
        or base.startswith("Dockerfile.")
        or base.endswith(".Dockerfile")
    )


def _is_test_path(stack: str, path: str) -> bool:
    parts = path.split("/")
    base = parts[-1]
    dirs = set(parts[:-1])
    if stack == "python":
        return bool(dirs & {"tests", "test", "acceptance"}) or base.startswith("test_") or base.endswith("_test.py")
    if stack == "java":
        return "/src/test/" in f"/{path}"
    if stack == "js-ts":
        return bool(dirs & {"tests", "test", "__tests__", "e2e", "spec"}) or ".test." in base or ".spec." in base
    if stack == "rust":
        return bool(dirs & {"tests", "benches"})
    if stack == "go":
        return base.endswith("_test.go")
    return False


def _file_is_binary(full_path: str) -> bool:
    try:
        with open(full_path, "rb") as f:
            chunk = f.read(8192)
        return b"\x00" in chunk
    except OSError:
        return False


def _fallback_plan(
    base_sha: str,
    head_sha: str,
    files_hash: str,
    reason: str,
    changed_files: list[str],
    per_file: dict[str, str],
    smart_mode: bool = False,
) -> dict:
    return {
        "smart_mode": smart_mode,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "changed_files_hash": files_hash,
        "changed_files": sorted(set(changed_files)),
        "per_file": per_file,
        "change_classes": ["full-fallback"],
        "fallback_reason": reason,
        "steps_run": sorted(ALL_STEPS),
        "steps_skipped": {},
        "params": f"smart=0 reason={reason} base={base_sha[:12]}",
    }


def compute_steps(classes: list[str], dep_stacks: set[str], web_ui: bool) -> tuple[list[str], dict[str, str]]:
    if "full-fallback" in classes:
        return sorted(ALL_STEPS), {}

    run_set: set[str] = {"integrity"}
    active_stacks: set[str] = set()

    for cls in classes:
        if cls in ("docs-only", "static-assets"):
            continue
        elif cls.startswith("tests-only:"):
            st = cls.split(":", 1)[1]
            active_stacks.add(st)
            run_set.update(STACK_STATIC_STEPS.get(st, ()))
            run_set.update(STACK_TEST_STEPS.get(st, ()))
            run_set.update(("static.hygiene", "tests.linked-rules", "properties"))
            if st == "js-ts" or web_ui:
                run_set.add("ui.bombadil")
        elif cls.startswith("single-stack-code:"):
            st = cls.split(":", 1)[1]
            active_stacks.add(st)
            run_set.update(STACK_STATIC_STEPS.get(st, ()))
            run_set.update(STACK_TEST_STEPS.get(st, ()))
            run_set.update(("static.complexity", "static.hygiene", "tests.linked-rules", "fuzz", "properties", "ui.bombadil", "mutation", "load"))
        elif cls == "container-only":
            run_set.update(("static.hygiene", "static.docker", "static.trivy"))
        elif cls == "helm-k8s-only":
            run_set.update(("static.hygiene", "static.helm", "static.k8s", "static.trivy"))
        elif cls == "deps-lockfile":
            for st in dep_stacks:
                active_stacks.add(st)
                run_set.update(STACK_STATIC_STEPS.get(st, ()))
                run_set.update(STACK_TEST_STEPS.get(st, ()))
            run_set.update(("static.hygiene", "tests.linked-rules", "fuzz", "properties", "ui.bombadil", "load"))

    skipped: dict[str, str] = {}
    cls_set = set(classes)
    only_cls = classes[0] if len(classes) == 1 else ""
    only_tests = all(c.startswith("tests-only:") for c in classes) and bool(classes)

    step_to_stack = {}
    for st, ssteps in STACK_STATIC_STEPS.items():
        for s in ssteps:
            step_to_stack[s] = st
    for st, tsteps in STACK_TEST_STEPS.items():
        for s in tsteps:
            step_to_stack[s] = st

    for step in ALL_STEPS:
        if step in run_set:
            continue
        if only_cls in ("docs-only", "static-assets", "container-only", "helm-k8s-only", "deps-lockfile"):
            if step in step_to_stack and only_cls == "deps-lockfile":
                skipped[step] = f"stack {step_to_stack[step]} unchanged"
            else:
                skipped[step] = only_cls
        elif only_tests:
            if step in step_to_stack:
                skipped[step] = f"stack {step_to_stack[step]} unchanged"
            else:
                skipped[step] = "tests-only"
        elif step in step_to_stack:
            skipped[step] = f"stack {step_to_stack[step]} unchanged"
        elif step == "static.helm":
            skipped[step] = "helm unchanged"
        elif step == "static.docker":
            skipped[step] = "docker unchanged"
        elif step == "static.trivy":
            skipped[step] = "infra unchanged"
        elif step == "static.k8s":
            skipped[step] = "k8s unchanged"
        else:
            skipped[step] = ",".join(sorted(cls_set))

    return sorted(run_set), skipped


def classify_diff(
    repo_root: str,
    explicit_base: str | None = None,
    final_task: bool = False,
    trusted_home_req: str | None = None,
) -> dict:
    rc_top, top = _git_text(["rev-parse", "--show-toplevel"], repo_root)
    if rc_top != 0 or not top:
        return _fallback_plan("0" * 40, "0" * 40, "0" * 64, "git-state-error", [], {})
    repo_root = top

    head_sha = resolve_commit(repo_root, "HEAD")
    if not head_sha:
        return _fallback_plan("0" * 40, "0" * 40, "0" * 64, "git-state-error", [], {})

    # Check merge in progress
    rc_mh, _ = _git_text(["rev-parse", "--verify", "--quiet", "MERGE_HEAD"], repo_root)
    base_sha, base_err = resolve_scope_base(repo_root, explicit_base=explicit_base, trusted_home_req=trusted_home_req)
    if rc_mh == 0:
        return _fallback_plan(base_sha or ("0" * 40), head_sha, "0" * 64, "merge-in-progress", [], {})
    if base_err or not base_sha:
        return _fallback_plan("0" * 40, head_sha, "0" * 64, base_err or "git-state-error", [], {})

    # Four deterministic Git queries
    diff_specs = (
        ["diff", "--no-ext-diff", "--name-status", "-M", "-z", f"{base_sha}..HEAD"],
        ["diff", "--no-ext-diff", "--cached", "--name-status", "-M", "-z"],
        ["diff", "--no-ext-diff", "--name-status", "-M", "-z"],
    )
    raw_specs = (
        ["diff", "--no-ext-diff", "--raw", "-M", "-z", f"{base_sha}..HEAD"],
        ["diff", "--no-ext-diff", "--cached", "--raw", "-M", "-z"],
        ["diff", "--no-ext-diff", "--raw", "-M", "-z"],
    )
    numstat_specs = (
        ["diff", "--no-ext-diff", "--numstat", "-M", "-z", f"{base_sha}..HEAD"],
        ["diff", "--no-ext-diff", "--cached", "--numstat", "-M", "-z"],
        ["diff", "--no-ext-diff", "--numstat", "-M", "-z"],
    )

    hash_entries: list[str] = []
    all_paths: list[str] = []
    tracked_paths: set[str] = set()
    binary_paths: set[str] = set()
    mode_fail_reason: str | None = None

    for dspec, rspec, nspec in zip(diff_specs, raw_specs, numstat_specs):
        rc_d, out_d = _git_bytes(dspec, repo_root)
        rc_r, out_r = _git_bytes(rspec, repo_root)
        rc_n, out_n = _git_bytes(nspec, repo_root)
        if rc_d != 0 or rc_r != 0 or rc_n != 0:
            return _fallback_plan(base_sha, head_sha, "0" * 64, "git-state-error", [], {})
        for st, p1, p2 in _parse_name_status_z(out_d):
            np1 = _norm(p1)
            all_paths.append(np1)
            tracked_paths.add(np1)
            if p2 is not None:
                np2 = _norm(p2)
                all_paths.append(np2)
                tracked_paths.add(np2)
                hash_entries.append(f"{st}\t{np1}\t{np2}")
            else:
                hash_entries.append(f"{st}\t{np1}")
        for old_m, new_m, _, _, _ in _parse_raw_z(out_r):
            if old_m in ("120000", "160000") or new_m in ("120000", "160000"):
                mode_fail_reason = "symlink-or-submodule"
            elif old_m != "000000" and new_m != "000000" and old_m != new_m:
                mode_fail_reason = mode_fail_reason or "mode-change"
            elif (old_m == "000000" and new_m == "100755") or (new_m == "000000" and old_m == "100755"):
                mode_fail_reason = mode_fail_reason or "mode-change"
        binary_paths.update(_parse_numstat_z(out_n))

    rc_u, out_u = _git_bytes(["ls-files", "--others", "--exclude-standard", "-z"], repo_root)
    if rc_u != 0:
        return _fallback_plan(base_sha, head_sha, "0" * 64, "git-state-error", [], {})
    untracked_paths: list[str] = []
    for tok in out_u.split(b"\x00"):
        if not tok:
            continue
        p = _norm(tok.decode("utf-8", "replace"))
        parts = p.split("/")
        if parts[0] == ".factory" and len(parts) > 1 and parts[1] in FACTORY_OUT:
            continue
        untracked_paths.append(p)
        all_paths.append(p)
        hash_entries.append(f"?\t{p}")

    files_hash = _hash_entries(hash_entries)
    unique_paths = sorted(set(all_paths))

    if not unique_paths:
        return _fallback_plan(base_sha, head_sha, files_hash, "empty-diff", [], {})

    if mode_fail_reason:
        return _fallback_plan(base_sha, head_sha, files_hash, mode_fail_reason, unique_paths, {})

    # Check untracked files on disk for symlinks, executable bit, and binary content
    for p in untracked_paths:
        full = os.path.join(repo_root, p)
        try:
            st = os.lstat(full)
        except OSError:
            return _fallback_plan(base_sha, head_sha, files_hash, "git-state-error", unique_paths, {})
        if stat.S_ISLNK(st.st_mode):
            return _fallback_plan(base_sha, head_sha, files_hash, "symlink-or-submodule", unique_paths, {})
        if st.st_mode & 0o111:
            return _fallback_plan(base_sha, head_sha, files_hash, "mode-change", unique_paths, {})
        if stat.S_ISREG(st.st_mode) and _file_is_binary(full):
            binary_paths.add(p)

    # Also check any existing tracked changed path on disk for symlink
    for p in tracked_paths:
        full = os.path.join(repo_root, p)
        try:
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode):
                return _fallback_plan(base_sha, head_sha, files_hash, "symlink-or-submodule", unique_paths, {})
        except OSError:
            pass

    web_ui = _has_web_ui_pkg(repo_root)
    py_doctest = _has_python_doctest_config(repo_root)
    doc_build = _has_doc_build_config(repo_root)

    classes_set: set[str] = set()
    dep_stacks: set[str] = set()
    per_file: dict[str, str] = {}
    fallback_reason: str | None = None

    for p in unique_paths:
        parts = p.split("/")
        base = parts[-1]
        _, ext = os.path.splitext(base.lower())

        # 1. Business rules and .factory inputs
        if parts[0] == "business-rules":
            per_file[p] = "full-fallback:business-rules"
            fallback_reason = fallback_reason or "business-rules"
            continue
        if parts[0] == ".factory":
            per_file[p] = "full-fallback:factory-input"
            fallback_reason = fallback_reason or "factory-input"
            continue

        # 2. Build, CI, hook, tool configs
        if _is_tool_config(p):
            per_file[p] = "full-fallback:build-ci-tool-config"
            fallback_reason = fallback_reason or "build-ci-tool-config"
            continue

        # 3. Shared contracts, schemas, migrations
        if _is_contract_path(p):
            per_file[p] = "full-fallback:shared-contract-schema"
            fallback_reason = fallback_reason or "shared-contract-schema"
            continue

        # 4. Root build/tool manifests -> full-fallback
        if base in ROOT_MANIFEST_FILES:
            per_file[p] = "full-fallback:root-manifest-config"
            fallback_reason = fallback_reason or "root-manifest-config"
            continue

        # 5. Lockfiles / pure dependency lists -> deps-lockfile
        if base in LOCKFILE_STACK or (base.startswith("requirements") and base.endswith(".txt")):
            st = LOCKFILE_STACK.get(base, "python")
            dep_stacks.add(st)
            classes_set.add("deps-lockfile")
            per_file[p] = f"deps-lockfile:{st}"
            continue

        # 6. Binary check: only allowed if in static-assets allowlist and outside test/fixture dirs
        if p in binary_paths:
            if ext in STATIC_ASSET_EXTS and not (set(parts[:-1]) & TEST_FIXTURE_DIRS):
                classes_set.add("static-assets")
                per_file[p] = "static-assets"
                continue
            per_file[p] = "full-fallback:binary-file"
            fallback_reason = fallback_reason or "binary-file"
            continue

        # 7. Container files
        if _is_container_file(base):
            classes_set.add("container-only")
            per_file[p] = "container-only"
            continue

        # 8. Helm charts, K8s manifests, OPA rego policies
        if (parts[0] == "policy" and ext == ".rego") or _is_helm_chart_member(repo_root, p, base_sha) or _is_k8s_manifest(repo_root, p, base_sha):
            classes_set.add("helm-k8s-only")
            per_file[p] = "helm-k8s-only"
            continue

        # 9. Static assets (non-binary or small assets, plus .svg)
        if ext in STATIC_ASSET_EXTS or ext == ".svg":
            if set(parts[:-1]) & TEST_FIXTURE_DIRS:
                per_file[p] = "full-fallback:test-fixture-asset"
                fallback_reason = fallback_reason or "test-fixture-asset"
                continue
            if ext == ".svg" and web_ui:
                classes_set.add("single-stack-code:js-ts")
                per_file[p] = "single-stack-code:js-ts"
                continue
            classes_set.add("static-assets")
            per_file[p] = "static-assets"
            continue

        # 10. Documentation files (ONLY root or docs/, doc/, documentation/)
        is_doc_loc = (len(parts) == 1) or (parts[0] in DOC_DIRS)
        is_doc_name = (ext in DOC_EXTS) or base.startswith(DOC_PREFIXES)
        if is_doc_loc and is_doc_name:
            if doc_build:
                per_file[p] = "full-fallback:doc-build-config"
                fallback_reason = fallback_reason or "doc-build-config"
                continue
            if py_doctest and ext in (".md", ".rst"):
                classes_set.add("single-stack-code:python")
                per_file[p] = "single-stack-code:python"
                continue
            if ext == ".md" and _rust_includes_doc(repo_root, p):
                classes_set.add("single-stack-code:rust")
                per_file[p] = "single-stack-code:rust"
                continue
            classes_set.add("docs-only")
            per_file[p] = "docs-only"
            continue

        # 11. Canonical stack code / tests
        stack = None
        if ext in PY_EXTS:
            stack = "python"
        elif ext in JAVA_EXTS:
            stack = "java"
        elif ext in JS_TS_EXTS:
            stack = "js-ts"
        elif ext in RUST_EXTS:
            stack = "rust"
        elif ext in GO_EXTS:
            stack = "go"

        if stack is not None:
            if _is_test_path(stack, p):
                cls = f"tests-only:{stack}"
            else:
                cls = f"single-stack-code:{stack}"
            classes_set.add(cls)
            per_file[p] = cls
            continue

        # 12. Unknown extension or unmapped path -> fail closed
        per_file[p] = "full-fallback:unknown-path"
        fallback_reason = fallback_reason or "unknown-path"

    if fallback_reason:
        return _fallback_plan(base_sha, head_sha, files_hash, fallback_reason, unique_paths, per_file, smart_mode=False)

    classes = sorted(classes_set)

    # Decision 1 Option A (Section 8.1): final task forces --all unless strictly docs-only or static-assets.
    if final_task and not (classes_set <= {"docs-only", "static-assets"}):
        return _fallback_plan(base_sha, head_sha, files_hash, "final-task-force-all", unique_paths, per_file, smart_mode=False)

    steps_run, steps_skipped = compute_steps(classes, dep_stacks, web_ui)
    cls_str = ",".join(classes)
    params = f"smart=1 base={base_sha[:12]} files={files_hash[:12]} classes={cls_str} skipped={len(steps_skipped)}"
    return {
        "smart_mode": True,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "changed_files_hash": files_hash,
        "changed_files": unique_paths,
        "per_file": per_file,
        "change_classes": classes,
        "fallback_reason": None,
        "steps_run": steps_run,
        "steps_skipped": steps_skipped,
        "params": params,
    }


def safe_write_repo_file(repo_root: str, rel_path: str, content: str, mode: int = 0o644) -> None:
    """Write a file inside repo_root failing closed on any symlink ancestor or leaf."""
    real_root = os.path.realpath(repo_root)
    rel_parts = [p for p in rel_path.replace("\\", "/").split("/") if p and p != "."]
    if not rel_parts or any(p == ".." for p in rel_parts):
        raise OSError(errno.EINVAL, "invalid relative path", rel_path)

    cur = real_root
    for comp in rel_parts[:-1]:
        cur = os.path.join(cur, comp)
        if os.path.islink(cur):
            raise OSError(errno.ELOOP, "symlink ancestor refused", cur)
        if not os.path.exists(cur):
            os.mkdir(cur, 0o755)
        elif not os.path.isdir(cur):
            raise OSError(errno.ENOTDIR, "not a directory", cur)
        real_cur = os.path.realpath(cur)
        if real_cur != real_root and not real_cur.startswith(real_root + os.sep):
            raise OSError(errno.EACCES, "path escapes repository root", cur)

    target = os.path.join(cur, rel_parts[-1])
    if os.path.islink(target):
        raise OSError(errno.ELOOP, "symlink target refused", target)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, mode)
    try:
        os.write(fd, content.encode("utf-8"))
    finally:
        os.close(fd)


def safe_remove_repo_file(repo_root: str, rel_path: str) -> None:
    """Remove a file inside repo_root failing closed if any ancestor or leaf is a symlink."""
    real_root = os.path.realpath(repo_root)
    rel_parts = [p for p in rel_path.replace("\\", "/").split("/") if p and p != "."]
    if not rel_parts or any(p == ".." for p in rel_parts):
        raise OSError(errno.EINVAL, "invalid relative path", rel_path)
    cur = real_root
    for comp in rel_parts[:-1]:
        cur = os.path.join(cur, comp)
        if os.path.islink(cur):
            raise OSError(errno.ELOOP, "symlink ancestor refused", cur)
        if not os.path.exists(cur):
            return
        real_cur = os.path.realpath(cur)
        if real_cur != real_root and not real_cur.startswith(real_root + os.sep):
            raise OSError(errno.EACCES, "path escapes repository root", cur)
    target = os.path.join(cur, rel_parts[-1])
    if os.path.islink(target):
        raise OSError(errno.ELOOP, "symlink target refused", target)
    if os.path.exists(target):
        os.unlink(target)


def safe_read_repo_file(repo_root: str, rel_path: str) -> str | None:
    """Read a file inside repo_root failing closed on any symlink ancestor or leaf."""
    real_root = os.path.realpath(repo_root)
    rel_parts = [p for p in rel_path.replace("\\", "/").split("/") if p and p != "."]
    if not rel_parts or any(p == ".." for p in rel_parts):
        raise OSError(errno.EINVAL, "invalid relative path", rel_path)
    cur = real_root
    for comp in rel_parts[:-1]:
        cur = os.path.join(cur, comp)
        if os.path.islink(cur):
            raise OSError(errno.ELOOP, "symlink ancestor refused", cur)
        if not os.path.exists(cur):
            return None
        real_cur = os.path.realpath(cur)
        if real_cur != real_root and not real_cur.startswith(real_root + os.sep):
            raise OSError(errno.EACCES, "path escapes repository root", cur)
    target = os.path.join(cur, rel_parts[-1])
    if os.path.islink(target):
        raise OSError(errno.ELOOP, "symlink target refused", target)
    if not os.path.exists(target):
        return None
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags)
    try:
        chunks = []
        while True:
            b = os.read(fd, 65536)
            if not b:
                break
            chunks.append(b)
        return b"".join(chunks).decode("utf-8", "replace")
    finally:
        os.close(fd)


def _format_explain(plan: dict) -> str:
    lines = [
        f"smart-gate: smart_mode={str(plan['smart_mode']).lower()} base={plan['base_sha'][:12]} head={plan['head_sha'][:12]}",
        f"classes: {','.join(plan['change_classes'])}",
        f"files ({len(plan['changed_files'])}): hash={plan['changed_files_hash'][:12]}",
    ]
    if plan["fallback_reason"]:
        lines.append(f"fallback_reason: {plan['fallback_reason']}")
    for f in plan["changed_files"]:
        cls = plan["per_file"].get(f, "full-fallback")
        lines.append(f"  {f} -> {cls}")
    lines.append(f"steps_run ({len(plan['steps_run'])}): {','.join(plan['steps_run'])}")
    if plan["steps_skipped"]:
        lines.append(f"steps_skipped ({len(plan['steps_skipped'])}):")
        for s in sorted(plan["steps_skipped"]):
            lines.append(f"  SKIP {s} (reason: {plan['steps_skipped'][s]})")
    else:
        lines.append("steps_skipped (0): none")
    lines.append(f"params: {plan['params']}")
    return "\n".join(lines) + "\n"


def _format_gate_plan(plan: dict) -> str:
    """Compact tab-separated lines for bash 3.2 parsing (no eval of filenames)."""
    out = [
        f"SMART_MODE\t{'1' if plan['smart_mode'] else '0'}",
        f"BASE_SHA\t{plan['base_sha']}",
        f"HEAD_SHA\t{plan['head_sha']}",
        f"FILES_COUNT\t{len(plan['changed_files'])}",
        f"CLASSES\t{','.join(plan['change_classes'])}",
        f"FALLBACK_REASON\t{plan['fallback_reason'] or ''}",
        f"PARAMS\t{plan['params']}",
        f"STEPS_RUN\t{' '.join(plan['steps_run'])}",
    ]
    for s in sorted(plan["steps_skipped"]):
        out.append(f"SKIP\t{s}\t{plan['steps_skipped'][s]}")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    base_ref: str | None = None
    as_json = False
    explain = False
    gate_plan = False
    final_task = False
    write_plan_rel: str | None = None
    repo_root = os.getcwd()

    # Special helper subcommands for symlink-safe .factory/gate/* operations
    if argv and argv[0] == "--safe-write" and len(argv) == 4:
        try:
            safe_write_repo_file(argv[1], argv[2], argv[3])
            return 0
        except OSError as exc:
            sys.stderr.write(f"factory_diff_classify.py: refused write to {argv[2]}: {exc}\n")
            return 1
    if argv and argv[0] == "--safe-remove" and len(argv) == 3:
        try:
            safe_remove_repo_file(argv[1], argv[2])
            return 0
        except OSError as exc:
            sys.stderr.write(f"factory_diff_classify.py: refused remove of {argv[2]}: {exc}\n")
            return 1
    if argv and argv[0] == "--safe-read" and len(argv) == 3:
        try:
            data = safe_read_repo_file(argv[1], argv[2])
            if data is None:
                return 3
            sys.stdout.write(data)
            return 0
        except OSError as exc:
            sys.stderr.write(f"factory_diff_classify.py: refused read of {argv[2]}: {exc}\n")
            return 1

    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--base" and i + 1 < len(argv):
            i += 1
            base_ref = argv[i]
        elif a == "--repo" and i + 1 < len(argv):
            i += 1
            repo_root = argv[i]
        elif a == "--json":
            as_json = True
        elif a == "--explain":
            explain = True
        elif a == "--gate-plan":
            gate_plan = True
        elif a == "--final-task":
            final_task = True
        elif a == "--write-plan" and i + 1 < len(argv):
            i += 1
            write_plan_rel = argv[i]
        else:
            sys.stderr.write(f"factory_diff_classify.py: unknown option: {a}\n")
            return 2
        i += 1

    plan = classify_diff(repo_root, explicit_base=base_ref, final_task=final_task)

    if write_plan_rel:
        try:
            rc_top, top = _git_text(["rev-parse", "--show-toplevel"], repo_root)
            if rc_top == 0 and top:
                safe_write_repo_file(top, write_plan_rel, json.dumps(plan, indent=2, sort_keys=True) + "\n")
        except OSError as exc:
            sys.stderr.write(f"factory_diff_classify.py: refused write to {write_plan_rel}: {exc}\n")
            return 1

    if gate_plan:
        sys.stdout.write(_format_gate_plan(plan))
    elif as_json:
        sys.stdout.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    elif explain:
        sys.stdout.write(_format_explain(plan))
    else:
        sys.stdout.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
