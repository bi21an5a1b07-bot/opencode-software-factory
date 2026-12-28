#!/usr/bin/env python3
"""Interactive language selection and missing-software check for Software Factory 4.6.

This script checks system tools for core factory operations and the languages that the
user selects. It never installs external tools. When tools are missing, it prints an
explicit warning and a single one-line install command for the detected OS.

Usage:
  factory_lang_check.py [--languages LIST|all|none] [--config-dir DIR]
                        [--interactive] [--dry-run]
"""
import json
import os
import platform
import shutil
import sys
import os as _fl_os, sys as _fl_sys
_fl_kb = _fl_os.path.dirname(_fl_os.path.realpath(__file__))
if _fl_kb not in _fl_sys.path:
    _fl_sys.path.insert(0, _fl_kb)
import factory_lock  # noqa: E402

if sys.version_info < (3, 14):
    sys.stderr.write("factory_lang_check.py: Python 3.14 or newer is required.\n")
    sys.exit(1)

STACK_ORDER = ("java", "kotlin", "python", "js", "rust", "go", "infra")

STACK_LABELS = {
    "java": "Java (Gradle/Maven)",
    "kotlin": "Kotlin (Gradle/Maven)",
    "python": "Python (3.14+)",
    "js": "JavaScript/TypeScript",
    "rust": "Rust",
    "go": "Go",
    "infra": "Docker/Helm/Kubernetes",
}

STACK_ALIASES = {
    "1": "java",
    "java": "java",
    "jvm": "java",
    "2": "kotlin",
    "kotlin": "kotlin",
    "kt": "kotlin",
    "3": "python",
    "python": "python",
    "py": "python",
    "4": "js",
    "js": "js",
    "ts": "js",
    "javascript": "js",
    "typescript": "js",
    "node": "js",
    "nodejs": "js",
    "5": "rust",
    "rust": "rust",
    "rs": "rust",
    "6": "go",
    "go": "go",
    "golang": "go",
    "7": "infra",
    "infra": "infra",
    "docker": "infra",
    "helm": "infra",
    "k8s": "infra",
    "kubernetes": "infra",
}

# Core tools required for Software Factory operation (never includes squawk, prek, or a second complexity tool).
CORE_TOOLS = ("git", "wt", "jq", "shellcheck", "python3")

# Required tools per selected language/stack.
STACK_TOOLS = {
    "java": ("java", "javac"),
    "kotlin": ("java", "kotlinc"),
    "python": ("uv", "ruff", "pyright"),
    "js": ("node", "npm"),
    "rust": ("rustc", "cargo"),
    "go": ("go", "gofmt", "golangci-lint"),
    "infra": ("helm", "kubeconform", "hadolint", "kube-linter"),
}

# macOS Homebrew package names per tool.
BREW_PKGS = {
    "git": "git",
    "wt": "worktrunk",
    "jq": "jq",
    "shellcheck": "shellcheck",
    "python3": "python@3.14",
    "java": "openjdk",
    "javac": "openjdk",
    "kotlinc": "kotlin",
    "uv": "uv",
    "ruff": "ruff",
    "pyright": "pyright",
    "node": "node",
    "npm": "node",
    "rustc": "rust",
    "cargo": "rust",
    "go": "go",
    "gofmt": "go",
    "golangci-lint": "golangci-lint",
    "helm": "helm",
    "kubeconform": "kubeconform",
    "hadolint": "hadolint",
    "kube-linter": "kube-linter",
}

# Linux apt-get packages (for tools available in apt) and fallback single-command installers.
APT_PKGS = {
    "git": "git",
    "jq": "jq",
    "shellcheck": "shellcheck",
    "python3": "python3",
    "java": "default-jdk",
    "javac": "default-jdk",
    "node": "nodejs",
    "npm": "npm",
    "rustc": "rustc",
    "cargo": "cargo",
    "go": "golang-go",
    "gofmt": "golang-go",
}

# Linux dnf packages (for tools available in dnf).
DNF_PKGS = {
    "git": "git",
    "jq": "jq",
    "shellcheck": "ShellCheck",
    "python3": "python3",
    "java": "java-latest-openjdk-devel",
    "javac": "java-latest-openjdk-devel",
    "node": "nodejs",
    "npm": "npm",
    "rustc": "rust",
    "cargo": "cargo",
    "go": "golang",
    "gofmt": "golang",
}

# Direct one-line installers on Linux for tools not reliably in distro repos.
LINUX_EXTRA_CMDS = {
    "wt": "cargo install worktrunk",
    "kotlinc": "brew install kotlin",
    "uv": "curl -LsSf https://astral.sh/uv/install.sh | sh",
    "ruff": "uv tool install ruff",
    "pyright": "uv tool install pyright",
    "golangci-lint": "go install github.com/golangci/golangci-lint/v2/cmd/golangci-lint@latest",
    "helm": "curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash",
    "kubeconform": "go install github.com/yannh/kubeconform/cmd/kubeconform@latest",
    "hadolint": "brew install hadolint",
    "kube-linter": "go install golang.stackrox.io/kube-linter/cmd/kube-linter@latest",
}


def detect_os_family():
    """Return one of: 'darwin', 'linux-apt', 'linux-dnf'."""
    override = os.environ.get("FACTORY_OS_OVERRIDE", "").strip().lower()
    if override in ("darwin", "macos", "osx"):
        return "darwin"
    if override in ("linux-apt", "apt", "debian", "ubuntu"):
        return "linux-apt"
    if override in ("linux-dnf", "dnf", "fedora", "rhel"):
        return "linux-dnf"
    if sys.platform == "darwin" or platform.system().lower() == "darwin":
        return "darwin"
    if shutil.which("apt-get"):
        return "linux-apt"
    if shutil.which("dnf"):
        return "linux-dnf"
    return "linux-apt"


def parse_languages(spec):
    """Parse a comma- or space-separated language list. Raises ValueError on unknown token."""
    raw = (spec or "").strip().lower()
    if not raw:
        return []
    tokens = [t.strip() for t in raw.replace(",", " ").split() if t.strip()]
    selected = []
    unknown = []
    for tok in tokens:
        if tok in ("all", "none"):
            continue
        canon = STACK_ALIASES.get(tok)
        if not canon:
            unknown.append(tok)
        elif canon not in selected:
            selected.append(canon)
    if unknown:
        valid = ", ".join(STACK_ORDER)
        raise ValueError(f"unknown language(s): {', '.join(unknown)}. Valid values: {valid}, all, none")
    if "all" in tokens:
        return list(STACK_ORDER)
    if "none" in tokens:
        return []
    return [s for s in STACK_ORDER if s in selected]


def config_path(cfg_dir):
    return os.path.join(cfg_dir, "languages.json")


def load_saved_languages(cfg_dir):
    path = config_path(cfg_dir)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    langs = data.get("languages")
    if not isinstance(langs, list):
        return None
    return [s for s in STACK_ORDER if s in langs]


def save_languages(cfg_dir, langs, version="4.6"):
    os.makedirs(cfg_dir, exist_ok=True)
    path = config_path(cfg_dir)
    tmp = f"{path}.tmp.{os.getpid()}"
    payload = json.dumps({"languages": list(langs), "version": version}, indent=2) + "\n"
    with factory_lock.safe_open_write(tmp, "w", encoding="utf-8", root=cfg_dir) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return path


def required_tools_for(langs):
    tools = []
    for t in CORE_TOOLS:
        if t not in tools:
            tools.append(t)
    for s in langs:
        for t in STACK_TOOLS.get(s, ()):
            if t not in tools:
                tools.append(t)
    return tools


def find_missing_tools(langs, path_env=None):
    """Return list of missing required tool names for core + selected languages."""
    tools = required_tools_for(langs)
    missing = []
    for t in tools:
        if shutil.which(t, path=path_env) is None:
            missing.append(t)
    return missing


def build_install_command(missing, os_family=None):
    """Build a single one-line install command for the missing tools on the target OS."""
    if not missing:
        return ""
    fam = os_family or detect_os_family()
    if fam == "darwin":
        pkgs = []
        for t in missing:
            p = BREW_PKGS.get(t, t)
            if p not in pkgs:
                pkgs.append(p)
        return "brew install " + " ".join(pkgs)

    pkg_map = APT_PKGS if fam == "linux-apt" else DNF_PKGS
    sys_pkgs = []
    extras = []
    for t in missing:
        if t in pkg_map:
            p = pkg_map[t]
            if p not in sys_pkgs:
                sys_pkgs.append(p)
        else:
            cmd = LINUX_EXTRA_CMDS.get(t)
            if cmd and cmd not in extras:
                extras.append(cmd)

    parts = []
    if sys_pkgs:
        if fam == "linux-apt":
            parts.append("sudo apt-get update && sudo apt-get install -y " + " ".join(sys_pkgs))
        else:
            parts.append("sudo dnf install -y " + " ".join(sys_pkgs))
    parts.extend(extras)
    return " && ".join(parts)


def prompt_languages(out, inp, saved=None):
    """Interactively prompt the user to select supported languages."""
    out.write("\nSelect the languages and stacks that you use with Software Factory:\n")
    for idx, key in enumerate(STACK_ORDER, 1):
        out.write(f"  {idx}. {key:<7s} - {STACK_LABELS[key]}\n")
    if saved is not None:
        cur = ", ".join(saved) if saved else "none"
        out.write(f"Current selection: {cur}\n")
        out.write("Enter comma-separated names or numbers, 'all', 'none', or press Enter to keep current: ")
    else:
        out.write("Enter comma-separated names or numbers, 'all', or 'none' [all]: ")
    out.flush()
    while True:
        line = inp.readline()
        if line == "":
            return list(saved) if saved is not None else list(STACK_ORDER)
        ans = line.strip()
        if not ans:
            return list(saved) if saved is not None else list(STACK_ORDER)
        try:
            return parse_languages(ans)
        except ValueError as exc:
            out.write(f"Invalid selection: {exc}\n")
            out.write("Try again (comma-separated names or numbers, 'all', or 'none'): ")
            out.flush()


def report_missing(langs, missing, out, os_family=None):
    """Print missing-software status, explicit warning, and one-line install command."""
    selected_str = ", ".join(langs) if langs else "none (core tools only)"
    out.write(f"INFO     selected languages: {selected_str}\n")
    if not missing:
        out.write("OK       all required tools for selected languages are installed.\n")
        return ""
    cmd = build_install_command(missing, os_family=os_family)
    out.write(
        "WARNING: Required software is missing (" + ", ".join(missing) + "). "
        "Software Factory will not function properly until all required software is installed on your system.\n"
    )
    out.write("Install command (run this one-line command yourself):\n")
    out.write(f"  {cmd}\n")
    return cmd


def run_check(
    cfg_dir,
    out,
    inp=None,
    languages_arg=None,
    interactive=False,
    dry_run=False,
    version="4.6",
    path_env=None,
    os_family=None,
):
    """Coordinate language selection, saving languages.json, and missing-tool check.

    Returns (langs, missing, changed_count).
    """
    saved = load_saved_languages(cfg_dir)
    changed = 0

    if languages_arg is not None:
        langs = parse_languages(languages_arg)
        if dry_run:
            out.write(f"PLAN     save languages ({', '.join(langs) if langs else 'none'}) to {config_path(cfg_dir)}\n")
            changed += 1
        elif saved != langs:
            save_languages(cfg_dir, langs, version=version)
            out.write(f"DONE     saved languages to {config_path(cfg_dir)}\n")
            changed += 1
        else:
            out.write(f"KEEP     languages.json ({', '.join(langs) if langs else 'none'})\n")
    elif interactive:
        langs = prompt_languages(out, inp or sys.stdin, saved=saved)
        if dry_run:
            out.write(f"PLAN     save languages ({', '.join(langs) if langs else 'none'}) to {config_path(cfg_dir)}\n")
            changed += 1
        elif saved != langs:
            save_languages(cfg_dir, langs, version=version)
            out.write(f"DONE     saved languages to {config_path(cfg_dir)}\n")
            changed += 1
        else:
            out.write(f"KEEP     languages.json ({', '.join(langs) if langs else 'none'})\n")
    else:
        if saved is not None:
            langs = saved
            out.write(f"KEEP     languages.json ({', '.join(langs) if langs else 'none'})\n")
        else:
            out.write("INFO     language check skipped in non-interactive mode (pass --languages LIST|all to check language tools)\n")
            return None, [], 0

    missing = find_missing_tools(langs, path_env=path_env)
    report_missing(langs, missing, out, os_family=os_family)
    return langs, missing, changed


def main(argv):
    cfg_dir = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "factory")
    languages_arg = None
    interactive = False
    dry_run = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            sys.stdout.write(__doc__.strip() + "\n")
            return 0
        elif a == "--languages" and i + 1 < len(argv):
            i += 1
            languages_arg = argv[i]
        elif a.startswith("--languages="):
            languages_arg = a.split("=", 1)[1]
        elif a == "--config-dir" and i + 1 < len(argv):
            i += 1
            cfg_dir = argv[i]
        elif a == "--interactive":
            interactive = True
        elif a == "--dry-run":
            dry_run = True
        else:
            sys.stderr.write(f"factory_lang_check.py: unknown option {a}\n")
            return 2
        i += 1

    try:
        run_check(
            cfg_dir=cfg_dir,
            out=sys.stdout,
            inp=sys.stdin,
            languages_arg=languages_arg,
            interactive=interactive,
            dry_run=dry_run,
        )
    except ValueError as exc:
        sys.stderr.write(f"factory_lang_check.py: {exc}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
