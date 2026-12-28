#!/usr/bin/env python3
"""Deterministic threat assessment lite for Software Factory 4.7.

Python 3.14+ standard library only. Checks the full request diff (added and deleted
lines) for high-risk security boundaries. Emits PASS with zero AI tokens when clean,
or at most 5 structured rows in .factory/checks/threat-lite.md when triggered.
Never writes source code lines or secret values to stdout or to disk.
"""

import fnmatch
import os
import re
import subprocess
import sys
import os as _fc_os, sys as _fc_sys
_fc_kb = _fc_os.path.dirname(_fc_os.path.realpath(__file__))
if _fc_kb not in _fc_sys.path:
    _fc_sys.path.insert(0, _fc_kb)
import factory_constants  # noqa: E402
import factory_git  # noqa: E402

MAX_ROWS = 5
MAX_DIFF_BYTES = 4 * 1024 * 1024  # 4 MiB safety cap

# 7 high-risk boundary categories with STRIDE threats and specific patterns.
CATEGORIES = [
    (
        "authentication",
        "spoofing, repudiation",
        [
            re.compile(r"\b(authenticate|verify_token|validate_token|jwt\.decode|jwt\.encode|check_password|hash_password|password_reset|reset_password|create_session|session_cookie|oauth2?|oidc|mfa_verify|totp_verify|login_user|set_cookie)\b", re.I),
            re.compile(r"(Authorization\s*:|Bearer\s+|Basic\s+|WWW-Authenticate)", re.I),
        ],
        ("*auth*", "*login*", "*session*", "*oauth*", "*oidc*", "*jwt*", "*password*"),
    ),
    (
        "authorization",
        "elevation of privilege, information disclosure",
        [
            re.compile(r"\b(authorize|check_permission|has_permission|require_role|require_permission|is_admin|is_superuser|can_access|check_ownership|rbac|acl_check|policy_allow|deny_access|enforce_policy)\b", re.I),
            re.compile(r"@(login_required|permission_required|roles_required|requires_auth|PreAuthorize|Secured)\b"),
        ],
        ("*permission*", "*rbac*", "*acl*", "*policy*", "*role*", "*guard*"),
    ),
    (
        "network and external input",
        "spoofing, tampering, denial of service",
        [
            re.compile(r"\b(subprocess\.(run|Popen|call|check_output|check_call)|os\.system|os\.popen|child_process\.(exec|spawn|execSync)|Runtime\.getRuntime\(\)\.exec|pickle\.loads?|yaml\.load\s*\(|marshal\.loads|eval\s*\(|exec\s*\()"),
            re.compile(r"\b(requests\.(get|post|put|delete|patch|request)|urllib\.request\.urlopen|httpx\.(get|post|Client|AsyncClient)|aiohttp\.ClientSession|http\.(Get|Post|Do)|fetch\s*\()"),
            re.compile(r"""(@(app|router|bp|blueprint)\.(route|get|post|put|delete|patch)|http\.HandleFunc|app\.(get|post|put|delete|use)\s*\(\s*['"/])"""),
        ],
        ("*route*", "*endpoint*", "*handler*", "*controller*", "*webhook*", "*proxy*", "*openapi*", "*swagger*", "*.graphql", "*.proto"),
    ),
    (
        "cryptography",
        "spoofing, tampering, information disclosure",
        [
            re.compile(r"\b(verify\s*=\s*False|InsecureSkipVerify\s*:\s*true|CERT_NONE|check_hostname\s*=\s*False|rejectUnauthorized\s*:\s*false)\b"),
            re.compile(r"\b(hashlib\.(md5|sha1)|DES|RC4|ECB|AES\.new|HMAC|hmac\.new|rsa\.generate|Ed25519|X509|ssl\.SSLContext|tls\.Config|crypto\.createCipher)\b"),
        ],
        ("*crypto*", "*cipher*", "*tls*", "*ssl*", "*cert*", "*sign*"),
    ),
    (
        "secrets",
        "information disclosure",
        [
            re.compile(r"\b(secret_key|api_key|private_key|client_secret|master_key|kms_key|vault_token|aws_secret_access_key|signing_key|encryption_key)\b\s*[:=]", re.I),
            re.compile(r"""\b(boto3\.client\s*\(\s*['"](secretsmanager|kms)['"]|hvac\.Client|SecretManagerServiceClient|KeyVault|load_dotenv)\b"""),
        ],
        ("*secret*", "*credential*", "*vault*", "*kms*", "*.env*"),
    ),
    (
        "database and file system",
        "tampering, information disclosure, denial of service",
        [
            re.compile(r"\b(tarfile\.open|zipfile\.ZipFile|\.extractall\s*\(|shutil\.unpack_archive|os\.chmod|os\.chown|os\.symlink|tempfile\.mktemp)\b"),
            re.compile(r"""\b(execute\s*\(\s*f?['"].*(SELECT|INSERT|UPDATE|DELETE|DROP|ALTER)\b|raw_sql|text\s*\(\s*f['"]|cursor\.execute\s*\()""", re.I),
            re.compile(r"\b(send_file|FileResponse|multipart/form-data|UploadFile|multer)\b"),
        ],
        ("*migration*", "*migrate*", "*alembic*", "*.sql", "*upload*", "*storage*", "*archive*"),
    ),
    (
        "privileges and configuration",
        "elevation of privilege, tampering",
        [
            re.compile(r"(^\s*USER\s+root\b|privileged\s*:\s*true|allowPrivilegeEscalation\s*:\s*true|hostNetwork\s*:\s*true|hostPID\s*:\s*true|runAsUser\s*:\s*0\b)", re.I),
            re.compile(r"""(Access-Control-Allow-Origin\s*[:=]\s*['"]?\*|allow_origins\s*=\s*\[\s*['"]\*['"]|CORS_ALLOW_ALL_ORIGINS\s*=\s*True|kind\s*:\s*ClusterRoleBinding)""", re.I),
            re.compile(r"\b(chmod\s+[0-7]*7[0-7]*|sudo\s+|setuid|CAP_SYS_ADMIN|NET_ADMIN)\b"),
        ],
        ("Dockerfile*", "*.dockerfile", "*docker-compose*", "*k8s*", "*helm*", "*rbac*", "*cors*", "*security*", ".factory/security.txt"),
    ),
]

DOC_EXTS = tuple(sorted(factory_constants.DOC_EXTS))
DOC_SECURITY_ALLOW = ("requirements", "constraints", "security.txt", "review-paths.txt", "required-tools.txt")
TEST_DIR_PARTS = {"tests", "test", "__tests__", "spec", "specs", "fixtures", "testdata"}
TEST_NAME_RE = re.compile(r"(^test_|_test\.[^.]+$|\.test\.[^.]+$|\.spec\.[^.]+$)", re.I)
SAFE_REF_RE = re.compile(r"^[A-Za-z0-9._/@^{}~-]+$")


def _git(args, cwd="."):
    try:
        p = factory_git.run_git(list(args), cwd=cwd, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr
    except (subprocess.TimeoutExpired, OSError) as e:
        return 127, "", str(e)


def _validate_ref(ref, cwd="."):
    if not ref or ref.startswith("-") or not SAFE_REF_RE.match(ref):
        return False
    rc, out, _ = _git(["rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}"], cwd)
    return rc == 0 and bool(out.strip())


def _is_symlink_anywhere(root, rel_path):
    cur = root
    for part in rel_path.split("/"):
        if not part or part == ".":
            continue
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            return True
    return False


def _within_root(root_real, path):
    real = os.path.realpath(path)
    return real == root_real or real.startswith(root_real + os.sep)


def _is_test_path(rel_path):
    norm = rel_path.replace("\\", "/").lstrip("./")
    parts = norm.split("/")
    if any(p.lower() in TEST_DIR_PARTS for p in parts[:-1]):
        return True
    return bool(TEST_NAME_RE.search(parts[-1]))


def _is_doc_only_path(rel_path):
    norm = rel_path.replace("\\", "/").lstrip("./")
    base = os.path.basename(norm).lower()
    if base.startswith(("license", "changelog", "readme", "contributing")):
        return True
    if any(tok in base for tok in DOC_SECURITY_ALLOW):
        return False
    return base.endswith(DOC_EXTS)


def _load_review_paths(root):
    patterns = []
    kit_root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    candidates = [
        os.path.join(kit_root, "templates", "review-paths.txt"),
        os.path.join(root, ".factory", "review-paths.txt"),
    ]
    for p in candidates:
        if os.path.islink(p) or not os.path.isfile(p):
            continue
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    s = line.strip()
                    if s and not s.startswith("#"):
                        patterns.append(s)
        except OSError:
            pass
    return patterns


def _matches_any(rel_path, patterns):
    norm = rel_path.replace("\\", "/").lstrip("./")
    base = os.path.basename(norm)
    for pat in patterns:
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(base, pat):
            return True
    return False


def _find_existing_controls(root):
    """Find OWASP tags in active tasks and abuse-case test names in the repo."""
    controls = {}
    root_real = os.path.realpath(root)
    # 1. Scan test files for abuse_* or owasp test functions.
    rc, out, _ = _git(["ls-files"], root)
    if rc == 0:
        for rel in out.splitlines():
            if not _is_test_path(rel):
                continue
            full = os.path.join(root, rel)
            if os.path.islink(full) or not os.path.isfile(full) or not _within_root(root_real, full):
                continue
            try:
                if os.path.getsize(full) > 512 * 1024:
                    continue
                txt = open(full, "r", encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for m in re.finditer(r"\b(abuse_[a-z0-9_]+|test_[a-z0-9_]*(auth|rbac|acl|csrf|cors|sqli|xss|ssrf|crypto|secret|priv|owasp)[a-z0-9_]*)\b", txt, re.I):
                name = m.group(1)
                low = name.lower()
                if any(k in low for k in ("a01", "rbac", "acl", "role", "perm", "owner", "other_user")):
                    controls.setdefault("authorization", name)
                if any(k in low for k in ("a07", "auth", "login", "session", "token", "jwt", "password")):
                    controls.setdefault("authentication", name)
                if any(k in low for k in ("a05", "a10", "ssrf", "inject", "exec", "input", "route", "csrf", "xss")):
                    controls.setdefault("network and external input", name)
                if any(k in low for k in ("a02", "a04", "crypto", "tls", "ssl", "cert", "hash")):
                    controls.setdefault("cryptography", name)
                if any(k in low for k in ("secret", "key", "cred", "leak")):
                    controls.setdefault("secrets", name)
                if any(k in low for k in ("sqli", "sql", "upload", "path", "traversal", "zip", "tar")):
                    controls.setdefault("database and file system", name)
                if any(k in low for k in ("priv", "cors", "root", "config", "container")):
                    controls.setdefault("privileges and configuration", name)
    return controls


def _parse_diff(diff_text):
    """Yield (rel_path, line_no, sign, text) for added (+) and deleted (-) lines."""
    cur_file = None
    old_ln = 0
    new_ln = 0
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            cur_file = None
            continue
        if raw.startswith("+++ "):
            p = raw[4:].strip()
            if p == "/dev/null":
                continue
            if p.startswith("b/"):
                p = p[2:]
            cur_file = p
            continue
        if raw.startswith("--- "):
            if cur_file is None:
                p = raw[4:].strip()
                if p != "/dev/null":
                    cur_file = p[2:] if p.startswith("a/") else p
            continue
        if raw.startswith("@@ "):
            m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
            if m:
                old_ln = int(m.group(1))
                new_ln = int(m.group(2))
            continue
        if cur_file is None:
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            yield cur_file, new_ln, "+", raw[1:]
            new_ln += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            yield cur_file, max(old_ln, 1), "-", raw[1:]
            old_ln += 1


def _resolve_base(root, base_ref=None):
    if base_ref is not None:
        if not _validate_ref(base_ref, root):
            return None, "invalid base ref"
        rc, out, _ = _git(["rev-parse", "--verify", "--end-of-options", base_ref + "^{commit}"], root)
        return (out.strip() if rc == 0 else None), None
    base_file = os.path.join(root, ".factory", "BASE")
    if os.path.isfile(base_file) and not os.path.islink(base_file):
        try:
            ref = open(base_file, "r", encoding="utf-8", errors="replace").read().strip()
        except OSError:
            ref = ""
        if ref and _validate_ref(ref, root):
            rc, out, _ = _git(["merge-base", "--end-of-options", ref, "HEAD"], root)
            if rc == 0 and out.strip():
                return out.strip(), None
            rc, out, _ = _git(["rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], root)
            if rc == 0 and out.strip():
                return out.strip(), None
    for cand in ("main", "master", "HEAD~1"):
        if _validate_ref(cand, root):
            rc, out, _ = _git(["merge-base", cand, "HEAD"], root)
            if rc == 0 and out.strip():
                return out.strip(), None
    rc, out, _ = _git(["rev-parse", "--verify", "HEAD"], root)
    if rc == 0 and out.strip():
        return out.strip(), None
    return None, "not a git repository or no commits"


def _write_report(root, rows, base_sha, head_sha):
    checks_dir = os.path.join(root, ".factory", "checks")
    if _is_symlink_anywhere(root, ".factory") or _is_symlink_anywhere(root, ".factory/checks"):
        raise ValueError(".factory or .factory/checks must not be a symlink")
    os.makedirs(checks_dir, exist_ok=True)
    report_path = os.path.join(checks_dir, "threat-lite.md")
    if os.path.islink(report_path):
        raise ValueError(".factory/checks/threat-lite.md must not be a symlink")
    lines = [
        "# Threat assessment lite",
        "",
        f"Base: {base_sha[:12]}  Head: {head_sha[:12]}",
        "",
    ]
    if not rows:
        lines.append("PASS threat-lite: 0 high-risk boundaries triggered")
    else:
        lines.append(f"WARN threat-lite: {len(rows)} {'category needs' if len(rows) == 1 else 'categories need'} review")
        lines.append("category | file:line | threat | existing control or test | result")
        for r in rows:
            lines.append(f"{r['category']} | {r['where']} | {r['threat']} | {r['control']} | pending")
    content = "\n".join(lines) + "\n"
    if not _within_root(os.path.realpath(root), checks_dir):
        raise ValueError('.factory/checks escapes repository root')
    fd = os.open(report_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, content.encode("utf-8"))
    finally:
        os.close(fd)
    return report_path


def assess(root=".", base_ref=None):
    """Run deterministic threat assessment lite. Returns (rc, text, rows)."""
    root_real = os.path.realpath(root)
    if _is_symlink_anywhere(root_real, ".factory"):
        return 2, "ERROR threat-lite: .factory must not be a symlink\n", []

    base_sha, err = _resolve_base(root_real, base_ref)
    if err or not base_sha:
        return 2, f"ERROR threat-lite: {err or 'cannot resolve base commit'}\n", []

    rc_h, head_out, _ = _git(["rev-parse", "--verify", "HEAD"], root_real)
    head_sha = head_out.strip() if rc_h == 0 else "HEAD"

    # Full request diff including committed and working-tree changes against base.
    rc, diff_out, diff_err = _git(["diff", "--unified=0", "--no-ext-diff", base_sha, "--"], root_real)
    if rc != 0:
        return 2, f"ERROR threat-lite: git diff failed: {diff_err.strip()[:160]}\n", []
    if len(diff_out.encode("utf-8", errors="ignore")) > MAX_DIFF_BYTES:
        diff_out = diff_out[:MAX_DIFF_BYTES]

    controls = _find_existing_controls(root_real)
    review_pats = _load_review_paths(root_real)
    hits_by_cat = {}

    for rel_path, line_no, _sign, text in _parse_diff(diff_out):
        if not rel_path or rel_path.startswith("..") or os.path.isabs(rel_path):
            continue
        if _is_test_path(rel_path) or _is_doc_only_path(rel_path):
            continue
        # Skip .factory internal logs/handoffs except .factory/security.txt.
        if rel_path.startswith(".factory/") and rel_path != ".factory/security.txt":
            continue
        for cat, stride, regexes, path_pats in CATEGORIES:
            if cat in hits_by_cat:
                continue
            matched = any(rx.search(text) for rx in regexes)
            if not matched and _matches_any(rel_path, path_pats) and _matches_any(rel_path, review_pats):
                # High-risk security file changed with non-comment, non-blank code line.
                stripped = text.strip()
                if stripped and not stripped.startswith(("#", "//", "/*", "*")):
                    matched = True
            if matched:
                hits_by_cat[cat] = {
                    "category": cat,
                    "where": f"{rel_path}:{line_no}",
                    "threat": stride,
                    "control": controls.get(cat, "none recorded"),
                }
        if len(hits_by_cat) >= MAX_ROWS:
            break

    rows = [hits_by_cat[cat] for cat, _, _, _ in CATEGORIES if cat in hits_by_cat][:MAX_ROWS]

    try:
        _write_report(root_real, rows, base_sha, head_sha)
    except (OSError, ValueError) as e:
        return 2, f"ERROR threat-lite: {e}\n", []

    if not rows:
        return 0, "PASS threat-lite: 0 high-risk boundaries triggered\n", rows

    out_lines = [
        f"WARN threat-lite: {len(rows)} {'category needs' if len(rows) == 1 else 'categories need'} review",
        "category | file:line | threat | existing control or test | result",
    ]
    for r in rows:
        out_lines.append(f"{r['category']} | {r['where']} | {r['threat']} | {r['control']} | pending")
    return 5, "\n".join(out_lines) + "\n", rows


def main(argv):
    base_ref = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print("Usage: factory_threat_lite.py [--base <ref>]")
            return 0
        if a == "--base":
            if i + 1 >= len(argv):
                sys.stderr.write("ERROR threat-lite: --base requires a ref\n")
                return 2
            base_ref = argv[i + 1]
            i += 2
            continue
        if a.startswith("--base="):
            base_ref = a.split("=", 1)[1]
            i += 1
            continue
        sys.stderr.write(f"ERROR threat-lite: unknown argument: {a}\n")
        return 2
    rc, text, _ = assess(".", base_ref=base_ref)
    sys.stdout.write(text)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
