#!/usr/bin/env python3
"""Repository-local deterministic hygiene hook runner and approver (Software Factory 4.7).

Executes <repo_root>/.factory/hygiene.py only after passing a four-layer trust boundary:
  1. Fixed path (.factory/hygiene.py), no shell parsing, no PATH lookup.
  2. Symlink and O_NOFOLLOW checks on .factory, .factory/hygiene.py, home pointers, and digest.
  3. Constant-time SHA-256 verification against <home>/.factory/approved/hygiene.py.sha256,
     followed by TOCTOU-free execution of the verified bytes via factory-python -I -.
  4. Clean environment, bounded timeout with process-group SIGKILL, and read-only worktree check.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import signal
import sqlite3
import stat
import subprocess
import sys

_KIT_BIN = os.path.dirname(os.path.realpath(__file__))
if _KIT_BIN not in sys.path:
    sys.path.insert(0, _KIT_BIN)
try:
    import factory_env as _fenv
    _fenv.apply_path(__file__)
except Exception:
    pass

if sys.version_info < (3, 14):
    sys.stderr.write(
        "factory_hygiene.py: Python 3.14 or newer is required; this is Python %d.%d.\n"
        % sys.version_info[:2]
    )
    sys.exit(2)

import factory_git  # noqa: E402
import factory_lock  # noqa: E402

MAX_HOOK_BYTES = 1024 * 1024  # 1 MiB cap
SHA64_RE = re.compile(r"^[0-9a-f]{64}$")
REQ_RE = re.compile(r"^[a-z0-9-]+$")
DEFAULT_TIMEOUT = 2
MIN_TIMEOUT = 1
MAX_TIMEOUT = 10
ENV_ALLOWLIST = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")


def _git_out(args: list[str], cwd: str) -> tuple[int, str]:
    p = factory_git.run_git(args, cwd=cwd, capture_output=True, text=True)
    return p.returncode, (p.stdout or "").strip()


def _repo_root(explicit: str | None) -> tuple[str | None, str | None]:
    cwd = explicit or os.getcwd()
    rc, top = _git_out(["rev-parse", "--show-toplevel"], cwd)
    if rc != 0 or not top:
        return None, "FAIL: cannot resolve git repository root"
    return top, None


def _trusted_home_dir(repo_root: str) -> tuple[str | None, str | None]:
    """Locate the trusted home worktree, refusing symlinks on factory-homes and request pointers."""
    rc_br, br = _git_out(["symbolic-ref", "--quiet", "--short", "HEAD"], repo_root)
    if rc_br == 0 and br.startswith("factory/"):
        req = br[len("factory/"):]
        if REQ_RE.match(req):
            rc_cd, cdir = _git_out(["rev-parse", "--path-format=absolute", "--git-common-dir"], repo_root)
            if rc_cd == 0 and cdir:
                fh = os.path.join(cdir, "factory-homes")
                ptr = os.path.join(fh, req)
                if os.path.islink(fh):
                    return None, f"FAIL: refused symlink {fh}"
                if os.path.islink(ptr):
                    return None, f"FAIL: refused symlink {ptr}"
                if os.path.isfile(ptr):
                    try:
                        with open(ptr, encoding="utf-8") as f:
                            home = f.read().strip().split("\n")[0]
                    except OSError as e:
                        return None, f"FAIL: cannot read {ptr}: {e}"
                    if home and os.path.isdir(home):
                        return home, None
    rc_m, main = _git_out(["config", "--local", "--get", "factory.main"], repo_root)
    if rc_m == 0 and main and os.path.isdir(main):
        return main, None
    return repo_root, None


def _approved_digest_path(home: str) -> tuple[str | None, str | None]:
    fdir = os.path.join(home, ".factory")
    adir = os.path.join(fdir, "approved")
    dpath = os.path.join(adir, "hygiene.py.sha256")
    for pth in (fdir, adir, dpath):
        if os.path.islink(pth):
            return None, f"FAIL: refused symlink {pth}"
    return dpath, None


def _read_hook_bytes(repo_root: str) -> tuple[bytes | None, str | None, int]:
    """Read .factory/hygiene.py safely with O_NOFOLLOW.
    Returns (bytes_or_None, err_or_None, status) where status is 0=ok, 3=absent, 1=fail."""
    fdir = os.path.join(repo_root, ".factory")
    if os.path.islink(fdir):
        return None, f"FAIL: refused symlink {fdir}", 1
    hpath = os.path.join(fdir, "hygiene.py")
    if not os.path.lexists(hpath):
        return None, None, 3
    if os.path.islink(hpath):
        return None, f"FAIL: refused symlink {hpath}", 1

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(hpath, flags)
    except OSError as e:
        return None, f"FAIL: cannot open {hpath}: {e}", 1
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None, f"FAIL: {hpath} is not a regular file", 1
        real_repo = os.path.realpath(repo_root)
        real_hook = os.path.realpath(hpath)
        if not real_hook.startswith(real_repo + os.sep):
            return None, f"FAIL: {hpath} escapes repository root", 1
        if st.st_size > MAX_HOOK_BYTES:
            return None, f"FAIL: {hpath} exceeds {MAX_HOOK_BYTES} bytes", 1
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_HOOK_BYTES:
                return None, f"FAIL: {hpath} exceeds {MAX_HOOK_BYTES} bytes", 1
            chunks.append(chunk)
        return b"".join(chunks), None, 0
    finally:
        os.close(fd)


def _verify_hook(repo_root: str) -> tuple[bytes | None, str | None, str | None, int]:
    """Verify .factory/hygiene.py exists and matches the approved SHA-256.
    Returns (source_bytes, sha256_hex, err_msg, status) where status is 0=ok, 3=absent, 1=fail."""
    data, err, status = _read_hook_bytes(repo_root)
    if status != 0 or data is None:
        return None, None, err, status

    sha = hashlib.sha256(data).hexdigest()
    home, herr = _trusted_home_dir(repo_root)
    if herr or not home:
        return None, None, herr or "FAIL: cannot resolve trusted home", 1
    dpath, derr = _approved_digest_path(home)
    if derr or not dpath:
        return None, None, derr or "FAIL: invalid approval path", 1

    if not os.path.isfile(dpath):
        return (
            None,
            None,
            f"FAIL: .factory/hygiene.py is not approved (sha256 {sha[:12]}, approved none). "
            f"Only the owner approves it in their own terminal: factory-gate --approve-hygiene",
            1,
        )

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(dpath, flags)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                return None, None, f"FAIL: {dpath} is not a regular file", 1
            raw = os.read(fd, 4096).decode("utf-8", errors="replace").strip()
        finally:
            os.close(fd)
    except OSError as e:
        return None, None, f"FAIL: cannot read {dpath}: {e}", 1

    approved = raw.split()[0] if raw else ""
    if not SHA64_RE.match(approved) or not hmac.compare_digest(approved, sha):
        app_disp = approved[:12] if approved else "none"
        return (
            None,
            None,
            f"FAIL: .factory/hygiene.py is not approved (sha256 {sha[:12]}, approved {app_disp}). "
            f"Only the owner approves it in their own terminal: factory-gate --approve-hygiene",
            1,
        )
    return data, sha, None, 0


def _saved_opencode_allow() -> bool:
    db = os.environ.get(
        "FACTORY_OPENCODE_DB",
        os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "opencode", "opencode.db"),
    )
    if not os.path.isfile(db):
        return False
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            cur = con.execute(
                "select count(*) from permission where action = 'shell' and (resource like '%factory-gate%' or resource = '*')"
            )
            row = cur.fetchone()
            return bool(row and row[0] != 0)
        finally:
            con.close()
    except Exception:
        return False


def _stripped_env_vars() -> set[str]:
    p = os.path.join(_KIT_BIN, "..", "standards", "stripped-env-vars.json")
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return {str(x) for x in data}
    except Exception:
        pass
    return {
        "FACTORY_MODELS_CMD",
        "_FACTORY_PATH_APPLIED",
        "FACTORY_HOOK",
        "FACTORY_STATE_FILE",
        "FACTORY_GATE_PENDING",
    }


def _hook_env(repo_root: str, scope_base: str) -> dict[str, str]:
    stripped = _stripped_env_vars()
    env: dict[str, str] = {}
    for k in ENV_ALLOWLIST:
        v = os.environ.get(k)
        if v is not None and k not in stripped:
            env[k] = v
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["FACTORY_HYGIENE_REPO"] = repo_root
    env["FACTORY_HYGIENE_BASE"] = scope_base
    return env


def _timeout_seconds() -> int:
    raw = os.environ.get("FACTORY_HYGIENE_TIMEOUT", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        val = int(raw)
    except ValueError:
        return DEFAULT_TIMEOUT
    return max(MIN_TIMEOUT, min(MAX_TIMEOUT, val))


def _worktree_status(repo_root: str) -> tuple[int, bytes]:
    p = factory_git.run_git(["status", "--porcelain=v1", "-z"], cwd=repo_root, capture_output=True, text=False)
    return p.returncode, p.stdout or b""


def cmd_check_approval(repo_arg: str | None) -> int:
    top, err = _repo_root(repo_arg)
    if err or not top:
        print(err or "FAIL: cannot resolve repository root")
        return 1
    _, sha, verr, status = _verify_hook(top)
    if status == 3:
        return 3
    if status != 0 or not sha:
        print(verr or "FAIL: .factory/hygiene.py failed approval check")
        return 1
    print(sha[:12])
    return 0


def cmd_approve(repo_arg: str | None) -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.stderr.write(
            "factory-gate: --approve-hygiene must be run by the owner in their own terminal (no terminal here).\n"
        )
        return 1
    if _saved_opencode_allow():
        sys.stderr.write(
            "factory-gate: refused: OpenCode has a saved Always-allow rule for factory-gate.\n"
        )
        return 1
    top, err = _repo_root(repo_arg)
    if err or not top:
        sys.stderr.write(f"factory-gate: {err}\n")
        return 1
    data, rerr, status = _read_hook_bytes(top)
    if status == 3:
        sys.stderr.write("factory-gate: .factory/hygiene.py does not exist.\n")
        return 1
    if status != 0 or data is None:
        sys.stderr.write(f"factory-gate: {rerr}\n")
        return 1
    home, herr = _trusted_home_dir(top)
    if herr or not home:
        sys.stderr.write(f"factory-gate: {herr}\n")
        return 1
    dpath, derr = _approved_digest_path(home)
    if derr or not dpath:
        sys.stderr.write(f"factory-gate: {derr}\n")
        return 1

    sha = hashlib.sha256(data).hexdigest()
    hpath = os.path.realpath(os.path.join(top, ".factory", "hygiene.py"))
    print(f"Path:   {hpath}")
    print(f"Size:   {len(data)} bytes")
    print(f"SHA256: {sha}")
    sys.stdout.write('Type "yes" to approve .factory/hygiene.py: ')
    sys.stdout.flush()
    ans = sys.stdin.readline().rstrip("\r\n")
    if ans != "yes":
        sys.stderr.write("factory-gate: confirmation did not match. Nothing approved.\n")
        return 1

    os.makedirs(os.path.dirname(dpath), exist_ok=True)
    factory_lock.atomic_write(dpath, f"{sha}  .factory/hygiene.py\n", root=home)
    print(f"factory-gate: approved .factory/hygiene.py (sha256 {sha[:12]}) in {dpath}")
    return 0


def cmd_run(repo_arg: str | None, base_arg: str) -> int:
    top, err = _repo_root(repo_arg)
    if err or not top:
        print(err or "FAIL: cannot resolve repository root")
        return 1
    data, _, verr, status = _verify_hook(top)
    if status == 3:
        return 0
    if status != 0 or data is None:
        print(verr or "FAIL: .factory/hygiene.py failed approval check")
        return 1

    rc_pre, pre_status = _worktree_status(top)
    if rc_pre != 0:
        print("FAIL: cannot read pre-run git worktree status")
        return 1

    timeout = _timeout_seconds()
    fpy = os.path.join(_KIT_BIN, "factory-python")
    cmd = [fpy, "-I", "-", "--repo", top, "--base", base_arg]
    env = _hook_env(top, base_arg)

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=top,
        env=env,
        start_new_session=True,
    )
    try:
        out, _ = proc.communicate(input=data, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            proc.communicate(timeout=2)
        except Exception:
            pass
        print(f"FAIL: .factory/hygiene.py timed out after {timeout}s")
        return 1

    if out:
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()

    rc_post, post_status = _worktree_status(top)
    if rc_post != 0 or post_status != pre_status:
        print("FAIL: .factory/hygiene.py modified repository files")
        return 1

    rc = proc.returncode
    if rc < 0:
        print(f"FAIL: .factory/hygiene.py terminated by signal {-rc}")
        return 1
    return rc


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: factory_hygiene.py check-approval [--repo DIR] | approve [--repo DIR] | run [--repo DIR] [--base REF]")
        return 0 if argv else 2
    sub = argv[0]
    rest = argv[1:]
    repo_arg: str | None = None
    base_arg = ""
    i = 0
    while i < len(rest):
        if rest[i] == "--repo" and i + 1 < len(rest):
            repo_arg = rest[i + 1]
            i += 2
        elif rest[i] == "--base" and i + 1 < len(rest):
            base_arg = rest[i + 1]
            i += 2
        else:
            sys.stderr.write(f"factory_hygiene.py: unknown argument: {rest[i]}\n")
            return 2
    if sub == "check-approval":
        return cmd_check_approval(repo_arg)
    if sub == "approve":
        return cmd_approve(repo_arg)
    if sub == "run":
        return cmd_run(repo_arg, base_arg)
    sys.stderr.write(f"factory_hygiene.py: unknown subcommand: {sub}\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
