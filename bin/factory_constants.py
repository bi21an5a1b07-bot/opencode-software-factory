#!/usr/bin/env python3
"""Canonical shared constants and compiled regexes for Software Factory 4.7."""
import re

DOC_EXTS = frozenset({".md", ".mdx", ".txt", ".rst", ".adoc", ".org"})

DEP_FILES = (
    "requirements*.txt", "pyproject.toml", "poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock",
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "npm-shrinkwrap.json",
    "pom.xml", "build.gradle", "build.gradle.kts", "gradle.lockfile", "buildscript-gradle.lockfile",
    "Cargo.toml", "Cargo.lock", "go.mod", "go.sum", "composer.lock", "Gemfile.lock", "mix.lock",
    "packages.lock.json", "pubspec.lock", "conan.lock",
)

SAST_EXT = (
    ".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".java", ".kt", ".kts", ".go", ".rs", ".rb",
    ".php", ".cs", ".scala", ".swift", ".c", ".h", ".cc", ".cpp", ".hpp",
)

REQUEST_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
BR_HEADING_RE = re.compile(r"^##\s+(BR-\d+)\s*$")
BR_FIELD_RE = re.compile(r"^([a-z-]+):\s*(.*)$")
MODEL_LINE_RE = re.compile(r'(?m)^model: "?([^"\n]+)"?\s*$')
SECRET_TOKEN_RE = re.compile(
    r"glpat-|ghp_|github_pat_|AKIA[0-9A-Z]|BEGIN [A-Z ]*PRIVATE KEY|xox[bp]-|eyJ[A-Za-z0-9_-]{20,}\."
)
KIT_PATH_TILDE_RE = re.compile(r"~/factory-kit(?![\w.-])")
KIT_PATH_HOME_RE = re.compile(r"\$HOME/factory-kit(?![\w.-])")
KIT_PATH_RES = (KIT_PATH_TILDE_RE, KIT_PATH_HOME_RE)

GO_MOD_BLOCK_RE = re.compile(r"^(require|exclude|replace|retract)\s*\($")
GO_RAPID_INLINE_RE = re.compile(r'^require\s+"?pgregory\.net/rapid"?\s+(v\S+)$')
GO_RAPID_LINE_RE = re.compile(r'^"?pgregory\.net/rapid"?\s+(v\S+)$')
TEST_PATH_RE = re.compile(r"(^|/)(tests?|spec|__tests__)/|_test\.|\.test\.|\.spec\.|(^|/)test_")
SPEC_FIELD_RE = re.compile(r"(?m)^Spec:\s*(\S+)")
HEADER_KV_RE = re.compile(r"^([A-Za-z][A-Za-z ]+): (.*)$")
URL_SCHEME_HOST_RE = re.compile(r"^[a-z][a-z0-9+.-]*://(\[[^\]]+\]|[^/:?#]+)")
CONFIG_KV_RE = re.compile(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$")
HTTP_URL_RE = re.compile(r"^https?://[^/\s:?#]+(:\d+)?(/\S*)?$")
SAFE_IDENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
SAFE_SHORT_IDENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
AGENT_REL_RE = re.compile(r"opencode/agents/factory-(.+)\.md$")
JSON_MODEL_LINE_RE = re.compile(r'(?m)^(  "model": )"[^"]*"')
