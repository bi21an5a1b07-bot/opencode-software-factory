#!/usr/bin/env python3
"""Deterministic repository hygiene gate for Software Factory 4.7 (W-01 through W-11).

Zero AI tokens at runtime. Wired into tools/build-release-zip.py and CI.
Usage:
  check-repo-hygiene.py [--repo DIR] [--tests DIR]
"""
import ast
import collections
import json
import os
import re
import shutil
import stat
import subprocess
import sys

if sys.version_info < (3, 14):
    sys.stderr.write("check-repo-hygiene.py: Python 3.14 or newer is required.\n")
    sys.exit(2)

sys.dont_write_bytecode = True

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache"}
SKIP_FILES = {".DS_Store", "factory-setup.md", "template.md", "build.py"}


def _is_python_file(path):
    if path.endswith(".py"):
        return True
    try:
        with open(path, "rb") as f:
            first = f.readline(128).decode("utf-8", "replace")
        return first.startswith("#!") and "python" in first
    except OSError:
        return False


def _is_shell_file(path):
    if path.endswith(".sh"):
        return True
    try:
        with open(path, "rb") as f:
            first = f.readline(128).decode("utf-8", "replace")
        return first.startswith("#!") and ("bash" in first or "/sh" in first)
    except OSError:
        return False


def _bin_py_files(repo, exclude=()):
    bdir = os.path.join(repo, "bin")
    out = []
    if not os.path.isdir(bdir):
        return out
    for fn in sorted(os.listdir(bdir)):
        if fn in exclude:
            continue
        p = os.path.join(bdir, fn)
        if os.path.isfile(p) and _is_python_file(p):
            out.append((fn, p))
    return out


def check_git_safety(repo):
    """W-01 & W-02: Enforce factory_git wrapper and --end-of-options on variable refs."""
    errs = []
    for fn, p in _bin_py_files(repo, exclude=("factory_git.py", "check-repo-hygiene.py")):
        src = open(p, encoding="utf-8").read()
        tree = ast.parse(src, filename=fn)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                low = node.name.lower()
                if "env" in low and ("clean" in low or "git" in low):
                    errs.append(
                        f"W-01: bin/{fn}:{node.lineno} defines duplicate git env helper {node.name}(); "
                        "import clean_git_env from factory_git instead."
                    )
            if isinstance(node, ast.Call):
                cname = (
                    node.func.attr
                    if isinstance(node.func, ast.Attribute)
                    else (node.func.id if isinstance(node.func, ast.Name) else "")
                )
                if cname in ("run", "Popen", "check_output", "check_call", "call"):
                    seg = ast.get_source_segment(src, node) or ""
                    if '"git"' in seg or "'git'" in seg:
                        errs.append(
                            f"W-01: bin/{fn}:{node.lineno} calls git directly; "
                            "import run_git from factory_git instead."
                        )
    # Check core bash scripts route git through factory_git and use --end-of-options on variable rev-parse/merge-base
    for rel in ("bin/factory-gate", "bin/factory-integrity", "bin/factory-reverse", "hooks/dispatch"):
        fp = os.path.join(repo, rel)
        if not os.path.isfile(fp):
            continue
        src = open(fp, encoding="utf-8").read()
        if "factory_git" not in src:
            errs.append(f"W-01: {rel} does not route git through factory_git.")
        for idx, line in enumerate(src.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.search(r'\bgit\s+rev-parse\s+--verify\s+(?!.*--end-of-options).*"\$[A-Z]', stripped):
                errs.append(
                    f"W-02: {rel}:{idx} passes a variable ref to git rev-parse without --end-of-options."
                )
            if re.search(r'\bgit\s+merge-base\s+(?!.*--end-of-options).*"\$[A-Z]', stripped):
                errs.append(
                    f"W-02: {rel}:{idx} passes a variable ref to git merge-base without --end-of-options."
                )
    return errs


def check_symlink_safe_writes(repo):
    """W-03: Forbid duplicate atomic_write and raw write open()/.write_text() outside factory_lock.py."""
    errs = []
    for fn, p in _bin_py_files(repo, exclude=("factory_lock.py", "check-repo-hygiene.py")):
        src = open(p, encoding="utf-8").read()
        lines = src.splitlines()
        tree = ast.parse(src, filename=fn)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "atomic_write":
                errs.append(
                    f"W-03: bin/{fn}:{node.lineno} duplicates atomic_write(); "
                    "use factory_lock.safe_atomic_write()."
                )
            if isinstance(node, ast.Call):
                line_txt = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
                if "hygiene:allow-direct-open" in line_txt:
                    continue
                if isinstance(node.func, ast.Name) and node.func.id == "open":
                    mode_str = ""
                    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                        mode_str = node.args[1].value
                    for kw in node.keywords:
                        if kw.arg == "mode" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            mode_str = kw.value.value
                    if any(ch in mode_str for ch in ("w", "a", "x", "+")):
                        errs.append(
                            f"W-03: bin/{fn}:{node.lineno} performs symlink-unsafe write open({mode_str!r}); "
                            "use factory_lock.safe_atomic_write() or factory_lock.safe_open_write()."
                        )
                elif isinstance(node.func, ast.Attribute) and node.func.attr in ("write_text", "write_bytes"):
                    errs.append(
                        f"W-03: bin/{fn}:{node.lineno} calls .{node.func.attr}(); "
                        "use factory_lock.safe_atomic_write()."
                    )
    return errs


def _load_gen(repo):
    tools_dir = os.path.join(repo, "tools")
    old_cwd = os.getcwd()
    try:
        os.chdir(repo)
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        if "gen" in sys.modules:
            del sys.modules["gen"]
        import gen  # noqa: E402
        return gen
    finally:
        os.chdir(old_cwd)


def check_opencode_pi_parity(repo):
    """W-04 & W-09: Verify OpenCode/Pi policy parity and canonical command_tail denies."""
    errs = []
    gen = _load_gen(repo)
    cfg = gen.cfg
    pi_path = os.path.join(repo, "pi", "policy-template.json")
    pi_tpl = json.loads(open(pi_path, encoding="utf-8").read())

    for field in ("edit_protected_control_plane", "edit_protected_repo"):
        oc_set = set(cfg.get(field, []))
        pi_set = set(pi_tpl.get(field, []))
        if oc_set != pi_set:
            errs.append(f"W-04: OpenCode/Pi parity mismatch in {field}: diff={sorted(oc_set ^ pi_set)}")

    env_path = os.path.join(repo, "standards", "stripped-env-vars.json")
    if not os.path.isfile(env_path):
        errs.append("W-04: standards/stripped-env-vars.json is missing.")
    else:
        shared_env = json.loads(open(env_path, encoding="utf-8").read())
        pi_env = pi_tpl.get("blocked_env_vars", [])
        if set(shared_env) != set(pi_env):
            errs.append(
                f"W-04: OpenCode/Pi parity mismatch in STRIPPED_ENV_VARS: diff={sorted(set(shared_env) ^ set(pi_env))}"
            )
    for rel in ("opencode/plugins/factory-path.js", "pi/extensions/factory/path-guard.ts"):
        txt = open(os.path.join(repo, rel), encoding="utf-8").read()
        if "stripped-env-vars.json" not in txt:
            errs.append(f"W-04: {rel} does not load standards/stripped-env-vars.json.")

    for cmd, tail in (
        ("factory-stash", gen.STASH_TAIL),
        ("factory-callers", gen.CALLERS_TAIL),
        ("factory-verifier-commit", gen.VERIFIER_COMMIT_TAIL),
        ("factory-workflows", gen.WORKFLOWS_TAIL),
    ):
        tset = set(tail)
        for ch in gen.SHELL_META_CHARS:
            if (f"*{cmd}*{ch}*", "deny") not in tset:
                errs.append(f"W-09: {cmd} tail missing metacharacter deny for {ch!r}")
        for seq in gen.SHELL_CTRL_SEQS:
            if (f"*{cmd}*{seq}*", "deny") not in tset:
                errs.append(f"W-09: {cmd} tail missing control-sequence deny for {seq!r}")
        for flag in gen.GIT_OVERRIDE_FLAGS:
            if (f"*{cmd}*{flag}", "deny") not in tset:
                errs.append(f"W-09: {cmd} tail missing git-flag deny for {flag!r}")
    return errs


def check_test_portability(tests_dir):
    """W-05: Forbid hardcoded /workspace/factory-4. and /home/box/ paths in tests/."""
    errs = []
    if not tests_dir or not os.path.isdir(tests_dir):
        return errs
    bad_re = re.compile(r"/workspace/factory-4\.|/home/box/")
    for fn in sorted(os.listdir(tests_dir)):
        p = os.path.join(tests_dir, fn)
        if not os.path.isfile(p):
            continue
        try:
            text = open(p, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        for idx, line in enumerate(text.splitlines(), 1):
            if "hygiene:allow-path" in line:
                continue
            if bad_re.search(line):
                errs.append(
                    f"W-05: tests/{fn}:{idx} contains hardcoded build path; derive ROOT from script directory."
                )
    return errs


def check_standards_parity(repo):
    """W-06: Cross-check protected CI patterns and factory-protected role permissions."""
    errs = []
    gen = _load_gen(repo)
    cfg = gen.cfg
    rules_md = open(os.path.join(repo, "standards", "factory-rules.md"), encoding="utf-8").read()
    fp_sh = open(os.path.join(repo, "bin", "factory-protected"), encoding="utf-8").read()
    edit_repo = " ".join(cfg.get("edit_protected_repo", []))

    ci_tokens = (
        ".gitlab-ci.yml", ".gitlab/", ".github/workflows/", ".github/actions/",
        "Jenkinsfile", "azure-pipelines*.yml", ".circleci/", ".buildkite/",
        ".travis.yml", "bitbucket-pipelines.yml", ".drone.yml", ".woodpecker*", ".cirrus.yml",
    )
    for tok in ci_tokens:
        if tok not in rules_md:
            errs.append(f"W-06: standards/factory-rules.md missing CI pattern {tok}")
        if tok not in fp_sh:
            errs.append(f"W-06: bin/factory-protected missing CI pattern {tok}")
        probe = tok.rstrip("/").replace(".yml", "")
        if probe not in edit_repo:
            errs.append(f"W-06: opencode/factory.jsonc edit_protected_repo missing CI pattern {tok}")

    for cfg_tok in (".pi/", "opencode.jsonc"):
        if cfg_tok not in rules_md:
            errs.append(f"W-06: standards/factory-rules.md missing agent config path {cfg_tok}")

    # Verify factory-protected is NOT in top-level permissions
    for r in cfg.get("permissions", []):
        if r.get("action") == "shell" and r.get("effect") == "allow" and "factory-protected" in r.get("resource", ""):
            errs.append("W-06: factory-protected must not be allowed in top-level permissions.")

    allowed_roles = {"planner", "builder", "builder-strong", "verifier"}
    for key in gen.REN:
        perms = cfg["agents"][key].get("permissions", [])
        has_fp = any(
            r.get("action") == "shell" and r.get("effect") == "allow" and r.get("resource", "").startswith("factory-protected")
            for r in perms
        )
        if key in allowed_roles and not has_fp:
            errs.append(f"W-06: role {key} must allow factory-protected.")
        if key not in allowed_roles and has_fp:
            errs.append(f"W-06: role {key} must NOT allow factory-protected.")
    return errs


def check_duplication(repo):
    """W-07: Flag duplicated regex literals (>=16 chars) and dot-containing tuples/sets across bin/."""
    errs = []
    regex_lits = collections.defaultdict(set)
    seq_lits = collections.defaultdict(set)
    for fn, p in _bin_py_files(repo, exclude=("factory_constants.py", "check-repo-hygiene.py")):
        src = open(p, encoding="utf-8").read()
        tree = ast.parse(src, filename=fn)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "re"
                    and node.func.attr in ("compile", "match", "search", "sub", "findall", "finditer", "fullmatch")
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and len(node.args[0].value) >= 16
                ):
                    regex_lits[node.args[0].value].add((fn, node.lineno))
            if isinstance(node, (ast.Tuple, ast.Set, ast.List)) and len(node.elts) >= 4:
                if all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
                    vals = tuple(sorted(e.value for e in node.elts))
                    if all("." in v for v in vals):
                        seq_lits[vals].add((fn, node.lineno))

    for pat, locs in sorted(regex_lits.items()):
        files = sorted({f for f, _ in locs})
        if len(files) >= 2:
            errs.append(
                f"W-07: Duplicate regex {pat!r} in {', '.join(files)}; import from factory_constants.py."
            )
    for vals, locs in sorted(seq_lits.items()):
        files = sorted({f for f, _ in locs})
        if len(files) >= 2:
            errs.append(
                f"W-07: Duplicate constant tuple/set ({len(vals)} items) in {', '.join(files)}; import from factory_constants.py."
            )
    return errs


def is_expected_executable(repo, rel):
    if rel in ("install", "hooks/dispatch", "tools/build-release-zip.py", "tools/gen_pi.py"):
        return True
    if rel.startswith("bin/") or rel.startswith("hooks/"):
        return True
    full = os.path.join(repo, rel)
    try:
        with open(full, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:
        return False


def check_file_modes(repo):
    """W-08: Verify on-disk lstat modes (0o755 for executables/shebangs, 0o644 otherwise)."""
    errs = []
    for dp, dns, fns in os.walk(repo):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
        for fn in sorted(fns):
            if fn in SKIP_FILES or fn.endswith(".pyc"):
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, repo).replace(os.sep, "/")
            if rel == "MANIFEST.sha256":
                continue
            st = os.lstat(full)
            actual = stat.S_IMODE(st.st_mode)
            expected = 0o755 if is_expected_executable(repo, rel) else 0o644
            ro_ok = (not os.access(repo, os.W_OK)) and (actual == (expected & ~0o222))
            if actual != expected and not ro_ok:
                errs.append(
                    f"W-08: {rel} has mode {oct(actual)}, expected {oct(expected)}; "
                    f"run chmod {expected:04o} {rel}."
                )
    return errs


def check_shell_and_dead_code(repo, tests_dir=None):
    """W-10 & W-11: bash -n, shellcheck -S warning, set -eu header, unused imports & dead functions."""
    errs = []
    sc_bin = shutil.which("shellcheck")
    sh_paths = []
    for rel in ("install", "hooks/dispatch"):
        p = os.path.join(repo, rel)
        if os.path.isfile(p) and _is_shell_file(p):
            sh_paths.append((rel, p))
    bdir = os.path.join(repo, "bin")
    if os.path.isdir(bdir):
        for fn in sorted(os.listdir(bdir)):
            p = os.path.join(bdir, fn)
            if os.path.isfile(p) and _is_shell_file(p):
                sh_paths.append((f"bin/{fn}", p))

    for rel, p in sh_paths:
        r = subprocess.run(["bash", "-n", p], capture_output=True, text=True)
        if r.returncode != 0:
            errs.append(f"W-10: bash -n failed on {rel}: {r.stderr.strip()}")
        if sc_bin:
            r2 = subprocess.run([sc_bin, "-S", "warning", p], capture_output=True, text=True)
            if r2.returncode != 0:
                first_line = (r2.stdout or r2.stderr).strip().splitlines()[:3]
                errs.append(f"W-10: shellcheck -S warning failed on {rel}: {' | '.join(first_line)}")
        lines = open(p, encoding="utf-8").read().splitlines()
        head30 = "\n".join(lines[:30])
        head100 = "\n".join(lines[:100])
        has_allow = "hygiene:allow-no-errexit" in head30
        has_set_eu = bool(re.search(r"^\s*set\s+-[a-zA-Z]*e[a-zA-Z]*u|^\s*set\s+-[a-zA-Z]*u[a-zA-Z]*e", head100, flags=re.M))
        if not has_allow and not has_set_eu:
            errs.append(
                f"W-10: {rel} omits 'set -eu' (and has no '# hygiene:allow-no-errexit <reason>' in first 30 lines)."
            )

    # W-11: Unused imports in bin/ Python files
    all_texts = []
    for root_dir in (repo, tests_dir):
        if not root_dir or not os.path.isdir(root_dir):
            continue
        for dp, dns, fns in os.walk(root_dir):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            for fn in fns:
                if fn.endswith(".pyc"):
                    continue
                fp = os.path.join(dp, fn)
                try:
                    all_texts.append((fp, open(fp, encoding="utf-8").read()))
                except (OSError, UnicodeDecodeError):
                    pass

    for fn, p in _bin_py_files(repo, exclude=("check-repo-hygiene.py",)):
        src = open(p, encoding="utf-8").read()
        src_lines = src.splitlines()
        tree = ast.parse(src, filename=fn)
        used_names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used_names.add(node.id)
        for node in tree.body:
            if isinstance(node, ast.Import):
                line_txt = src_lines[node.lineno - 1] if node.lineno <= len(src_lines) else ""
                if "noqa" in line_txt:
                    continue
                for alias in node.names:
                    bound = (alias.asname or alias.name.split(".")[0])
                    if bound.startswith("_"):
                        continue
                    if bound not in used_names:
                        errs.append(f"W-11: Unused import {bound} at bin/{fn}:{node.lineno}; remove it.")
            elif isinstance(node, ast.ImportFrom):
                if node.module == "__future__":
                    continue
                line_txt = src_lines[node.lineno - 1] if node.lineno <= len(src_lines) else ""
                if "noqa" in line_txt:
                    continue
                for alias in node.names:
                    bound = alias.asname or alias.name
                    if bound == "*" or bound.startswith("_"):
                        continue
                    if bound not in used_names:
                        errs.append(f"W-11: Unused import {bound} at bin/{fn}:{node.lineno}; remove it.")
    # W-11: Top-level private helpers must have a reference in repo/ or tests/.
    counts = collections.Counter()
    for _, text in all_texts:
        counts.update(re.findall(r"\w+", text))
    candidates = list(_bin_py_files(repo))
    tdir = os.path.join(repo, "tools")
    if os.path.isdir(tdir):
        for fn in sorted(os.listdir(tdir)):
            p = os.path.join(tdir, fn)
            if os.path.isfile(p) and _is_python_file(p):
                candidates.append((fn, p))
    for fn, p in candidates:
        tree = ast.parse(open(p, encoding="utf-8").read(), filename=fn)
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            name = node.name
            if not name.startswith("_") or (name.startswith("__") and name.endswith("__")):
                continue
            # Decorated functions can be registered entry points or hooks.
            if node.decorator_list:
                continue
            if counts[name] <= 1:
                rel = os.path.relpath(p, repo).replace(os.sep, "/")
                errs.append(
                    f"W-11: Unused private function {name}() at {rel}:{node.lineno}; "
                    "remove it or reference it from the code that uses it."
                )

    return errs


def run_all_checks(repo, tests_dir=None):
    errs = []
    errs.extend(check_git_safety(repo))
    errs.extend(check_symlink_safe_writes(repo))
    errs.extend(check_opencode_pi_parity(repo))
    errs.extend(check_test_portability(tests_dir))
    errs.extend(check_standards_parity(repo))
    errs.extend(check_duplication(repo))
    errs.extend(check_file_modes(repo))
    errs.extend(check_shell_and_dead_code(repo, tests_dir))
    return errs


def main(argv):
    repo = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
    tests_dir = None
    i = 0
    while i < len(argv):
        if argv[i] == "--repo" and i + 1 < len(argv):
            repo = os.path.realpath(argv[i + 1])
            i += 2
        elif argv[i] == "--tests" and i + 1 < len(argv):
            tests_dir = os.path.realpath(argv[i + 1])
            i += 2
        else:
            sys.stderr.write(f"check-repo-hygiene.py: unknown argument {argv[i]}\n")
            return 2
    if tests_dir is None:
        cand = os.path.join(os.path.dirname(repo), "tests")
        if os.path.isdir(cand):
            tests_dir = cand
    errs = run_all_checks(repo, tests_dir)
    if errs:
        for e in errs:
            sys.stderr.write(f"FAIL {e}\n")
        sys.stderr.write(f"check-repo-hygiene.py: FAIL ({len(errs)} issue(s))\n")
        return 1
    print("check-repo-hygiene.py: PASS (8/8 checks: W-01..W-11 clean)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
